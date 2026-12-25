# Plants

Plants keeps track of the household's indoor and garden plants. Open it from
**Plants** in the Home Assistant sidebar, on a phone or a computer.

## What it does today

- **Plants:** one list for the whole household, by floor and room. Each plant has
  a photo, its type, its spot and notes. Add, edit, move or remove plants
  whenever you like.
- **Care:** the top line of each plant is its next job: watering, feeding or
  repotting. Yellow means due soon, red means late. Press **Done** when you've
  done it. How often starts as an estimate for the type of plant; choose
  **Change** on the plant to set your own number. Feeding and repotting wait for
  spring.
- **Recognising a plant from photos:** choose **Recognise from a photo** on a
  plant's page, or add photos when you add a plant. The app suggests what it is
  and how sure it is, the risk for cats and for dogs, and the care it needs. Check
  it, change what's wrong and save. If you change the plant type, **Look up its
  care** gets the care for that one. Care then follows the plant, but numbers and
  dates you set yourself stay. Suggestions can be wrong, so check a plant's risk
  for pets elsewhere too if it matters.
- **Photos over time:** new photos join the earlier ones, each with the day it was
  taken, so you can see a plant change. Tap a small photo to see it large, put it
  on top or remove it.
- **Health checks:** choose **Check its health** on a plant's page and add one or
  more new photos. The app says how the plant is doing, compared with its earlier
  photos. If something is wrong, you get the likely cause, what to do, and a day
  to check again. If it isn't sure, it asks a simple question or for a better
  photo. Nothing changes until you save. Then the next check shows up as the
  plant's next job, and you can mark it done or move it. Your watering, feeding
  and repotting stay as they are. A check can be wrong. Treatments are meant to be
  safe for the pets that can reach the plant, but always follow a product's label.
- **Light and a better spot:** the app works out roughly how much light an indoor
  plant gets, from the way the window faces, how close the plant stands to it and
  the season. It also looks at signs in the last health check, such as leaning or
  scorched leaves. When that doesn't fit the plant, its page suggests another spot
  and says why, and the list shows **Light tip**. **Move it** opens the move form,
  already filled in. **No, leave it here** hides the suggestion until something
  changes. A plant that's a risk for dogs is never suggested for a room on the
  ground floor, and a plant whose risk isn't known is never suggested for a room
  that more pets can reach. It's a rough estimate, made without Claude, so it
  costs nothing. Plants without a confirmed type get no suggestions, and neither
  do garden plants.
- **Rooms and garden beds:** each room has its floor and the direction its
  window faces. A room can also have no window, or none of its own but be open to
  a room that has one.
- **Pet safety:** a small paw next to the name means a pet can reach a plant
  that's a risk to it: yellow for a mild risk, red for a high one. The cat reaches
  every floor and the garden, the dog only the ground floor and the garden. No
  paw can also mean the risk isn't known yet; the plant's own page says so.

- **Reminders:** open **Reminders** and choose a phone. At 19:00 you get a
  notification when a plant needs water or food, and at 9:30 for jobs that need
  daylight: repotting, health checks and, once a month, new photos. There's one
  per room, and none when nothing is due. **Done** marks everything in it as done.
  **Tomorrow** puts it away until the next day. **Still damp** skips the watering.
  To do plants one by one, tap the notification. A second phone can take over
  while the first person isn't home, if you turn that on.
- **Still damp:** the app looks again after a few days and waits longer between
  waterings from then on, separately for summer and winter and never more than
  three times the usual. A number of days you set yourself stays. **Change** on the
  plant goes back to the usual number.
- **Holiday:** fill in the days you're away under **Reminders**. Until you're back
  there are no reminders, and you get a watering list to send or print.

Garden planning follows in a later version.

## Moving your list from another copy of Plants

1. In the Plants app that has your list, open **Rooms** and choose **Save a copy**.
2. In the empty Plants app, choose **Load a saved copy** and pick that file.

A copy only loads into an app without plants, so it can't overwrite a list.

## Options

- **Log level:** how much the app writes to its log. Leave it on `info`
  unless you're chasing a problem.
- **Claude API key:** a key made just for Plants, for the photo checks. Without
  it everything else still works. If you don't see the field, turn on **Show
  unused optional configuration options**. The key is saved with the app's
  settings, so it's also in Home Assistant backups. Restart the app after you
  change it.
- **Claude model:** leave it empty to use the usual model.

## Data and backups

Everything the app stores lives in its own data folder and is included in
Home Assistant backups. Photos are made smaller, and location and other hidden
details are removed before they're saved.

Plants uses Home Assistant only to send notifications, to hear their buttons, and
to see whether the person you chose is home. The names of plants and rooms are in
the notifications, which travel the same way as Home Assistant's own.

A photo check sends the photos you chose to Anthropic, the company behind Claude,
together with the plant type if you typed one, whether it stands indoors or in the
garden, and which way the window faces. A health check also sends up to three
earlier photos of the plant, its care dates, the last health check, which pets can
reach it, and what you typed for that check. It doesn't send the plant's name or
notes. Location and other hidden details are
removed first. Nothing is sent unless someone presses the button, and each check
costs a few cents.
