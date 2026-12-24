# Plants: status

Claude Code updates this file at the end of every session, then pushes it. The Plants Project
and the weekly architecture check read it from GitHub. The repo is public: no names, addresses,
keys or other personal details here.

**Updated:** 2026-12-24 (starter kit)
**Released version:** none yet
**Phase:** 0, set up

## Done

- Starter kit unpacked: delivery pipeline copied from Wardrobe, empty app 0.1.0 ready to release.

## Next

1. First-time setup with Alex: push to GitHub, release 0.1.0, install Plants in Home Assistant.
2. Answer the open questions in `docs/brief.md` in the Plants Project.
3. Decide the AI for photos (recommended: Claude API with a key just for Plants).

## Waiting on Alex

- First-time setup (see "First-time setup" in CLAUDE.md).

## Decisions

| Date | Decision | Why |
|---|---|---|
| 2026-12-24 | Same pipeline as Wardrobe: public GitHub repo, CI, Alex's Update click releases | Proven, and Home Assistant already trusts the setup |
| 2026-12-24 | Built in Claude Code on the Legion, in Alex's Windows user, pushed to Alex's GitHub | Simplest for her: everything is already signed in |

## Architecture impact

Lines starting with `ARCH:` are read by the weekly architecture check. Format:
`ARCH: <date>: <what changed, old → new>; may affect <what>`.

- ARCH: 2026-12-24: new planned Home Assistant app "Plants" (repo ha-plants, folder C:\dev\ha-plants on the Legion, port 8100 locally); may affect Raspberry Pi load, backup size, GitHub account
