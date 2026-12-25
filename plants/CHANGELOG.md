# Changelog

## 0.6.0

- **Save a Home Assistant backup before this update.** Your plants, photos,
  health checks, care settings and dates stay as they are, but going back to
  0.5.0 afterwards only works with a backup.
- **Reminders on the phone:** at 19:00 when a plant needs water or food, and at
  9:30 for jobs that need daylight, such as repotting and health checks. One
  notification per room, and none when nothing is due. **Done**, **Tomorrow** and
  **Still damp** work from the notification itself. Tap it to open the list.
- **Reminders are off until you choose a phone.** Open **Reminders**, choose the
  phone and press **Send a test**.
- **A second phone:** a switch that sends the reminders there instead while the
  first person isn't home.
- **Still damp:** skips this watering and waits longer from then on, so the app
  learns each plant, separately for summer and winter. A number of days you set
  yourself stays.
- **Holiday:** fill in the days you're away. Reminders stop, and you get a
  watering list, with photos, for whoever looks after the plants.
- **New photos:** once a month, a reminder for plants without a recent photo.
- New permission: Plants may now use Home Assistant, to send the notifications,
  hear their buttons and see whether someone is home.

## 0.5.0

- **Save a Home Assistant backup before this update.** Your plants, photos,
  health checks, care settings and dates stay as they are, but going back to
  0.4.0 afterwards only works with a backup.
- **Light tips:** the app works out roughly how much light an indoor plant gets,
  from the way the window faces, how close the plant stands to it, the season and
  the last health check. When that doesn't suit the plant, it suggests a better
  spot and says why. **Move it** opens the move form, already filled in. **No,
  leave it here** hides the tip until something changes.
- **Safe for the pets:** a plant that's a risk for dogs is never suggested for
  another room on the ground floor. If the risk isn't known, the app doesn't
  suggest a room that more pets can reach.
- **Rooms:** a room can now also have no window of its own but be open to a room
  that has one. After the update, open **Rooms** and check that every room has
  the right window direction, because the tips depend on it.
- Plants need a confirmed type before they get tips. The tips are rough
  estimates and cost nothing.

## 0.4.0

- **Save a Home Assistant backup before this update.** Your plants, photos, care
  advice and dates stay as they are, but going back to 0.3.0 afterwards only
  works with a backup.
- **Check its health:** add a new photo on a plant's page and the app tells you
  how the plant is doing, compared with its earlier photos. If something is
  wrong, you get the likely cause, what to do, and a day to check again. When
  two causes look alike it asks a simple question, and when it can't tell it
  asks for a better photo.
- **Next check:** after you save, the next check shows up as the plant's next
  job, with the same yellow and red. Mark it done, or move it to another day.
  Watering, feeding and repotting stay as you set them.
- **Safe for the pets:** treatments start with the gentlest one that works, and
  say what to watch for with the pets that can reach the plant.
- **Photos over time:** a new photo no longer replaces the old one. All photos
  line up by the day they were taken, and you can remove the ones you don't want.
  Home Assistant backups slowly grow because of this.
- Health checks use the same **Claude API key** as recognising plants. Each one
  costs a few cents and only runs when you ask for it.

## 0.3.0

- **Save a Home Assistant backup before this update.** Your plants, photos and
  care dates stay as they are, but going back to 0.2.0 afterwards only works
  with a backup.
- **Recognise a plant from photos:** the app suggests what it is and how sure it
  is, names a lookalike when that matters, and asks for a better photo when it
  can't tell. It also suggests the risk for cats and for dogs, and what the
  plant needs. You check it and change what's wrong; nothing is saved before
  that.
- **Care follows the plant:** after you save, watering, feeding and repotting
  follow that plant's needs. Numbers and dates you set yourself stay.
- **What it likes:** light, water, humidity, temperature, soil, feeding,
  repotting and pruning, on the plant's own page.
- Photo checks need the **Claude API key** in the app's options. Each check
  costs a few cents and only runs when you ask for it. Location details are
  removed from photos before they're sent.

## 0.2.0

- **Your plant list:** add, edit, move and remove plants, each with a photo,
  sorted by floor and room. Garden beds work too.
- **Care:** every plant shows its next watering, feeding or repotting. Yellow
  means due soon, red means late. Press **Done** when you've done it. How often
  starts as an estimate that you can change. No phone reminders yet.
- **Pet safety:** a small paw marks plants that are a risk to a pet that can
  reach them, yellow for mild and red for high.
- **Photos** are made smaller, and location details are removed before saving.
- **Save a copy** and **Load a saved copy** move a list from one Plants app to
  another. After this update the list in Home Assistant is empty: load your copy
  to fill it.
- This is the first version with a database. Nothing you had before changes.

## 0.1.1

- New option: **Claude API key**, a hidden field for the key that the photo
  features will use later. Nothing uses it yet, and the app runs without it.

## 0.1.0

- First version: an empty Plants page that opens from the Home Assistant
  sidebar. It proves the release route works; plants come in 0.2.0.
- No database yet.
