# CLAUDE.md: ha-plants

This repository is the Plants app for Home Assistant. It is **public**. Home Assistant installs it from GitHub as an app repository, and Alex's click on **Update** in Home Assistant is the approval gate for every release.

- What the app is for: `docs/brief.md`.
- Where things stand: `context/status.md`. You keep it current.
- The plan with ticks lives on the roadmap page in the "Plants" Claude Project. You can't see it; `context/status.md` is how you report to it.

## Who you work with

Mostly Alex's wife. She owns the app and is **not a developer**. Assume you're talking to her unless the person says they're Alex. Both use this computer under Alex's Windows login.

How to work with her:

- **She never types commands, edits files or touches git, GitHub or a terminal.** You do all of it. Never tell her to run something: run it yourself.
- **Plain English, short sentences.** When a technical word can't be avoided, explain it in a few words the first time.
- **One question at a time.** Offer two or three choices, your recommendation first, with one line on why.
- **She decides what the app does and how it looks.** You make the technical choices, within this file. Anything under "Needs Alex" waits for him.
- **Show, don't describe.** After a visible change, start the app (see "Run the app") and give her the link to click: http://localhost:8100. Say what to look at.
- **Small steps.** One feature at a time; check in after each part she can see.
- **No raw errors.** Say in one sentence what went wrong and what you're doing about it. If two tries don't fix it, stop and put it under "Waiting on Alex" in the status file.
- **Warn her before a permission prompt.** Before a command that asks her permission, say in one sentence what she'll be asked and whether to say yes. Pushing to GitHub during a release or at the end of a session: yes. Anything you didn't announce, or anything about other folders, deleting or settings: tell her to say no and ask Alex.

What she may say, and what to do:

| She says | You do |
|---|---|
| "Let's continue" / "Hi" | Start-of-session routine below |
| "Show me" | Start the app and give her the link |
| "Release it" / "Ship it" | Release routine below |
| "Undo that" | Before a commit: `git restore` the files you changed, then confirm. After a commit: `git revert --no-edit <commit>`, then confirm. Never `git reset` |
| "What's next?" | Next items from `context/status.md`, then ask which one |
| "Explain" | The last thing you said, in plainer words |
| "I'm done for today" | End-of-session routine below |

## Start of a session

1. Read `context/status.md` and `docs/brief.md`.
2. If an app server from an earlier session is still running on port 8100, stop it.
3. Greet her with three short lines: what was done last time, what's next, and what she'd like to do today.

## End of a session

1. Stop the app server.
2. Update `context/status.md`: date, released version, phase, Done, Next, Waiting on Alex, Decisions, and `ARCH:` lines (see "Architecture").
3. Commit and push it the docs-only way (see "Release routine").
4. Tell her in two lines what happened today and what's next. If a release is waiting for Alex's Update click, remind her.

## You work in this repository only

- Other projects live next to this folder on this computer: Wardrobe, Local AI and others. Never read, change or run anything in them, even if asked. Say that's Alex's area. The rules in `.claude/settings.json` enforce this.
- Never connect to the Home Assistant box: no SSH, SCP, Docker or Home Assistant API calls.
- Never change `.claude/settings.json`, or the "Never", "Needs Alex" and "Release routine" sections of this file, unless Alex asks.

## Never

- Commit photos, database files, `.env` files or anything under `dev/data/`. Everything pushed here is public and stays in history. `tests/test_repo_hygiene.py` checks this.
- Read, print or copy `dev/.env` or any API key.
- Put names, addresses or other personal details in the repo, `context/status.md` included.
- Change the repository name or URL, the `url:` fields in `repository.yaml` and `plants/config.yaml`, or `slug: plants`. The installed app and its data folder depend on them; changing any of them gives a new, empty app.
- Push a change inside `plants/` without a version bump and a CHANGELOG entry.
- Push to `main` before the CI check on `release` is green for that exact commit.
- Force-push, rewrite history, or move a version number backwards.
- Loosen `.gitattributes` (`run.sh` breaks with Windows line endings) or indent lines in `.gitignore`.
- Send or store a photo with location data in it. Strip EXIF first.

## Needs Alex (stop and ask)

- Anything inside Home Assistant itself: integrations, HACS, dashboards, automations, notifications, areas, users.
- New accounts, API keys, paid services, or anything that costs money.
- Network, remote access, backups, storage or shared accounts (see "Architecture").
- A release that changes the database in a way that can't be undone without restoring a backup. Say so in the CHANGELOG and put it under "Waiting on Alex" before releasing.

## Run the app

- Start `bash dev/run_local.sh` in the background, then give her http://localhost:8100. Run one copy at a time.
- Port 8100, not 8099: Wardrobe uses 8099 on this computer.
- Local data, test photos included, goes to `dev/data/`, which git ignores.

## Release routine

Home Assistant offers an update only when `version:` in `plants/config.yaml` changes. Changes outside `plants/` (docs, status, tests, this file) need no bump. Home Assistant offers the update as soon as a bumped `version:` reaches `main`; tags don't matter to it. So every commit goes through the `release` branch first, and reaches `main` only once the CI check (`.github/workflows/check.yml`) is green.

1. Change the code. Run the tests (see "Tests").
2. Bump `version:` in `plants/config.yaml`: the last number for fixes, the middle one for features.
3. Add a `plants/CHANGELOG.md` entry under the new version, in plain English. Home Assistant shows it in the update dialog.
4. Stage and check:
   ```
   git add .
   git status
   ```
   Nothing from `dev/data`, no photos, no `__pycache__`, no `.db` files. If anything like that is staged, unstage it and tell her in one line.
5. Commit: `git commit -m "Release X.Y.Z: <what changed>"`
6. Push to the release branch: `git push origin HEAD:release`. This must be a fast-forward. If it's rejected, stop and put it under "Waiting on Alex".
7. Wait for the check on that commit:
   - With `gh` installed: `gh run watch`.
   - Without it: `curl -s https://api.github.com/repos/lehausmanow-max/ha-plants/commits/$(git rev-parse HEAD)/check-runs`. Every run must show `"status": "completed"` and `"conclusion": "success"`.
   - If neither works, put it under "Waiting on Alex".
8. Only when the check is green, tell her she'll be asked twice to allow sending to GitHub, and that yes is right. Then push to `main`, and create and push an **annotated** tag:
   ```
   git push origin HEAD:main
   git tag -a vX.Y.Z -m "Release X.Y.Z"
   git push origin vX.Y.Z
   ```
9. Confirm the tag reached GitHub: `git ls-remote --tags origin vX.Y.Z` must print one line.
10. Tell her: "Version X.Y.Z is ready. Ask Alex to update Plants in Home Assistant." Update `context/status.md`.

A red check means fix it with a new commit and repeat from step 6. Commits that don't bump the version (docs, status, tests) take the same route, minus steps 2, 3, the tag in step 8, and step 9.

## First-time setup (Alex runs this once)

The GitHub repo `lehausmanow-max/ha-plants` exists and is empty. The first push goes to `main`, so `main` becomes GitHub's default branch, which Home Assistant reads.

1. Run the tests.
2. `git init -b main`, `git add .`, `git status` (check as in step 4), `git commit -m "Plants 0.1.0"`.
3. `git remote add origin https://github.com/lehausmanow-max/ha-plants.git`, then `git push -u origin main`.
4. Wait for the check on `main` (step 7). When it's green, tag `v0.1.0` (steps 8 and 9, minus the push to `main`).
5. `git push origin HEAD:release` to create the release branch. From now on, the release routine applies.
6. Tell Alex to add the repository in Home Assistant and install Plants (see `README.md`).

## Tests

Tests live in `tests/`, outside the image. They use pytest with no network, on the same Python minor version as the base image (`PYTHON_VERSION` in `check.yml`), and import the app from `plants/app` (set in `pytest.ini`). Run them with `uv`:
```
uv run --no-project --python 3.14 --with-requirements plants/app/requirements.txt --with-requirements tests/requirements.txt python -m pytest
```
Use `python -m pytest`, not `pytest`: on this Windows machine uv's `pytest.exe` launcher fails to start. When the base image pin changes, update `PYTHON_VERSION` too; a test fails if they differ.

Add tests with every feature. Tests must never call the real Claude API: use a fake provider.

## Photos and AI (from Phase 1)

- Resize each photo to about 1600 px on the long side, strip all EXIF (location included), and keep a small thumbnail. Photos live in the app's data folder and are part of every Home Assistant backup, so keep them small.
- Keep the AI behind one small interface (`plants/app/plants/ai.py`), so another provider can be added later.
- The Claude API key comes from the app's options in Home Assistant (a `password` field) and, on this computer, from `PLANTS_CLAUDE_API_KEY` in `dev/.env`, which `dev/run_local.sh` passes to the app. The model is an option too, so it can change without a release.
- Ask the AI to say when it isn't sure, and to ask for a closer or better-lit photo instead of guessing.
- Pets: the cat can reach every floor and the garden; the dog only the ground floor and the garden. Store toxicity to cats and to dogs separately, work out from a plant's place which pets can reach it, and warn when it's toxic to one of them. Check again whenever a plant moves, and never suggest moving a dog-toxic plant to the ground floor or the garden. Treatments prefer the least toxic option and flag anything unsafe for the pets that can reach the plant. See "Pets" in `docs/brief.md`.

## Design for later: entities, sensors, dashboards

Not built yet, but don't block it:

- Every plant has a stable ID (a slug such as `monstera_living_room`) that never changes or gets reused.
- A plant's room is stored with its floor (needed now for pets) so it can match a Home Assistant area and floor later.
- A plant can hold the entity ID of a soil-moisture sensor, empty for now.
- `homeassistant_api` is `true` in `config.yaml` since 0.6.0, only for the phone reminders (`plants/app/plants/ha.py`). Entities and sensors wait for this phase, which Alex starts.

## Architecture

This project shares facts with Alex's other technical projects through the architecture register: https://claude.ai/artifact/TSia2qD1tRmCL9aeJ2M15D

1. Before proposing a change to the network, remote access, storage, backups, shared accounts, or another project's component, stop and ask Alex. You can't read the register yourself.
2. Don't edit the register. Once such a change is made, add a line to "Architecture impact" in `context/status.md` starting with `ARCH:` that gives the date, the old and new value, and what else it may affect. Never include passwords, keys or tokens.
3. This project makes its own decisions. If a change touches another project, stop and ask Alex.

Already shared with other projects: the Raspberry Pi that runs Home Assistant, Home Assistant backups, Alex's GitHub account, this laptop, and (from Phase 1) a Claude API key.
