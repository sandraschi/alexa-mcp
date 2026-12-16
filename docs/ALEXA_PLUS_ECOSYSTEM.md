# Alexa+: what it is, what is new, what it means for us

Checked 2026-12-16. This is the one place for Alexa+ facts; the README and the mcp-central-docs page
point here. Each claim says how well it is supported. Re-check before building on anything marked
"unconfirmed".

## Availability

| Fact | Support |
| :--- | :--- |
| Alexa+ runs in Austria and Germany as Early Access since 2026-05-07, free while it lasts | Amazon [1], futurezone [2] |
| Afterwards included with Prime, otherwise 22.99 EUR a month | Amazon [1], futurezone [2] |
| Japan joined on 2026-10-29; also UK, Canada, Mexico, India, Italy, Spain, Brazil, France, Australia | Amazon [1] |
| Runs on our Echo in Austria, language switchable: English, Japanese (good), German (weaker) | Sandra, first hand |

## New since the README was first written

| Feature | Note |
| :--- | :--- |
| Alexa.com in the browser | Open to Early Access participants in Germany since November 2026; Austria unconfirmed [3] |
| Documents, mails and images uploaded to Alexa.com | Alexa+ extracts details and calendar entries. Amazon stores the upload, so nothing private goes there [3] |
| Follow-up questions without repeating the wake word | [4] |
| Routines by voice, memory of preferences | [2] |
| Amazon Alexa Tablet line, announced 2026-10-08 | Secondary source only (Wikipedia) |
| Services at the German launch: Spotify, Apple Music, Prime Video, Audible, OpenTable | [5] |
| Announced for Germany during 2026: Kinoheld, GMX, Web.de, TheFork, Tripadvisor | Announced; live status and Austria unconfirmed [6][7] |
| Alexa+ for Builders: Category SDK, MCP Toolkit, Smart Home AI Toolkit | Select partners only, see below [8] |

## Three ways to connect Alexa and the fleet

| | Acoustic bridge | Custom skill | Alexa+ add-on (MCP) |
| :--- | :--- | :--- | :--- |
| Direction | Fleet to Alexa | Alexa to fleet | Alexa to fleet |
| In this repo | `alexa-mcp` | Planned | `alexa-mcp-addon`, built, not deployed |
| Said by the user | nothing, an agent speaks | "Alexa, frag meine Flotte ..." | natural request, no fixed phrase |
| Needs from Amazon | nothing | developer account, development mode | partner access |
| Time limit | none | about 8 s per answer | under 500 ms per round trip |
| Public exposure | none | one path on port 443 | MCP endpoint plus OAuth |
| Main risk | room noise, purchases by voice | skills may not work on Alexa+ | access may never be granted |

### The add-on route (MCP Toolkit)

Amazon's rules, from the quickstart last modified 2026-12-03 [9]:

- Streamable HTTP on a public HTTPS URL; a tunnel is fine during development.
- OAuth 2.1 authorization code with PKCE S256 and the `resource` parameter. Protected resource and
  authorization server metadata at their well-known paths. 401 without `WWW-Authenticate`.
- Not supported: Dynamic Client Registration, Client ID Metadata Documents, OpenID Connect, step-up
  authorization.
- Round trip under 500 ms.
- `alexa-ai configure`, `alexa-ai new mcp`, `alexa-ai deploy`. Alexa+ re-reads the tools only on deploy.
- `addon.json` needs distribution countries, privacy and terms URLs, six light icon sizes and one
  600x900 image. The examples use `US` and `en-US`; no page we read confirms `AT` or `de-DE`.

Access: the product page says the programme is open to select partners working with Amazon's team and
shows no application form [8]. The docs describe testing on a physical device through the web simulator
[10], while a third-party tool author reports that the console still says "Coming Soon" [11].

### The custom skill route

A skill in development mode needs no certification and answers on the Echos of the developer's own
account [12]. The endpoint must listen on port 443 with a publicly trusted certificate, check Amazon's
signature, and reject requests older than 150 seconds [13].

**Unconfirmed, and it decides everything:** whether custom skills still work on an Alexa+ Echo. An answer
on Amazon's US device forum says most skills are no longer compatible with Alexa+ [14]. We saw it only as
a search excerpt: author, date and scope are unknown. Testing it costs a few minutes, so the plan starts
with that test.

### What stays true for the acoustic bridge

We know of no official API for driving an Echo from outside, so the bridge stays. Its 2026-12-13 changes
(locale, stop on silence) have not been tried against the real Echo yet.

## Plan

[plans/2026-12-16-alexa-skill-and-fleet-tools.md](plans/2026-12-16-alexa-skill-and-fleet-tools.md)

## Sources

1. https://www.aboutamazon.com/news/devices/alexa-plus-international-launch
2. https://futurezone.at/produkte/alexa-oesterreich-2026-amazon-ki-assistentin-chatbot-alexa-kosten-prime/403157385
3. https://www.heise.de/en/news/Alexa-Amazon-s-AI-assistant-now-works-in-browsers-in-Germany-11518453.html
   (search excerpt only)
4. https://www.homeandsmart.de/wie-funktioniert-alexa-568990
5. https://basic-tutorials.com/news/alexa-launches-in-germany-amazons-ai-assistant-is-getting-much-smarter-and-more-personal/
6. https://www.aboutamazon.eu/news/devices/how-europe-celebrated-the-new-alexa-next-generation-ai-assistant
7. https://www.thurrott.com/a-i/335775/alexa-launches-in-early-access-in-germany-and-austria
8. https://developer.amazon.com/alexaplus
9. https://developer.amazon.com/docs/alexaplus/add-ons/mcp-toolkit-quickstart
10. https://developer.amazon.com/docs/alexaplus/add-ons/test-with-web-simulator
11. https://github.com/marketplace/actions/alexa-add-on-readiness
12. https://github.com/food/alexa-bridge (third-party German skill, same approach)
13. https://developer.amazon.com/docs/alexa/custom-skills/host-a-custom-skill-as-a-web-service.html
14. https://www.amazonforum.com/s/question/0D5at00000TlKHOCA3/skills-wont-work-with-alexa (search excerpt only)
