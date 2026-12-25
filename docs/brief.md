# Plants: app brief

This is the master copy of what the Plants app is for. The Claude Project and Claude Code both read it. Change it only through Claude Code, so there is one copy.

## What it is

Plants is a household app for keeping plants healthy. It runs inside Home Assistant as an app, like Wardrobe, and opens from the Home Assistant sidebar on a phone or laptop.

Alex's wife owns the app: she decides what it does and how it looks. Alex approves each release by clicking **Update** in Home Assistant.

## Who uses it

- **Alex's wife:** main user and builder. She is not a developer and works in plain English.
- **Alex:** occasional user, release approver, Home Assistant owner.
- Both open Home Assistant in the Companion app on Android, each with their own login.

## The plants

- Indoor plants, room by room, on the ground, first and second floors.
- Garden beds and borders.

## Pets

The household has a cat and a dog. Which pets can reach a plant depends on where it stands:

| Where | Pets that can reach it |
|---|---|
| Garden and ground floor | Cat and dog |
| First and second floor | Cat only |

- Every plant records its risk for cats and for dogs, separately: safe, mild (usually a mild upset), high (can be serious) or not known yet.
- Pet safety stays in the background. A plant that's a risk to a pet that can reach it gets one small icon: yellow for a mild risk, red for a high one. The details are one quiet line on the plant's card. No big warnings.
- The app works the risk out again whenever the plant moves.
- Cats climb, so a high shelf doesn't make a plant safe.
- Treatments must be safe for the pets that can reach the plant.

## What the app should do

Each phase below is a proposal. The Project's roadmap page holds the plan as it changes.

### Phase 0: Set up and prove the pipeline

- Empty app (0.1.0) released through GitHub and installed in Home Assistant.
- Roadmap page created in the Claude Project.
- The open questions at the bottom answered.

### Phase 1: Plant register

- Add a plant from photos: the AI suggests the species and a care profile, and she confirms or corrects it.
- Each plant has a place: a room and its floor (indoors) or a bed (garden), plus a spot such as "east window sill".
- Each plant has a care profile: light, water, humidity, temperature, soil, feeding, repotting and pruning.
- Each plant shows a small icon when it's a risk to a pet that can reach it (see Pets).
- A list by floor and room, and a card per plant, easy to use on a phone. The care that's due comes first; the plant's spot isn't shown on either.
- A simple care schedule, moved forward from Phase 4: watering, feeding and repotting, with how often, when it was last done, and a button to mark it done. How often starts as an estimate by plant type, marked as an estimate and easy to change. The top line of each plant in the list is its next job: yellow when it's due soon, red when it's late.

### Phase 2: Health from photos

- A photo timeline per plant, so changes are visible over weeks.
- A health check from a new photo: leaf colour, spots, pests, wilting, leggy growth. The AI compares it with earlier photos of the same plant.
- When something is wrong, a treatment plan: likely cause, steps, what to check and when, and a follow-up date. The plan prefers the least toxic option and flags anything unsafe for the pets that can reach the plant.
- If the AI isn't sure, it says so and asks for a closer or better-lit photo rather than guessing.

### Phase 3: Light and placement

- Indoors: rooms with the direction each window faces. The app suggests moving a plant when its light doesn't fit its needs, for example leaning, pale or scorched leaves.
- Garden: beds with their sun hours and soil. The app plans positions and checks neighbours: good companions, plants that compete or harm each other, and mature size.
- Seasonal moves, such as bringing tender plants in before frost, using Home Assistant's weather forecast.
- Every suggested move checks pets: a plant that's toxic to dogs is never suggested for the ground floor or the garden.

### Phase 4: Care schedule and reminders

- The simple schedule is in Phase 1, and treatment follow-ups are in Phase 2. Still to come here: better timing by how the plant is doing.
- Reminders through Home Assistant notifications, decided on 2026-12-25:
  - At 19:00 when watering or feeding is due. At 9:30 for jobs that need daylight: repotting, health checks and new photos. Nothing due means no notification.
  - One notification per room, with buttons that work without opening the app: Done, Tomorrow and Still damp. Tapping it opens the list, to tick off one plant.
  - They go to the main user's phone. A switch in the app sends them to Alex's phone instead while the main user isn't home. The phones and the person are chosen in the app, never written in the repo.
  - The household's other reminders, Wardrobe's included, stay as they are.
- "Still damp" skips a watering and makes the app wait longer next time, so it learns each plant, separately for summer and winter. A number of days set by hand stays.
- Holiday mode: no reminders while everyone is away, and a simple watering list for whoever looks after the plants.
- A monthly reminder for new photos, to catch problems early.

### Later: Home Assistant entities, sensors and dashboards

Not needed now. Design for them from the start:

- **Plants as entities.** Each plant gets a stable ID that never changes (for example `monstera_living_room`), and its room matches a Home Assistant area.
- **Moisture sensors.** A plant can be linked to a soil sensor's entity ID where one exists. Sensors would most likely be Zigbee, through the existing Zigbee2MQTT.
- **Dashboards.** Plant status cards on the main Home Assistant dashboards, possibly the Nest Hub one.

How the entities are made is an open decision, to be settled when this phase starts:

| Option | What it means |
|---|---|
| The app publishes its own entities | Like Wardrobe's `sensor.wardrobe_today_*`. Full control; the app does the work. |
| Home Assistant's built-in Plant Monitor | Combines moisture, temperature, light and battery sensors into a `plant.*` entity with a problem state. Configured in YAML. |
| The community "Home Assistant Plant" integration (HACS) | Plants as devices, thresholds by species from OpenPlantbook, a matching card. It replaces the built-in `plant` integration, so the two can't be mixed. |

Anything installed in Home Assistant itself belongs to the Home Assistant project, so this choice needs Alex.

## How it's built

- Same pipeline as Wardrobe: a public GitHub repo under Alex's account, CI on every push, Home Assistant installs it as an app, Alex's **Update** click releases it.
- Built in Claude Code on Alex's Legion laptop, in `C:\dev\ha-plants`. Claude runs every command; she never types into a terminal or uses git.
- Stack copied from Wardrobe: Python with Starlette and Uvicorn, a static web page, SQLite, Home Assistant's base image.

## AI for photos

Decided on 2026-12-24: the Claude API, with a key just for Plants, separate from Wardrobe's, and with its expiry date written down in `context/status.md`. Plant photos aren't private, and the local AI on the Legion only runs on demand, so it can't serve the app all day. Keep the AI behind one small interface so a local model could be added later.

Alex creates the key and puts it in the two places listed under Rules himself.

## Rules

- Photos and the database never go into git. The repo is public and history is permanent.
- Strip location data (EXIF GPS) from every photo before it is stored or sent to the AI.
- Resize photos before storing them (about 1600 px on the long side). They are part of every Home Assistant backup.
- No names, addresses or other personal details in the repo, including in `context/status.md`.
- The API key lives only in the app's options in Home Assistant and in `dev/.env` on the Legion. Never in the repo.

## Open questions for Phase 0

The app's owner answers these herself in the Claude Project. They don't need Alex.

1. Which plants are there now, roughly how many indoors and in the garden?
2. Which rooms have plants, which floor is each on, and which direction does each window face?
3. Which garden beds are there, how many hours of direct sun does each get, and what is the soil like?
4. Any plants already struggling that should be the first test?
5. Settled on 2026-12-24: the AI for photos is the Claude API, with a key just for Plants.
6. Should Alex's plants and hers be one shared list, or does each person have their own?
