# Plants: status

Claude Code updates this file at the end of every session, then pushes it. The Plants Project
and the weekly architecture check read it from GitHub. The repo is public: no names, addresses,
keys or other personal details here.

**Updated:** 2026-12-25 (phone reminders built, not released)
**Released version:** 0.5.0
**Phase:** 4, care and reminders (the garden part of Phase 3 is still open)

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
- 0.5.0 released: light suggestions for indoor plants (indoor part of Phase 3). The app estimates
  the light from the window's direction, the distance to it and the season, looks at signs in the last
  health check, and suggests a better spot on the plant's page, to accept (opens Move) or dismiss.
  Worked out in the app, without a Claude call. Plants that are a risk for dogs are never suggested for
  another room on the ground floor. Tried in the preview on the Legion before the release.
- Update from 0.4.0 tested: lists made by the real 0.4.0 (a made-up one with 18 plants, photos, health
  checks, care advice, dates and history, and the Legion's old copy) opened in the new version with
  every row and photo unchanged. A copy saved by 0.4.0 loads too.
- Phone reminders built, not released (Phase 4, planned as 0.6.0): at 19:00 for water and food, at 9:30
  for jobs that need daylight, one per room, with Done, Tomorrow and Still damp on the notification. A
  switch for a second phone while the main user is away, holiday mode with a watering list, and a
  monthly photo reminder. Tested against a stand-in for Home Assistant, not on a real phone yet.
- Update from 0.5.0 tested: lists made by the real 0.5.0 (a made-up one with 18 plants, photos, health
  checks, care advice, dates and light answers, and the Legion's old copy) opened in the new version
  with every row and photo unchanged. A copy saved by 0.5.0 loads too.

## Next

1. Phone reminders: try them in the preview on the Legion, then release as 0.6.0. The code is in the
   folder on the Legion, not committed, because only releases change the app's code. The release has to
   turn on `homeassistant_api` in `plants/config.yaml`, once Alex agrees, and correct the line about it
   in `CLAUDE.md`. After the update: choose the phones under Reminders and press "Send a test".
2. After the update in Home Assistant: check that all plants and photos are there.
3. In Home Assistant under Rooms: fill in every room's window (a room can also have none, or be open to
   a room with one), and move plants that stand in another room than the list says.
4. Recognise the unknown plants from photos in Home Assistant. Without a type there's no light advice.
5. Garden beds, their sun and soil: still to be answered. Needed for the garden part of Phase 3, which
   also has the frost warnings.
6. Photos are now kept instead of replaced, so backups grow. A saved copy of the list can be loaded
   up to 200 MB; look at that limit when the list gets near it.

## Waiting on Alex

- OK for the phone reminders: Plants needs access to Home Assistant (`homeassistant_api: true`), to send
  notifications, hear their buttons and see whether the main user is home. That access can do more than
  the app uses. Nothing is sent until someone chooses a phone in Plants.
- No test reminder can be sent from the Legion, which has no access to Home Assistant. The first real
  test is the "Send a test" button after the update.
- For 0.6.0, save a Home Assistant backup first: it adds tables to the database, so going back to 0.5.0
  needs that backup.

- Update Plants to 0.5.0 in Home Assistant. Save a Home Assistant backup first: 0.5.0 adds a table to
  the database, so going back to 0.4.0 needs that backup.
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
| 2026-12-25 | Reminders at 19:00, and at 9:30 for jobs that need daylight, one per room with buttons | She wants to tick off jobs without opening the app |
| 2026-12-25 | Reminders go to the main user's phone; a switch sends them to Alex's instead while the main user is away | Someone at home has to do the job |
| 2026-12-25 | "Still damp" makes the app wait longer next time, but never changes a number set by hand | It learns each plant, and overwatering is common in winter |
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
- ARCH: 2026-12-25: planned, not released: Plants without access to Home Assistant → may use the Home Assistant API (sends notifications to phones, listens for their buttons, reads one person's home or away state); may affect the household's other phone reminders (Wardrobe's morning one may arrive around the same time as the 9:30 one)
