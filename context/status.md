# Plants: status

Claude Code updates this file at the end of every session, then pushes it. The Plants Project
and the weekly architecture check read it from GitHub. The repo is public: no names, addresses,
keys or other personal details here.

**Updated:** 2026-12-24 (0.3.0 released, waiting for Update)
**Released version:** 0.3.0
**Phase:** 1, plant register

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
- 0.2.0 released: the plant list (first part of Phase 1). Rooms and garden beds, plants with a
  photo and stable ID, a small pet-risk icon, a simple care schedule (water, feed, repot), and
  saving and loading a copy of the list. First version with a database.
- 0.2.0 installed, and the household's list moved into Home Assistant with a saved copy. The list
  in Home Assistant is now the real one; `dev/data/` on the Legion is an old copy for testing.
- 0.3.0 released: recognising a plant from photos, with pet risk and care advice, saved only after
  someone confirms. Care dates follow the advice; numbers and dates set by hand stay.
- First check with a real photo done in the preview on the Legion: it finished and the plant was
  saved as a rubber plant with its photo and care advice. About 3 cents.
- The Claude API key works on the Legion, and is also saved in the app's options in Home Assistant.
- Update from 0.2.0 tested: lists made by the real 0.2.0 (a made-up one with photos, care dates and
  history, and the Legion's old copy) opened in 0.3.0 with every row and photo unchanged. The app
  stores everything in `/data`, which Home Assistant keeps across updates.

## Next

1. After the update in Home Assistant: recognise the unknown plants from photos there.
2. Health checks from photos (Phase 2).
3. Garden beds, their sun and soil: still to be answered.

## Waiting on Alex

- Update Plants to 0.3.0 in Home Assistant. Save a Home Assistant backup first: 0.3.0 adds a table
  to the database, so going back to 0.2.0 needs that backup.
- Before 2027-06-30: replace the Claude API key for Plants, which expires that day (created
  2026-12-24), in both places.

## Decisions

| Date | Decision | Why |
|---|---|---|
| 2026-12-24 | Same pipeline as Wardrobe: public GitHub repo, CI, Alex's Update click releases | Proven, and Home Assistant already trusts the setup |
| 2026-12-24 | Built in Claude Code on the Legion, in Alex's Windows user, pushed to Alex's GitHub | Simplest for her: everything is already signed in |
| 2026-12-24 | AI for photos: the Claude API, with a key just for Plants | Plant photos aren't private, the local AI only runs on demand, and a separate key can be replaced without touching Wardrobe |
| 2026-12-24 | One plant list shared by the household | One place to look after all plants |
| 2026-12-24 | Pet safety is one small yellow or red icon, not a warning | Care matters more day to day |
| 2026-12-24 | A simple care schedule moves from Phase 4 to Phase 1, without phone reminders | The next job is the most useful thing to see first |
| 2026-12-24 | The list moves into Home Assistant as a saved copy, not through GitHub | The repo is public |

## Architecture impact

Lines starting with `ARCH:` are read by the weekly architecture check. Format:
`ARCH: <date>: <what changed, old → new>; may affect <what>`.

- ARCH: 2026-12-24: new planned Home Assistant app "Plants" (repo ha-plants, folder C:\dev\ha-plants on the Legion, port 8100 locally); may affect Raspberry Pi load, backup size, GitHub account
- ARCH: 2026-12-24: Home Assistant app "Plants", planned → 0.1.0 installed and running; may affect Raspberry Pi load, backup size
- ARCH: 2026-12-24: AI for Plants photos, undecided → Claude API with its own key, separate from Wardrobe's (key created, not in use yet, expires 2027-06-30); may affect Claude API costs, keys to renew
- ARCH: 2026-12-24: Plants 0.1.1 → 0.2.0, first version that stores data (SQLite database and photos in its own data folder); may affect backup size
- ARCH: 2026-12-24: Plants 0.2.0 → 0.3.0, first version that sends photos to the Claude API, only when someone asks for a check (about 3 cents each); may affect Claude API costs
