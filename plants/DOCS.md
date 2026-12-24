# Plants

Plants keeps track of the household's indoor and garden plants. Open it from
**Plants** in the Home Assistant sidebar, on a phone or a computer.

## What it does today

For now, Plants is an empty page that proves the app installs and updates. The
plant register, photo health checks, placement advice and reminders follow
in later versions; the changelog lists what each update adds.

## Options

- **Log level:** how much the app writes to its log. Leave it on `info`
  unless you're chasing a problem.
- **Claude API key:** a key made just for Plants, for the photo features in
  later versions. Nothing uses it yet. If you don't see the field, turn on
  **Show unused optional configuration options**. The key is saved with the
  app's settings, so it's also in Home Assistant backups.

## Data and backups

Everything the app stores lives in its own data folder and is included in
Home Assistant backups.
