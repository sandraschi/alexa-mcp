# Alexa Skill and Fleet Tools Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax
> for tracking.

**Goal:** Sandra asks her Echo about the fleet ("Alexa, frag meine Flotte nach dem Status") and gets a
short spoken answer from Goliath.

**Architecture:** One module of fleet tools (`fleet_tools.py`) returns short spoken text plus data. Two thin
front ends use it: the existing Alexa+ add-on (MCP, waiting for Amazon's access) and a new private custom
skill (HTTPS, usable now if Task 0 passes). The skill is its own process on its own port, so Funnel exposes
exactly one path and nothing else of alexa-mcp.

**Tech Stack:** Python 3.12, FastMCP 3.4, Starlette, httpx, `cryptography` (already installed, 46.0.5),
pytest, Tailscale Funnel.

**Spec:** [../ALEXA_PLUS_ECOSYSTEM.md](../ALEXA_PLUS_ECOSYSTEM.md); add-on history in
[../ALEXA_PLUS_PLAN.md](../ALEXA_PLUS_PLAN.md).

**Status 2026-12-16:** plan only. Nothing below is implemented.

## Global Constraints

- Skill answers within 8 s; our own deadline is 6.0 s. Add-on answers under 500 ms; our deadline is 0.4 s.
- Only these tools: fleet status, morning digest, Calibre search, save a note. No shell, deletes,
  releases, purchases or reading notes aloud. Only "save a note" writes, and it only creates.
- Notes go to the memops project `main`, folder `inbox/alexa`. Any other project is refused.
- The signature check has no off switch, in any environment. Tests use their own throwaway CA.
- Spoken text: at most 300 characters, no URLs, no paths, no markdown.
- No machine paths in code. URLs, file paths and ids come from `ALEXA_FLEET_*` and `ALEXA_SKILL_*`
  environment variables; a missing one disables that tool with a spoken "not set up".
- No em dashes, LF line endings, one trunk, commit trailers `Agent:`, `Model:`, `Surface:`.
- The skill port is claimed with `mcp-central-docs/fleet-gate/claim_ports.py`, never picked by hand.
- Never run `tailscale funnel reset`: it would also take down every other page
  this machine publishes.

## Review Focus

1. Someone else in the room talks to the Echo: they can hear status, but never note contents (Task 2).
2. Speech recognition returns an empty or missing slot: the skill asks again instead of searching for
   nothing or saving an empty note (Task 5).
3. A backend is down or slow: one spoken sentence within the deadline, never Alexa's generic skill error
   (Tasks 1 and 5).
4. Amazon sends the same request twice after a timeout: one note, not two (Task 5).
5. Titles with HTML, `&` or umlauts are read cleanly; the answer is PlainText, not SSML (Task 2).

## Verified on Goliath, 2026-12-16

| Backend | Call | Result |
| :--- | :--- | :--- |
| Calibre | `GET http://127.0.0.1:10720/api/books/?title=Solaris&limit=2` | 200 in 651 ms; `items[].title`, `items[].authors[].name` |
| memops | `POST http://127.0.0.1:10705/api/v1/{project}/knowledge/entities`, body `title`, `folder`, `content` | from its OpenAPI, no auth scheme declared; not called, because it writes |
| DevCraft | `devcraft-mcp.exe tool devcraft_digest` | JSON in 226 ms; `age_hours`, `dirty[].repo`, `dirty[].files` |
| Morning digest | `mcp-central-docs/operations/fleet-status.md`, section `## Totals` | lines like `- Open PRs: **22**`, rewritten daily |
| Funnel | port 443 | in use by path; `/alexa` is free |
| Funnel | port 8443 | in use at `/` by craft-showcase |

Calibre's 651 ms is fine for the skill and too slow for the add-on, hence the cache in Task 3.

## File Structure

| File | Responsibility |
| :--- | :--- |
| `src/alexa_mcp/fleet_tools.py` (new) | Fleet tools, config, spoken wording. Knows nothing about Alexa |
| `src/alexa_mcp/skill_verify.py` (new) | Is this request really from Amazon, and fresh? |
| `src/alexa_mcp/skill_dispatch.py` (new) | Request JSON in, response JSON out. No network |
| `src/alexa_mcp/skill_server.py` (new) | Starlette app, entry point `alexa-mcp-skill` |
| `skill-package/` (new) | Skill manifest and one interaction model per language |
| `src/alexa_mcp/addon.py` (change) | Registers the shared tools |
| `pyproject.toml` (change) | `cryptography>=46` as a direct dependency; the new script |

---

### Task 0: Gate. Do custom skills work on this Echo at all?

Needs Sandra, about 15 minutes. Nothing on Goliath is exposed.

- [ ] **Step 1:** Sign in at https://developer.amazon.com/alexa/console/ask with the Amazon account the
  Echo is registered to. Create a custom skill: name "Flotte Test", language German (DE), hosting
  "Alexa-hosted (Python)", template Hello World, invocation name `meine flotte`.
- [ ] **Step 2:** Build it, then set Test to "Development". Type `öffne meine flotte` in the simulator.
  Expected: the template's welcome sentence.
- [ ] **Step 3:** With the Echo on Alexa+ and German, say "Alexa, öffne meine Flotte". Expected: the same
  welcome sentence, not an Alexa+ improvisation.
- [ ] **Step 4:** Add English (US) with invocation name `my fleet`, switch the Echo to English and repeat.
- [ ] **Step 5:** Write the result, with date, into `docs/ALEXA_PLUS_ECOSYSTEM.md`.

| Result | Then |
| :--- | :--- |
| Works in German | All tasks, German first |
| Works only in English | All tasks, `en-US` first |
| Works in neither | Tasks 1 to 3 and 9 only. Use the acoustic bridge and wait for the add-on |

### Task 1: Fleet tools, read-only part

**Files:** Create `src/alexa_mcp/fleet_tools.py`, `tests/test_fleet_tools.py`.

**Interfaces, produced:**

```python
@dataclass(frozen=True)
class FleetReply:
    speech: str            # at most 300 characters
    data: dict[str, Any]
    ok: bool = True

@dataclass(frozen=True)
class FleetConfig:
    health: tuple[tuple[str, str], ...]   # ALEXA_FLEET_HEALTH, else ALEXA_ADDON_HEALTH; addon.parse_health format
    digest_file: Path | None              # ALEXA_FLEET_DIGEST_FILE
    calibre_url: str | None               # ALEXA_FLEET_CALIBRE_URL
    notes_url: str | None                 # ALEXA_FLEET_NOTES_URL, e.g. http://127.0.0.1:10705
    notes_project: str = "main"           # ALEXA_FLEET_NOTES_PROJECT

    @classmethod
    def from_env(cls) -> "FleetConfig": ...

class FleetTools:
    def __init__(self, config: FleetConfig, client: httpx.AsyncClient) -> None: ...
    async def status(self, lang: str = "en") -> FleetReply: ...
    async def digest(self, lang: str = "en") -> FleetReply: ...

def clip_speech(text: str, limit: int = 300) -> str: ...   # cuts at a word, strips tags, URLs, markdown
```

`lang` is `de`, `en` or `ja`; anything else is treated as `en`. Wording lives in one table per language.
To avoid an import cycle, move `parse_health` here and import it in `addon.py`.

- [ ] **Step 1: Write failing tests** with `httpx.MockTransport`:
  - `test_status_all_up`: two healthy services, `lang="de"`, speech is `Alle 2 Dienste laufen.`
  - `test_status_names_down`: one refuses the connection, speech contains its name, `ok is True`
  - `test_digest_reads_totals`: a file with `- Open PRs: **22**`, `- Dirty worktrees (uncommitted/untracked): **70**`
    gives `data == {"open_prs": 22, "dirty_worktrees": 70}` and both numbers in the speech
  - `test_digest_old_file_says_so`: `Generated:` two days back, the speech says the digest is two days old
  - `test_missing_setting_is_spoken`: `digest_file=None` gives `ok is False` and a sentence, no exception
  - `test_clip_speech`: 1000 characters in, at most 300 out, ends on a whole word
- [ ] **Step 2:** `uv run pytest tests/test_fleet_tools.py -q`. Expected: import error.
- [ ] **Step 3:** Implement. Health probes run in parallel with a 0.4 s timeout each.
- [ ] **Step 4:** Same command. Expected: 6 passed. Then `uv run pytest -q`: no regressions.
- [ ] **Step 5:** Commit `feat(fleet-tools): spoken fleet status and morning digest`.

### Task 2: Calibre search and saving a note

**Files:** Modify `src/alexa_mcp/fleet_tools.py`, `tests/test_fleet_tools.py`.

**Interfaces, produced:**

```python
async def find_book(self, title: str, lang: str = "en") -> FleetReply: ...
async def save_note(self, text: str, request_id: str, lang: str = "en") -> FleetReply: ...
```

- [ ] **Step 1: Write failing tests:**
  - `test_find_book`: the Calibre item from the table above, speech names `Solaris` and the author and has
    no path, no format list and no HTML
  - `test_find_book_many`: 12 hits, speech gives the count and at most three titles
  - `test_find_book_umlaut_and_ampersand`: title `Über Krieg & Frieden` is spoken unchanged
  - `test_save_note_body`: posts to `/api/v1/main/knowledge/entities` with `folder == "inbox/alexa"`,
    `content` containing the text and the tags `alexa`, `voice`, `inbox`, and a title matching
    `^Alexa \d{4}-\d{2}-\d{2}-\d{6} [0-9a-f]{6}$` (legal as a Windows file name, hex from `request_id`)
  - `test_save_note_does_not_echo`: the speech confirms saving and does not contain the note text
  - `test_save_note_refuses_other_projects`: `notes_project="private"` gives `ok is False`, no POST
- [ ] **Step 2:** Run, expect 6 failures. **Step 3:** Implement. **Step 4:** Run, expect all to pass.
- [ ] **Step 5: One live check.** Save one note marked as a test through `save_note`, find it in memops, and
  tell Sandra its title so she can delete it.
- [ ] **Step 6:** Commit `feat(fleet-tools): calibre search and note capture`.

### Task 3: Extend the Alexa+ add-on

**Files:** Modify `src/alexa_mcp/addon.py`, `tests/test_addon.py`, `.env.example`.

**Interfaces:** consumes `FleetTools`. Existing tool names `fleet_status` and `recent_alexa_sessions` stay.
New MCP tools: `fleet_digest()`, `find_book(title)`, `save_note(text)`.

- [ ] **Step 1: Write failing tests:**
  - `test_tools_list`: exactly the five names
  - `test_annotations`: only `save_note` has `readOnlyHint: False`; it also has `destructiveHint: False`
  - `test_slow_backend_answers_in_time`: Calibre takes 2 s, `find_book` returns within 0.45 s with
    `{"pending": true}` and the sentence "Still looking, ask me again."
  - `test_second_ask_uses_cache`: the same question after the lookup finishes returns the book, and
    Calibre was called once
- [ ] **Step 2:** Run, expect failures.
- [ ] **Step 3:** Implement. `find_book` waits 0.4 s, lets the lookup finish in the background and keeps the
  result for 10 minutes, at most 100 entries.
- [ ] **Step 4:** `uv run pytest tests/test_addon.py -q`. Expected: all pass, including the OAuth tests.
- [ ] **Step 5:** Commit `feat(addon): digest, book search and note capture for Alexa+`.

Not decided here: which public URL the add-on gets. Its OAuth metadata belongs at the host root, and the
roots of 443 and 8443 are taken. Funnel's third port, 10000, is free, but nobody has checked that Amazon
accepts a port in the URL. Decide once access is granted.

### Task 4: Check that requests come from Amazon

**Files:** Create `src/alexa_mcp/skill_verify.py`, `tests/test_skill_verify.py`. Modify `pyproject.toml`.

**Interfaces, produced:**

```python
class VerificationError(Exception): ...

def check_cert_url(url: str) -> str: ...   # returns the normalized URL

class RequestVerifier:
    def __init__(self, fetch: Callable[[str], Awaitable[bytes]], roots: list[x509.Certificate],
                 now: Callable[[], datetime]) -> None: ...
    async def verify(self, headers: Mapping[str, str], body: bytes) -> None: ...
```

Rules, from Amazon's hosting page: header `Signature-256`, not the old SHA-1 `Signature`; certificate URL is
https, host `s3.amazonaws.com`, path starts with `/echo.api/` (case-sensitive), port 443 if given; chain
leads to a trusted root; `echo-api.amazon.com` is in the certificate's names; RSA signature with SHA-256
over the raw body; `request.timestamp` within 150 s.

Use `cryptography.x509.verification` with the `certifi` roots. Do not add `ask-sdk-webservice-support`: its
last release dates from 2022, and it pulls in `certvalidator` and `freezegun` at runtime.

- [ ] **Step 1: Write failing tests** against a throwaway CA built in a fixture:
  - `test_good_request_passes`
  - `test_bad_cert_urls`, parametrized: `http://s3.amazonaws.com/echo.api/c.pem`,
    `https://notamazon.com/echo.api/c.pem`, `https://s3.amazonaws.com/EcHo.aPi/c.pem`,
    `https://s3.amazonaws.com/other/c.pem`, `https://s3.amazonaws.com:563/echo.api/c.pem`,
    `https://s3.amazonaws.com/echo.api/../evil/c.pem`
  - `test_rejects`, parametrized: one changed body byte, wrong certificate name, expired certificate,
    unknown root, missing header, timestamp 151 s old, timestamp 151 s ahead
  - `test_certificate_is_cached`: two requests, one fetch
  - `test_bad_url_is_never_fetched`
- [ ] **Step 2:** Run, expect import error. **Step 3:** Implement. **Step 4:** Run, expect all to pass.
- [ ] **Step 5:** Commit `feat(skill): verify Amazon's request signature`.

### Task 5: Dispatcher and interaction models

**Files:** Create `src/alexa_mcp/skill_dispatch.py`, `tests/test_skill_dispatch.py`, `skill-package/skill.json`,
`skill-package/interactionModels/custom/de-DE.json`, `en-US.json`, `ja-JP.json`.

**Interfaces, produced:**

```python
class SkillDispatcher:
    def __init__(self, tools: FleetTools, skill_id: str, user_ids: frozenset[str],
                 deadline_s: float = 6.0) -> None: ...
    async def handle(self, envelope: dict[str, Any]) -> dict[str, Any]: ...   # PermissionError on a wrong skill id
```

| Intent | Slot | de-DE | en-US |
| :--- | :--- | :--- | :--- |
| `StatusIntent` | none | nach dem Status; ob alles läuft | for the status; if everything is running |
| `DigestIntent` | none | nach dem Morgenbericht; was es Neues gibt | for the morning report; what is new |
| `FindBookIntent` | `title`, `AMAZON.SearchQuery` | ob ich das Buch {title} habe; suche das Buch {title} | if I have the book {title}; find the book {title} |
| `SaveNoteIntent` | `note`, `AMAZON.SearchQuery` | notiere {note}; merk dir {note} | note down {note}; make a note {note} |

Plus `AMAZON.HelpIntent`, `StopIntent`, `CancelIntent`, `FallbackIntent`. Invocation names: `meine flotte`,
`my fleet`, and for Japanese `マイフリート`. Each intent gets at least eight sample sentences. The Japanese
ones need Sandra's ear before the first build. Austria uses the `de-DE` model, since skills have no `de-AT`.

`ALEXA_SKILL_USER_IDS` is empty at first. Until it is set, only launch and help answer, and the server logs
the incoming user id once so it can be copied into the setting.

- [ ] **Step 1: Write failing tests:**
  - `test_wrong_skill_id_raises`
  - `test_unknown_user_gets_no_data`: `StatusIntent` from an unlisted user, no tool is called
  - `test_each_intent_calls_its_tool`, parametrized over the four intents, language taken from `locale`
  - `test_empty_slot_asks_again`, parametrized over missing, `""` and `"?"`: `shouldEndSession` is false,
    no tool is called
  - `test_slow_tool`: the tool takes 10 s, with `deadline_s=0.05` the answer is the "ask me again" sentence
  - `test_tool_exception_is_spoken`: the tool raises, the answer is a normal sentence
  - `test_repeated_request_id`: the same `SaveNoteIntent` twice, one note, same answer
  - `test_answer_is_plaintext`: `outputSpeech.type == "PlainText"`
  - `test_session_ended_has_no_speech`
  - `test_models_match_code`: every custom intent in all three JSON files has a handler, and the other way round
- [ ] **Step 2:** Run, expect import error.
- [ ] **Step 3:** Implement. Slow lookups continue in the background as in Task 3; remembered request ids
  expire after 10 minutes.
- [ ] **Step 4:** Run, expect all to pass.
- [ ] **Step 5:** Commit `feat(skill): intents in German, English and Japanese`.

### Task 6: Skill server

**Files:** Create `src/alexa_mcp/skill_server.py`, `tests/test_skill_server.py`. Modify `pyproject.toml`
(`alexa-mcp-skill = "alexa_mcp.skill_server:main"`), `.env.example`, `justfile` (recipe `skill`).

**Interfaces, produced:** `def build_app(verifier: RequestVerifier, dispatcher: SkillDispatcher) -> Starlette`
and `def main() -> None`. Settings: `ALEXA_SKILL_ID`, `ALEXA_SKILL_USER_IDS`, `ALEXA_SKILL_PORT` (all
documented in `.env.example`). Binds 127.0.0.1 only. Without `ALEXA_SKILL_ID` or `ALEXA_SKILL_PORT` it refuses
to start and names what is missing.

- [ ] **Step 1:** Claim a port with `claim_ports.py` for `alexa-mcp`, purpose "Alexa skill endpoint".
- [ ] **Step 2: Write failing tests:** `test_signed_request_gets_answer` (200);
  `test_unsigned_request_is_400` (the dispatcher is never called); `test_wrong_skill_id_is_403`;
  `test_body_over_64_kib_is_413`; `test_only_post_alexa_exists` (`/`, `/docs`, `/mcp`, `/api/health` are 404);
  `test_log_has_no_note_text`.
- [ ] **Step 3:** Run, expect failures. **Step 4:** Implement. **Step 5:** Run, expect all to pass.
- [ ] **Step 6:** Start it and send an unsigned POST to `http://127.0.0.1:<port>/alexa`. Expected: 400.
- [ ] **Step 7:** Commit `feat(skill): server for the private Alexa skill`.

### Task 7: Go live

Needs Sandra's yes before Step 2, because it makes a path on Goliath public.

- [ ] **Step 1:** Save `tailscale funnel status` to a file, for comparison.
- [ ] **Step 2:** `tailscale funnel --bg --https=443 --set-path /alexa http://127.0.0.1:<port>/alexa`
- [ ] **Step 3:** Compare the status: one new line, all earlier ones unchanged. From outside the tailnet, an
  unsigned POST to `https://<funnel-host>/alexa` gives 400, and the landing page still loads.
- [ ] **Step 4:** In the Alexa console, upload the three models and set the HTTPS endpoint to that URL with
  certificate type "trusted certificate authority". Copy the skill id into `ALEXA_SKILL_ID`.
- [ ] **Step 5:** Open the skill once on the Echo, copy the logged user id into `ALEXA_SKILL_USER_IDS`, restart.
- [ ] **Step 6:** Make it start with Goliath, the same way as the other fleet services.

Undo: `tailscale funnel --https=443 --set-path /alexa off`.

### Task 8: Test on the real Echo

- [ ] **Step 1:** Run each sentence five times in each language and note the hit rate: status, morning
  report, "Solaris", one note.
- [ ] **Step 2:** Pass mark: four of five per sentence. Below that, change sample sentences or the invocation
  name, not the code.
- [ ] **Step 3: Acoustic bridge acceptance**, which is still open since 2026-12-13: `interact("wie spät ist es",
  locale="de-DE")`, then `en-US`, then `ja-JP`. Check the transcript and that listening stops on silence.
- [ ] **Step 4:** Use the bridge to ask the skill for the status. This gives a repeatable end-to-end test.
- [ ] **Step 5:** Record results with date in `docs/ALEXA_PLUS_ECOSYSTEM.md`. Failures go in as failures.

### Task 9: Ask Amazon for add-on access, and close the docs

- [ ] **Step 1 (Sandra):** Ask Amazon for partner access. Find out: is `AT` allowed, is `de-DE` supported, can a
  private add-on stay in development, is a port in the URL allowed?
- [ ] **Step 2:** If granted, continue with "Still to do" in `docs/ALEXA_PLUS_PLAN.md`.
- [ ] **Step 3:** Update README, CHANGELOG, `AGENTS.md` (new entry points) and the mcp-central-docs page.

## Effort

Tasks 1 to 6 are about a day of agent work. Task 0 takes Sandra about 15 minutes, Tasks 7 and 8 about an hour
together. Amazon's answer in Task 9 has no known duration.

## Left out on purpose

- Reading notes aloud, starting or stopping services, releases: anyone in the room can talk to the Echo.
- Plex: Homecraft is taking over media control.
- Free chat with a local model through the skill: Alexa+ already does that, and 8 s is tight.
- Late spoken answers through the acoustic bridge: possible later, once Task 8 shows it is reliable.
