# Plants: status

Claude Code updates this file at the end of every session, then pushes it. The Plants Project
and the weekly architecture check read it from GitHub. The repo is public: no names, addresses,
keys or other personal details here.

**Updated:** 2026-12-24 (Claude API key saved on the Legion)
**Released version:** 0.1.1
**Phase:** 0, set up

## Done

- Starter kit unpacked: delivery pipeline copied from Wardrobe, empty app 0.1.0 ready to release.
- First-time setup: repo on GitHub, checks green, 0.1.0 tagged, `release` branch created.
- Plants 0.1.0 installed and running in Home Assistant.
- Plants project set up with Legion threads.
- AI for photos decided: the Claude API with a key just for Plants.
- Alex confirmed that Plants shows in the Home Assistant sidebar.
- 0.1.1 released: a hidden Claude API key field in the app's options. Nothing uses the key yet.
- 0.1.1 installed and running in Home Assistant.
- Claude API key for Plants saved in `dev/.env` on the Legion. Not tried against the Claude API yet.

## Next

1. Build the roadmap page in the Plants Project.
2. Answer the remaining open questions in `docs/brief.md` in the Plants Project. The app's owner
   does this herself; it doesn't need Alex.
3. Then Phase 1, the plant register.

## Waiting on Alex

- Confirm that the Claude API key is also saved in the app's options in Home Assistant. Needed
  before the first photo feature is released.
- Before 2027-06-30: replace the Claude API key for Plants, which expires that day (created
  2026-12-24), in both places.

## Decisions

| Date | Decision | Why |
|---|---|---|
| 2026-12-24 | Same pipeline as Wardrobe: public GitHub repo, CI, Alex's Update click releases | Proven, and Home Assistant already trusts the setup |
| 2026-12-24 | Built in Claude Code on the Legion, in Alex's Windows user, pushed to Alex's GitHub | Simplest for her: everything is already signed in |
| 2026-12-24 | AI for photos: the Claude API, with a key just for Plants | Plant photos aren't private, the local AI only runs on demand, and a separate key can be replaced without touching Wardrobe |

## Architecture impact

Lines starting with `ARCH:` are read by the weekly architecture check. Format:
`ARCH: <date>: <what changed, old → new>; may affect <what>`.

- ARCH: 2026-12-24: new planned Home Assistant app "Plants" (repo ha-plants, folder C:\dev\ha-plants on the Legion, port 8100 locally); may affect Raspberry Pi load, backup size, GitHub account
- ARCH: 2026-12-24: Home Assistant app "Plants", planned → 0.1.0 installed and running; may affect Raspberry Pi load, backup size
- ARCH: 2026-12-24: AI for Plants photos, undecided → Claude API with its own key, separate from Wardrobe's (key created, not in use yet, expires 2027-06-30); may affect Claude API costs, keys to renew
