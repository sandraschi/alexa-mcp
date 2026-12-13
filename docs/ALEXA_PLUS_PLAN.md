# alexa-mcp: polish and Alexa+ plan

Written 2026-12-13 by Claude Code (Claude Opus 5.5, claude.ai desktop remote session) after Sandra asked
whether Alexa+ now has an API or MCP, and asked for a plan to polish this repo.

## Where things stand

There are now two directions, and they need different things.

1. **Fleet to Alexa (this repo today).** An acoustic bridge: edge-tts speaks a command to the Echo, faster-whisper
   transcribes the reply from the microphone. FastMCP 3.4 over STDIO or Streamable HTTP (`MCP_TRANSPORT=http`,
   port 10801), plus a FastAPI dashboard with schedules, presets and announcements. Amazon still offers no
   official API to drive an Echo from outside; unofficial cookie-based libraries (the Alexa Media Player kind)
   exist but break often, so the acoustic bridge stays.
2. **Alexa to fleet (new, official).** "Alexa+ for Builders" makes Alexa+ an MCP client: we register an MCP server
   as an Alexa+ add-on with Amazon's `alexa-ai` CLI, and Alexa+ calls its tools by voice and shows MCP Apps on
   Echo Show screens. Requirements: MCP spec 2025-11-25, Streamable HTTP, OAuth 2.1 (401 without
   `WWW-Authenticate`, a Protected Resource Metadata document per RFC 9728), a public HTTPS URL (a tunnel is fine
   while developing). Status: Preview, examples are en-US; availability for Alexa+ in Austria (de-AT) is not
   confirmed.

## Problems found in the repo

- `auth.py` falls back to a hard-coded web login when `ALEXA_WEB_USER` / `ALEXA_WEB_PASS` are not set, and the
  repo is public on GitHub. The fallback must go, and the password should be treated as known.
- The voice is fixed to `en-US-AriaNeural`, but Sandra's Echo runs German Alexa+; whisper has no language set and
  guesses each time.
- Listening records a fixed number of seconds instead of stopping when Alexa stops talking.
- `pyproject.toml` describes the project as "SOTA v14.1 Industrial". (An earlier draft of this plan also
  listed README mojibake: that was only how a shell displayed the emoji; the file is correct UTF-8.)
- `.env.example` documented settings the code never read (`ALEXA_TTS_VOICE`, `ALEXA_AUDIO_DEVICE`, `ALEXA_MCP_PORT`
  instead of the real `MCP_PORT`).
- The tool annotations used `{"readonly": True}`, which is not an MCP key, so clients saw no hints at all.
- `test_output.txt` and `.assess-fix-timestamp` are committed; old `*.bak*` files lie in the folder (already
  ignored, left in place).
- `pyproject.toml`'s ruff ignore list repeats many entries.

## Plan

### Phase 1: safety and cleanup (do first)

1. `auth.py`: no default credentials. Unset `ALEXA_WEB_PASS` means the web interface refuses logins with a clear
   message; tests for both cases.
2. A factual description in `pyproject.toml`; `.env.example` matching what the code reads.
3. Stop tracking `test_output.txt` and `.assess-fix-timestamp` (`git rm --cached`, the files stay on disk) and
   ignore them.
4. Deduplicate the ruff ignore list (same rules, no behaviour change).
5. ruff and pytest green.

### Phase 2: a bridge that talks to German Alexa

1. Locale setting `ALEXA_LOCALE` (default `de-AT`): picks the edge-tts voice (`de-AT-IngridNeural`, `de-DE-...`,
   `en-US-AriaNeural`) and the whisper language; a `voice` argument still overrides.
2. Listening stops on silence: record until a short quiet stretch after speech has started, capped by the
   timeout; the fixed duration stays available.
3. `interact` returns structured results (what was said, the transcription, how long Alexa talked, whether
   anything was heard) so callers stop guessing.
4. Tests for locale selection and the end-of-speech detector (synthetic audio, no microphone).

### Phase 3: Alexa+ add-on ("ask the fleet")

1. A separate, small add-on surface: `alexa-mcp --addon` serving a curated, read-mostly tool set over Streamable
   HTTP at `/mcp`, for example fleet status, what a craft app is doing, and starting a GameCraft demo. No shell,
   no file writes, no purchases. An allow-list, not the full server.
2. OAuth 2.1 in front of it with FastMCP's auth support: a single-user authorization server (or an OAuth proxy to
   GitHub as the identity provider), 401 without `WWW-Authenticate` for unauthenticated calls, and the RFC 9728
   metadata document.
3. Exposure through Tailscale Funnel on Goliath.
4. `alexa-ai configure` (Login with Amazon in the browser), `alexa-ai new mcp`, `alexa-ai deploy`, then the
   simulator.

What only Sandra can do: sign up for the Alexa+ for Builders preview with her Amazon developer account, approve
the Login with Amazon screen, and decide which tools Alexa may call. Everything up to `alexa-ai deploy` can be
built and tested locally before that.

### Order and size

Phase 1 is about an hour, phase 2 half a day, phase 3 a day of code plus however long Amazon's preview signup
takes. Phases 1 and 2 need nothing from Amazon.

## Progress

- 2026-12-13: phases 1 and 2 implemented. No built-in login (503 until `ALEXA_WEB_USER` and `ALEXA_WEB_PASS` are
  set; tests use a mock login); `ALEXA_LOCALE` with voice and whisper language (voices checked against the
  live edge-tts list), `ALEXA_TTS_VOICE`, `ALEXA_STT_LANGUAGE`, `ALEXA_WHISPER_MODEL`, `ALEXA_AUDIO_DEVICE`;
  listening stops when Alexa goes quiet (`EndOfSpeech`, tested on synthetic audio), and `interact` reports how
  much speech it heard and how listening ended; spec tool annotations (speaking to Alexa is marked as acting in
  the world). Not yet tried against the real Echo.
