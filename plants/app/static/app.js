// The Plants page. All URLs are relative on purpose: Home Assistant's Ingress serves the
// app under a path prefix. Care dates and pet safety are worked out by the app's server, never here.

const FLOORS = ["Ground floor", "First floor", "Second floor"];
const WINDOWS = {
  n: "north", ne: "north-east", e: "east", se: "south-east",
  s: "south", sw: "south-west", w: "west", nw: "north-west",
};
const JOBS = { water: "Water", feed: "Feed", repot: "Repot" };
const URGENCY = { late: "Late", soon: "Due soon" };

const view = document.getElementById("view");
const toastBox = document.getElementById("toast");
let state = { places: [], plants: [] };
let filter = "all";
let listScroll = 0;

// --- Small helpers ----------------------------------------------------------

// Builds an element. Text is always added as text, so a plant name can't break the page.
function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "class") el.className = v;
    else if (v === true) el.setAttribute(k, "");
    else if (v !== false && v != null) el.setAttribute(k, v);
  }
  el.append(...children.flat().filter((c) => c != null && c !== false));
  return el;
}

async function api(path, body) {
  const options = body === undefined ? {} : { method: "POST" };
  if (body instanceof Blob) {
    options.body = body;
    options.headers = { "Content-Type": "application/octet-stream" };
  } else if (body !== undefined) {
    options.body = JSON.stringify(body);
    options.headers = { "Content-Type": "application/json" };
  }
  let response;
  try {
    response = await fetch(`api/${path}`, options);
  } catch {
    throw new Error("Can't reach the app right now. Check that it's running, then try again.");
  }
  const data = await response.json().catch(() => null);
  if (!response.ok || !data) throw new Error(data?.error || "Something went wrong. Try again in a moment.");
  return data;
}

// Sends a change and keeps the fresh list that comes back.
async function change(path, body = {}) {
  const data = await api(path, body);
  state = data;
  return data;
}

let toastTimer;
function toast(text, action, run) {
  clearTimeout(toastTimer);
  toastBox.replaceChildren(
    h("span", {}, text),
    action ? h("button", { type: "button", onclick: () => { toastBox.replaceChildren(); run(); } }, action) : "",
  );
  toastTimer = setTimeout(() => toastBox.replaceChildren(), action ? 10000 : 5000);
}

const count = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
const groupName = (place) => (place.kind === "bed" ? "Garden" : FLOORS[place.floor]);

function windowText(place) {
  if (place.kind === "bed") return "Garden bed";
  if (place.window === "none") return "No window";
  return place.window ? `Window faces ${WINDOWS[place.window]}` : "Window direction not known yet";
}

function groups(places) {
  const out = new Map();
  for (const place of places) {
    const name = groupName(place);
    out.set(name, [...(out.get(name) || []), place]);
  }
  return [...out];
}

// A small paw: yellow for a mild risk, red for a high one, nothing for the rest.
function petIcon(safety) {
  if (safety.level !== "mid" && safety.level !== "high") return null;
  const icon = h("span", { class: `paw ${safety.level}`, role: "img", "aria-label": safety.text, title: safety.text });
  icon.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><ellipse cx="5" cy="11" rx="2.4" ry="3"/><ellipse cx="9.5" cy="6" rx="2.4" ry="3.2"/><ellipse cx="14.5" cy="6" rx="2.4" ry="3.2"/><ellipse cx="19" cy="11" rx="2.4" ry="3"/><path d="M12 11c-3.2 0-6 3.6-6 6.3C6 19.4 7.5 20 9 20c1.2 0 2-.4 3-.4s1.8.4 3 .4c1.5 0 3-.6 3-2.7C18 14.6 15.2 11 12 11z"/></svg>';
  return icon;
}

const petLine = (safety) => h("p", { class: "pets" }, petIcon(safety), h("span", {}, h("b", {}, "Pets: "), safety.text));

const nextJob = (plant) => plant.care.jobs.find((j) => j.job === plant.care.next);

// Marks a job as done today, with a way back for a slip of the finger.
async function markDone(plant, job, button) {
  button.disabled = true;
  try {
    await change(`plants/${plant.id}/care/${job.job}`, { done: true });
    render();
    toast(`${plant.name}: ${JOBS[job.job].toLowerCase()} done.`, "Undo", async () => {
      try { await change(`plants/${plant.id}/care/${job.job}`, { last_done: job.last_done }); render(); } catch (e) { toast(e.message); }
    });
  } catch (e) {
    button.disabled = false;
    toast(e.message);
  }
}

const doneButton = (plant, job) => h("button", {
  class: "btn done", type: "button", "aria-label": `${JOBS[job.job]} done for ${plant.name}`,
  onclick: (event) => markDone(plant, job, event.currentTarget),
}, "Done");

function picture(plant, folder) {
  if (!plant.photo) return h("span", { class: "pic none" }, h("span", { class: "leaf", "aria-hidden": "true" }));
  return h("img", {
    class: "pic", src: `${folder}/${plant.photo}`, loading: folder === "thumbs" ? "lazy" : null,
    alt: folder === "thumbs" ? "" : `Photo of ${plant.name}`,
  });
}

function speciesText(plant) {
  if (!plant.species) return "Plant type not known yet";
  return plant.species_sure ? plant.species : `${plant.species} (a guess)`;
}

// --- The list ---------------------------------------------------------------

function card(plant) {
  const next = nextJob(plant);
  const due = next && next.level !== "later";
  const others = plant.care.jobs.filter((j) => j !== next && j.level in URGENCY).length;
  return h("li", { class: `card${due ? " due" : ""}` },
    h("a", { href: `#plant/${plant.id}` },
      picture(plant, "thumbs"),
      h("span", { class: "body" },
        h("span", { class: `next ${next ? next.level : "off"}` }, next ? next.text : "No care planned", others ? ` + ${others} more` : null),
        h("span", { class: "name" }, plant.name, petIcon(plant.safety)),
        plant.species && plant.species.toLowerCase() !== plant.name.toLowerCase()
          ? h("span", { class: "small" }, speciesText(plant)) : null)),
    due ? doneButton(plant, next) : null);
}

const urgency = (plant) => nextJob(plant)?.level;

function showList() {
  if (!state.plants.length) return showEmpty();
  const n = (level) => state.plants.filter((p) => urgency(p) === level).length;
  if (filter !== "all" && !n(filter)) filter = "all";
  const shown = state.plants.filter((p) => filter === "all" || urgency(p) === filter);

  const chip = (key, label, total) =>
    h("button", {
      type: "button", "aria-pressed": String(filter === key), "data-key": key,
      onclick: () => { filter = key; showList(); view.querySelector(`[data-key="${key}"]`).focus(); },
    }, h("b", { class: key }, total), label);

  view.replaceChildren(
    h("h1", { class: "vh" }, "All plants"),
    h("div", { class: "filters", role: "group", "aria-label": "Show plants by care" },
      chip("all", "All plants", state.plants.length),
      Object.entries(URGENCY).filter(([k]) => n(k)).map(([k, label]) => chip(k, label, n(k)))),
    ...groups(state.places.filter((pl) => shown.some((p) => p.place_id === pl.id))).map(([name, places]) =>
      h("section", { class: "floor" },
        h("h2", {}, name),
        places.map((place) =>
          h("div", { class: "room" },
            h("h3", {}, place.name),
            h("ul", { class: "cards" }, shown.filter((p) => p.place_id === place.id).map(card)))))),
  );
}

function showEmpty() {
  view.replaceChildren(h("div", { class: "empty" },
    h("span", { class: "leaf", "aria-hidden": "true" }),
    h("h1", {}, "No plants yet"),
    h("p", { class: "mute" }, "Add your first plant, or load a copy of a list you saved in Plants before."),
    h("div", { class: "row" },
      h("button", { class: "btn primary", type: "button", onclick: addPlant }, "Add a plant"),
      h("button", { class: "btn", type: "button", onclick: loadCopy }, "Load a saved copy"))));
}

// --- One plant --------------------------------------------------------------

function showPlant(id) {
  const plant = state.plants.find((p) => p.id === id);
  if (!plant) {
    view.replaceChildren(h("a", { class: "back", href: "#" }, "‹ All plants"),
      h("p", {}, "This plant isn't on the list any more."));
    return;
  }
  view.replaceChildren(
    h("a", { class: "back", href: "#" }, "‹ All plants"),
    h("article", { class: "plant" },
      h("div", { class: "photo" }, picture(plant, "photos"), photoButton(plant)),
      h("div", { class: "info" },
        h("div", {}, h("h1", {}, plant.name),
          h("p", { class: "mute" }, speciesText(plant))),
        plant.species && !plant.species_sure ? h("div", { class: "ask" },
          h("p", {}, `“${plant.species}” is a guess. Is it right?`),
          h("div", { class: "row" },
            h("button", { class: "btn primary", type: "button", onclick: () => confirmSpecies(plant) }, "Yes, that's it"),
            h("button", { class: "btn", type: "button", onclick: () => editPlant(plant) }, "No, change it"))) : null,
        carePanel(plant),
        plant.notes ? h("p", { class: "notes" }, plant.notes) : null,
        petLine(plant.safety),
        h("div", { class: "row" },
          h("button", { class: "btn", type: "button", onclick: () => movePlant(plant) }, "Move"),
          h("button", { class: "btn", type: "button", onclick: () => editPlant(plant) }, "Edit")))),
  );
}

function carePanel(plant) {
  return h("section", { class: "care" }, h("h2", {}, "Care"),
    h("ul", {}, plant.care.jobs.map((job) => {
      const off = job.level === "off";
      const often = job.every_days ? `Every ${daysText(job.every_days)}` : `About every ${daysText(job.estimate)} (estimate)`;
      return h("li", {},
        h("div", {},
          h("span", { class: `next ${job.level}` }, off ? `${JOBS[job.job]}: not needed` : job.text),
          off ? null : h("span", { class: "small" }, `${often}. ${job.last_done ? `Last done ${dayText(job.last_done)}.` : "Last time not known."}`)),
        h("div", { class: "row" },
          h("button", { class: "btn quiet", type: "button", "aria-label": `Change ${JOBS[job.job].toLowerCase()}`, onclick: () => careForm(plant, job) }, "Change"),
          off ? null : doneButton(plant, job)));
    })),
    h("p", { class: "small" }, "Feel the soil before you water. If it's still damp, wait a few days."));
}

const daysText = (n) => (n % 365 ? count(n, "day") : count(n / 365, "year"));
const dayText = (iso) => new Date(`${iso}T12:00`).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });

function careForm(plant, job) {
  const often = job.every_days || (job.level === "off" ? null : job.estimate);
  const mode = radios("mode", "How often?", [["estimate", `Use the estimate (${daysText(job.estimate)})`], ["own", "My own number"], ["never", "Not needed"]],
    job.level === "off" ? "never" : job.every_days ? "own" : "estimate");
  const days = h("input", { type: "number", name: "days", min: 1, max: 3650, inputmode: "numeric", value: often });
  const daysField = field("Every how many days?", days);
  const last = h("input", { type: "date", name: "last", value: job.last_done });
  const { form } = openForm({
    title: `${JOBS[job.job]}: ${plant.name}`,
    save: "Save",
    body: [mode, daysField, field("Last done", last, "Leave it empty if you don't know.")],
    async submit() {
      const choice = form.elements.mode.value;
      const number = Number(days.value);
      if (choice === "own" && !(Number.isInteger(number) && number > 0)) throw new Error("Fill in a whole number of days.");
      await change(`plants/${plant.id}/care/${job.job}`, {
        every_days: { estimate: null, own: number, never: 0 }[choice], last_done: last.value || null,
      });
      return () => toast("Saved.");
    },
  });
  const sync = () => { daysField.hidden = form.elements.mode.value !== "own"; };
  form.addEventListener("change", sync);
  sync();
}

function photoButton(plant) {
  const input = h("input", { type: "file", accept: "image/*", hidden: true });
  const text = plant.photo ? "Change the photo" : "Add a photo";
  const button = h("button", { class: "btn", type: "button", onclick: () => input.click() }, text);
  input.addEventListener("change", async () => {
    if (!input.files.length) return;
    button.disabled = true;
    button.textContent = "Saving the photo…";
    try {
      await change(`plants/${plant.id}/photo`, input.files[0]);
      render();
      toast("Photo saved.");
    } catch (e) {
      button.disabled = false;
      button.textContent = text;
      input.value = "";
      toast(e.message);
    }
  });
  return h("div", {}, input, button);
}

async function confirmSpecies(plant) {
  try {
    await change(`plants/${plant.id}`, { species_sure: true });
    render();
    toast(`Saved: it's ${plant.species}.`);
  } catch (e) {
    toast(e.message);
  }
}

// --- Rooms and beds ---------------------------------------------------------

function showRooms() {
  const total = (place) => state.plants.filter((p) => p.place_id === place.id).length;
  view.replaceChildren(
    h("div", { class: "head" }, h("h1", {}, "Rooms and garden beds"),
      h("button", { class: "btn", type: "button", onclick: () => placeForm() }, "Add a room or bed")),
    ...groups(state.places).map(([name, places]) =>
      h("section", { class: "floor" }, h("h2", {}, name),
        h("ul", { class: "rooms" }, places.map((place) =>
          h("li", {},
            h("div", {}, h("h3", {}, place.name),
              h("span", { class: "mute" }, `${windowText(place)} · ${count(total(place), "plant")}`)),
            h("button", { class: "btn", type: "button", "aria-label": `Edit ${place.name}`, onclick: () => placeForm(place) }, "Edit")))))),
    state.places.length ? "" : h("p", { class: "mute" }, "No rooms yet."),
    h("section", { class: "copy" },
      h("h2", {}, "Copy of your list"),
      h("p", { class: "mute" }, "Saves every room, plant and photo in one file. You can load it into a Plants app that's still empty."),
      h("div", { class: "row" },
        h("a", { class: "btn", href: "api/copy", download: "" }, "Save a copy"),
        state.plants.length ? null : h("button", { class: "btn", type: "button", onclick: loadCopy }, "Load a saved copy"))),
  );
}

function loadCopy() {
  const input = h("input", { type: "file", accept: ".zip,application/zip" });
  openForm({
    title: "Load a saved copy",
    save: "Load it",
    body: [h("p", {}, "Choose the file you saved in Plants. It replaces any rooms already here."),
      h("div", { class: "field" }, h("label", {}, "Saved copy", input))],
    async submit() {
      if (!input.files.length) throw new Error("Choose the file first.");
      await change("copy", input.files[0]);
      return () => { location.hash = ""; toast(`Loaded ${count(state.plants.length, "plant")}.`); };
    },
  });
}

// --- Forms ------------------------------------------------------------------

// Opens a form on top of the page. submit() saves and may return what to do after closing.
function openForm({ title, body, save, submit, extra, onclosed }) {
  const error = h("p", { class: "error", role: "alert", hidden: true });
  const saveButton = h("button", { class: "btn primary", type: "submit" }, save);
  const form = h("form", { novalidate: true },
    h("h2", {}, title), ...body, error,
    h("div", { class: "actions" }, extra,
      h("button", { class: "btn", type: "button", onclick: () => dialog.close() }, "Cancel"), saveButton));
  const dialog = h("dialog", { "aria-label": title }, form);
  let busy = false;
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (busy) return;
    busy = true;
    error.hidden = true;
    saveButton.disabled = true;
    const label = saveButton.textContent;
    saveButton.textContent = "Saving…";
    try {
      const after = await submit();
      dialog.close();
      render();
      after?.();
    } catch (e) {
      error.textContent = e.message;
      error.hidden = false;
      error.scrollIntoView({ block: "nearest" });
      saveButton.textContent = label;
    } finally {
      busy = false;
      saveButton.disabled = false;
    }
  });
  dialog.addEventListener("close", () => { dialog.remove(); onclosed?.(); });
  document.body.append(dialog);
  dialog.showModal();
  return { dialog, form };
}

let fieldId = 0;
function field(label, control, hint) {
  control.id = `f${++fieldId}`;
  return h("div", { class: "field" }, h("label", { for: control.id }, label), control,
    hint ? h("span", { class: "hint" }, hint) : null);
}

function radios(name, legend, options, value) {
  return h("fieldset", {}, h("legend", {}, legend),
    h("div", { class: "pick" }, options.map(([v, text]) =>
      h("label", {}, h("input", { type: "radio", name, value: v, checked: String(v) === String(value) }), text))));
}

const NEW_PLACE = "+new";
function placeSelect(selected) {
  const select = h("select", { name: "place_id" });
  let last = selected || "";
  const fill = (value) => {
    select.replaceChildren(
      h("option", { value: "" }, "Choose a room or bed"),
      ...groups(state.places).map(([name, places]) =>
        h("optgroup", { label: name }, places.map((p) => h("option", { value: p.id }, p.name)))),
      h("option", { value: NEW_PLACE }, "+ Add a new room or bed…"));
    select.value = value;
    last = value;
  };
  fill(last);
  select.addEventListener("change", (event) => {
    if (select.value !== NEW_PLACE) { last = select.value; return; }
    event.stopPropagation();
    select.value = last;
    placeForm(null, (id) => { fill(id); select.dispatchEvent(new Event("change", { bubbles: true })); });
  });
  return select;
}

const RISK = [["none", "Safe"], ["mild", "Mild risk"], ["serious", "High risk"], ["unknown", "Not known yet"]];

function readPlant(form) {
  const data = Object.fromEntries(new FormData(form));
  delete data.photo;
  if ("species" in data) data.species_sure = !form.elements.guess.checked;
  delete data.guess;
  return data;
}

// Shows the pet-safety answer for what's in the form, before it is saved.
function liveCheck(form, box, base) {
  let turn = 0;
  const run = async () => {
    const data = { ...base, ...readPlant(form) };
    const mine = ++turn;
    if (!data.place_id) return box.replaceChildren();
    try {
      const safety = await api("check", { place_id: data.place_id, risk_cats: data.risk_cats, risk_dogs: data.risk_dogs });
      if (mine !== turn) return;
      box.replaceChildren(petLine(safety));
    } catch { /* saving shows the problem */ }
  };
  form.addEventListener("change", run);
  run();
}

function plantDetails(plant) {
  const species = h("input", { type: "text", name: "species", maxlength: 120, value: plant?.species, autocomplete: "off" });
  const changed = h("p", { class: "hint", hidden: true }, "You changed the plant type, so check that the two pet answers below still fit.");
  if (plant?.species) {
    species.addEventListener("input", () => { changed.hidden = species.value.trim() === plant.species; });
  }
  return {
    name: field("Name", h("input", { type: "text", name: "name", maxlength: 80, value: plant?.name, autocomplete: "off" }), "What you call it, such as Big ficus."),
    species: h("div", {}, field("Plant type", species, "Leave it empty if you don't know."),
      h("label", { class: "tick" }, h("input", { type: "checkbox", name: "guess", checked: plant ? !plant.species_sure : false }), "This is a guess, still to check"),
      changed),
    cats: radios("risk_cats", "Risk for cats", RISK, plant?.risk_cats || "unknown"),
    dogs: radios("risk_dogs", "Risk for dogs", RISK, plant?.risk_dogs || "unknown"),
    notes: field("Notes", h("textarea", { name: "notes", maxlength: 1000 }, plant?.notes || "")),
  };
}

const spotField = (value) =>
  field("Spot", h("input", { type: "text", name: "spot", maxlength: 120, value, autocomplete: "off" }), "Such as window sill, or shelf by the door.");

function addPlant() {
  const f = plantDetails();
  const photo = h("input", { type: "file", name: "photo", accept: "image/*" });
  const box = h("div", { "aria-live": "polite" });
  const { form } = openForm({
    title: "Add a plant",
    save: "Add plant",
    body: [f.name, field("Photo", photo), field("Room or bed", placeSelect()), f.species, f.cats, f.dogs, box, f.notes],
    async submit() {
      const data = readPlant(form);
      if (!data.place_id) throw new Error("Choose the room or bed it's in.");
      const { id } = await change("plants", data);
      let message = `${data.name.trim()} added.`;
      if (photo.files.length) {
        // The plant is saved by now, so a photo problem mustn't lead to adding it twice.
        try { await change(`plants/${id}/photo`, photo.files[0]); } catch (e) { message += ` The photo wasn't saved: ${e.message}`; }
      }
      return () => { location.hash = `#plant/${id}`; toast(message); };
    },
  });
  liveCheck(form, box, {});
}

function editPlant(plant) {
  const f = plantDetails(plant);
  const box = h("div", { "aria-live": "polite" });
  const { form, dialog } = openForm({
    title: `Edit ${plant.name}`,
    save: "Save",
    body: [f.name, f.species, f.cats, f.dogs, box, f.notes],
    extra: h("button", { class: "btn danger", type: "button", onclick: () => { dialog.close(); removePlant(plant); } }, "Remove plant"),
    async submit() {
      await change(`plants/${plant.id}`, readPlant(form));
      return () => toast("Saved.");
    },
  });
  liveCheck(form, box, { place_id: plant.place_id });
}

async function removePlant(plant) {
  try {
    await change(`plants/${plant.id}/remove`);
    location.hash = "";
    render();
    toast(`${plant.name} removed.`, "Undo", async () => {
      try {
        await change(`plants/${plant.id}/restore`);
        location.hash = `#plant/${plant.id}`;
        render();
      } catch (e) { toast(e.message); }
    });
  } catch (e) {
    toast(e.message);
  }
}

function movePlant(plant) {
  const box = h("div", { "aria-live": "polite" });
  const { form } = openForm({
    title: `Move ${plant.name}`,
    save: "Move it",
    body: [field("Room or bed", placeSelect(plant.place_id)), spotField(plant.spot), box],
    async submit() {
      const data = readPlant(form);
      if (!data.place_id) throw new Error("Choose the room or bed it's going to.");
      await change(`plants/${plant.id}`, data);
      return () => toast(`${plant.name} moved.`);
    },
  });
  liveCheck(form, box, plant);
}

function placeForm(place, onadded) {
  const windows = h("select", { name: "window" },
    h("option", { value: "" }, "Not known yet"),
    Object.entries(WINDOWS).map(([k, v]) => h("option", { value: k }, v[0].toUpperCase() + v.slice(1))),
    h("option", { value: "none" }, "No window"));
  windows.value = place?.window || "";
  const roomOnly = h("div", { class: "field", style: "gap:18px" },
    radios("floor", "Which floor?", FLOORS.map((f, i) => [i, f]), place?.floor ?? ""),
    field("Window faces", windows));
  const used = place && state.plants.some((p) => p.place_id === place.id);
  const { form, dialog } = openForm({
    title: place ? `Edit ${place.name}` : "Add a room or bed",
    save: place ? "Save" : "Add",
    body: [
      radios("kind", "What is it?", [["room", "Room"], ["bed", "Garden bed"]], place?.kind || "room"),
      field("Name", h("input", { type: "text", name: "name", maxlength: 60, value: place?.name, autocomplete: "off" })),
      roomOnly,
    ],
    extra: place && !used ? h("button", {
      class: "btn danger", type: "button",
      onclick: async () => {
        dialog.close();
        try { await change(`places/${place.id}/remove`); render(); toast(`${place.name} removed.`); } catch (e) { toast(e.message); }
      },
    }, "Remove") : null,
    async submit() {
      const raw = Object.fromEntries(new FormData(form));
      if (raw.kind === "room" && raw.floor === undefined) throw new Error("Choose the floor.");
      const data = { kind: raw.kind, name: raw.name, floor: raw.kind === "room" ? Number(raw.floor) : null, window: raw.window };
      const { id } = await change(place ? `places/${place.id}` : "places", data);
      return () => {
        if (onadded) return onadded(id);
        toast("Saved.");
      };
    },
  });
  const sync = () => { roomOnly.hidden = form.elements.kind.value === "bed"; };
  form.addEventListener("change", sync);
  sync();
}

// --- Moving around the page -------------------------------------------------

function render() {
  const [page, id] = location.hash.slice(1).split("/");
  if (page === "plant") showPlant(decodeURIComponent(id || ""));
  else if (page === "rooms") showRooms();
  else showList();
}

let lastPage = location.hash;
let scrollBefore = 0;
window.addEventListener("hashchange", () => {
  document.querySelectorAll("dialog").forEach((d) => d.close());
  if (!lastPage.slice(1)) listScroll = scrollBefore;
  lastPage = location.hash;
  render();
  view.focus({ preventScroll: true });
  window.scrollTo(0, location.hash.slice(1) ? 0 : listScroll);
});
// The browser may already have moved the page when "hashchange" arrives, so remember it while scrolling.
window.addEventListener("scroll", () => { if (!location.hash.slice(1)) scrollBefore = window.scrollY; }, { passive: true });

document.getElementById("add").addEventListener("click", addPlant);

async function refresh() {
  try {
    state = await api("register");
    render();
  } catch (e) {
    view.replaceChildren(h("div", { class: "empty" }, h("h1", {}, "Can't show your plants"), h("p", {}, e.message),
      h("button", { class: "btn primary", type: "button", onclick: refresh }, "Try again")));
  }
}
refresh();
// The list is shared, so pick up the other person's changes on coming back to the page.
document.addEventListener("visibilitychange", async () => {
  if (document.visibilityState !== "visible" || document.querySelector("dialog")) return;
  try {
    const fresh = await api("register");
    if (document.querySelector("dialog") || JSON.stringify(fresh) === JSON.stringify(state)) return;
    state = fresh;
    render();
  } catch { /* keep showing what's there */ }
});
