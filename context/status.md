# Plants: status

Claude Code updates this file at the end of every session, then pushes it. The Plants Project
and the weekly architecture check read it from GitHub. The repo is public: no names, addresses,
keys or other personal details here.

**Updated:** 2026-12-24 (light suggestions built, not released)
**Released version:** 0.4.0
**Phase:** 3, light and placement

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
- 0.3.0 installed: Home Assistant runs it with the household's real list.
- 0.4.0 released: health checks from photos (Phase 2). Photos over time with their dates, a check
  from new photos next to earlier ones, a question when causes look alike, a treatment plan that
  keeps to what's safe for the pets that can reach the plant, and a follow-up that shows as the
  plant's next job. Nothing changes until someone saves; care dates and numbers stay.
- First real health check done in the preview on the Legion: it finished, asked a question, looked
  again after the answer, and was saved with a follow-up. A few cents for each look.
- Update from 0.3.0 tested: lists made by the real 0.3.0 (a made-up one with 18 plants, photos, care
  advice, dates and history, and the Legion's old copy) opened in the new version with every row and
  photo unchanged.
- 0.4.0 installed: Home Assistant runs it with the household's real list.
- Light suggestions for indoor plants built (indoor part of Phase 3), not released. The app estimates
  the light from the window's direction, the distance to it and the season, looks at signs in the last
  health check, and suggests a better spot on the plant's page, to accept (opens Move) or dismiss.
  Worked out in the app, without a Claude call. Plants that are a risk for dogs are never suggested for
  the ground floor. The code is in the Legion folder, not committed, waiting for the owner to try it.
- Update from 0.4.0 tested: lists made by the real 0.4.0 (a made-up one with 18 plants, photos, health
  checks, care advice, dates and history, and the Legion's old copy) opened in the new version with
  every row and photo unchanged. A copy saved by 0.4.0 loads too.

## Next

1. The app's owner tries the light suggestions on the Legion; change what they ask for.
2. Release it as 0.5.0 when someone says "release it" (version and changelog still to do). It adds a
   table to the database, so going back to 0.4.0 needs a Home Assistant backup from before.
3. After that update, in Home Assistant under Rooms: fill in every room's window (a room can also have
   none, or be open to a room with one), and move plants that stand in another room than the list says.
4. Recognise the unknown plants from photos in Home Assistant. Without a type there's no light advice.
5. Garden beds, their sun and soil: still to be answered. Needed for the garden part of Phase 3, which
   also has the frost warnings.
6. Photos are now kept instead of replaced, so backups grow. A saved copy of the list can be loaded
   up to 200 MB; look at that limit when the list gets near it.

## Waiting on Alex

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
| 2026-12-24 | Photos are kept and lined up by date instead of replaced | Changes show over weeks, and a health check can compare |
| 2026-12-24 | Light suggestions are worked out in the app, without a Claude call | Free, instant, and the app already stores what it needs |
| 2026-12-24 | A health check never changes watering, feeding or repotting | Dates and numbers set by hand stay in charge |

## Architecture impact

Lines starting with `ARCH:` are read by the weekly architecture check. Format:
`ARCH: <date>: <what changed, old → new>; may affect <what>`.

- ARCH: 2026-12-24: new planned Home Assistant app "Plants" (repo ha-plants, folder C:\dev\ha-plants on the Legion, port 8100 locally); may affect Raspberry Pi load, backup size, GitHub account
- ARCH: 2026-12-24: Home Assistant app "Plants", planned → 0.1.0 installed and running; may affect Raspberry Pi load, backup size
- ARCH: 2026-12-24: AI for Plants photos, undecided → Claude API with its own key, separate from Wardrobe's (key created, not in use yet, expires 2027-06-30); may affect Claude API costs, keys to renew
- ARCH: 2026-12-24: Plants 0.1.1 → 0.2.0, first version that stores data (SQLite database and photos in its own data folder); may affect backup size
- ARCH: 2026-12-24: Plants 0.2.0 → 0.3.0, first version that sends photos to the Claude API, only when someone asks for a check (about 3 cents each); may affect Claude API costs
- ARCH: 2026-12-24: Plants 0.3.0 → 0.4.0, photos are kept instead of replaced, and health checks send photos to the Claude API when someone asks (a few cents each); may affect backup size over time, Claude API costs
