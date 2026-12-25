// The Plants page. All URLs are relative on purpose: Home Assistant's Ingress serves the
// app under a path prefix. Care dates, light and pet safety are worked out by the app's server, never here.

const FLOORS = ["Ground floor", "First floor", "Second floor"];
const WINDOWS = {
  n: "north", ne: "north-east", e: "east", se: "south-east",
  s: "south", sw: "south-west", w: "west", nw: "north-west",
};
const NO_WINDOW = { none: "No window", open: "No window, but open to a room with one" };
const DISTANCES = { at: "Right at the window", near: "1 to 2 metres away", far: "Further into the room" };
const JOBS = { water: "Water", feed: "Feed", repot: "Repot", health: "Health check" };
const ADVICE = {
  light: "Light", water: "Water", humidity: "Humidity", temperature: "Temperature",
  soil: "Soil", feeding: "Feeding", repotting: "Repotting", pruning: "Pruning",
};
const URGENCY = { late: "Late", soon: "Due soon" };

const view = document.getElementById("view");
const toastBox = document.getElementById("toast");
let state = { places: [], plants: [], waiting: {} };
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
  if (place.window in NO_WINDOW) return NO_WINDOW[place.window];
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
  const check = job.job === "health";
  const path = check ? `plants/${plant.id}/health/${plant.health.id}` : `plants/${plant.id}/care/${job.job}`;
  button.disabled = true;
  try {
    await change(path, { done: true });
    render();
    toast(`${plant.name}: ${JOBS[job.job].toLowerCase()} done.`, "Undo", async () => {
      try { await change(path, check ? { done: false } : { last_done: job.last_done }); render(); } catch (e) { toast(e.message); }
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

// Skips this watering. Unless someone set the number of days, the app also waits longer from now on.
async function markDamp(plant, job, button) {
  button.disabled = true;
  try {
    await change(`plants/${plant.id}/damp`);
    render();
    const now = state.plants.find((p) => p.id === plant.id)?.care.jobs.find((j) => j.job === "water");
    const learned = now?.learned && !now.every_days ? ` From now on about every ${daysText(now.learned)}.` : "";
    toast(`${plant.name}: ${now?.text.toLowerCase() || "saved"}.${learned}`, "Undo", async () => {
      try { await change(`plants/${plant.id}/damp`, { undo: true }); render(); } catch (e) { toast(e.message); }
    });
  } catch (e) {
    button.disabled = false;
    toast(e.message);
  }
}

const dampButton = (plant, job) => (job.job === "water" && job.level in URGENCY ? h("button", {
  class: "btn done", type: "button", "aria-label": `The soil of ${plant.name} is still damp`,
  onclick: (event) => markDamp(plant, job, event.currentTarget),
}, "Still damp") : null);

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
          ? h("span", { class: "small" }, speciesText(plant)) : null,
        plant.light.suggestion ? h("span", { class: "small tip" }, "Light tip") : null)),
    due ? h("div", { class: "acts" }, dampButton(plant, next), doneButton(plant, next)) : null);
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
      h("div", { class: "photo" }, picture(plant, "photos"), timeline(plant), photoButton(plant)),
      h("div", { class: "info" },
        h("div", {}, h("h1", {}, plant.name),
          h("p", { class: "mute" }, speciesText(plant))),
        plant.species && !plant.species_sure ? h("div", { class: "ask" },
          h("p", {}, `“${plant.species}” is a guess. Is it right?`),
          h("div", { class: "row" },
            h("button", { class: "btn primary", type: "button", onclick: () => confirmSpecies(plant) }, "Yes, that's it"),
            h("button", { class: "btn", type: "button", onclick: () => editPlant(plant) }, "No, change it"))) : null,
        healthPanel(plant),
        carePanel(plant),
        lightPanel(plant),
        plant.notes ? h("p", { class: "notes" }, plant.notes) : null,
        petLine(plant.safety),
        h("div", { class: "row" },
          h("button", { class: `btn${plant.species ? "" : " primary"}`, type: "button", onclick: () => editPlant(plant, true) }, "Recognise from a photo"),
          h("button", { class: "btn", type: "button", onclick: () => movePlant(plant) }, "Move"),
          h("button", { class: "btn", type: "button", onclick: () => editPlant(plant) }, "Edit")),
        advicePanel(plant.profile))),
  );
}

function carePanel(plant) {
  return h("section", { class: "care" }, h("h2", {}, "Care"),
    h("ul", {}, plant.care.jobs.filter((job) => job.job !== "health").map((job) => {
      const off = job.level === "off";
      const often = job.every_days ? `Every ${daysText(job.every_days)}`
        : `About every ${daysText(job.every)} (${job.learned ? "learned from damp soil" : job.advised ? "care advice" : "estimate"})`;
      return h("li", {},
        h("div", {},
          h("span", { class: `next ${job.level}` }, off ? `${JOBS[job.job]}: not needed` : job.text),
          off ? null : h("span", { class: "small" }, `${often}. ${job.last_done ? `Last done ${dayText(job.last_done)}.` : "Last time not known."}`)),
        h("div", { class: "row" },
          h("button", { class: "btn quiet", type: "button", "aria-label": `Change ${JOBS[job.job].toLowerCase()}`, onclick: () => careForm(plant, job) }, "Change"),
          dampButton(plant, job),
          off ? null : doneButton(plant, job)));
    })),
    h("p", { class: "small" }, "Feel the soil before you water. If it's still damp, choose Still damp: the app skips this time and waits longer next time."));
}

// The light where it stands, and a better spot if there is one. Nothing here when the app can't tell.
function lightPanel(plant) {
  const { text, missing, distance, suggestion } = plant.light;
  if (!text && !missing && !suggestion) return null;
  const place = state.places.find((p) => p.id === plant.place_id);
  const send = async (body, message, action, undo) => {
    try {
      await change(`plants/${plant.id}/light`, body);
      render();
      toast(message, action, undo);
    } catch (e) { toast(e.message); }
  };
  const ask = () => h("div", { class: "ask" }, h("p", {}, "How close to the window does it stand?"),
    h("div", { class: "row" }, Object.entries(DISTANCES).map(([k, label]) =>
      h("button", { class: "btn", type: "button", onclick: () => send({ distance: k }, "Saved.") }, label))));
  const now = distance && place.window in WINDOWS ? h("div", { class: "spot" },
    h("p", { class: "small" }, suggestion ? `${DISTANCES[distance]}.` : `${DISTANCES[distance]}. ${text}`),
    h("button", { class: "btn quiet", type: "button", "aria-label": "Change how close to the window it stands", onclick: () => now.replaceWith(ask()) }, "Change"))
    : text && !suggestion ? h("p", { class: "small" }, text) : null;
  return h("section", { class: "light" }, h("h2", {}, "Light"), now,
    suggestion ? h("div", { class: "ask" },
      h("p", {}, h("b", {}, suggestion.title)), h("p", {}, suggestion.why),
      h("div", { class: "row" },
        h("button", { class: "btn", type: "button", onclick: () => movePlant(plant, suggestion) }, "Move it"),
        h("button", { class: "btn quiet", type: "button", onclick: () =>
          send({ dismiss: true }, "OK, it stays here.", "Undo", () => send({ dismiss: false }, "The suggestion is back.")) }, "No, leave it here")))
      : missing === "distance" ? ask()
      : missing === "window" ? h("div", { class: "ask" },
        h("p", {}, `Which way does the window in ${place.name} face? Then the app can tell if the light is right.`),
        h("div", {}, h("button", { class: "btn", type: "button", onclick: () => placeForm(place) }, "Fill it in"))) : null);
}

function advicePanel(profile) {
  if (!profile) return null;
  return h("section", { class: "advice" }, h("h2", {}, "What it likes"),
    h("dl", {}, Object.entries(ADVICE).filter(([k]) => profile[k])
      .map(([k, label]) => h("div", {}, h("dt", {}, label), h("dd", {}, profile[k])))));
}

const daysText = (n) => (n % 365 ? count(n, "day") : count(n / 365, "year"));
const dayText = (iso) => new Date(`${iso}T12:00`).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });

function careForm(plant, job) {
  const often = job.every_days || (job.level === "off" ? null : job.every);
  const usual = `Use the ${job.advised ? "care advice" : "estimate"} (${job.estimate ? daysText(job.estimate) : "not needed"})`;
  const mode = radios("mode", "How often?", [
    ...(job.learned ? [["learned", `What the app learned from damp soil (${daysText(job.learned)})`]] : []),
    ["estimate", usual], ["own", "My own number"], ["never", "Not needed"]],
    job.level === "off" && job.estimate ? "never" : job.every_days ? "own" : job.learned ? "learned" : "estimate");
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
        every_days: { learned: null, estimate: null, own: number, never: 0 }[choice], last_done: last.value || null,
        ...(choice === "estimate" ? { learned: false } : {}),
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
  const text = plant.photo ? "Add a new photo" : "Add a photo";
  const button = h("button", { class: "btn", type: "button", onclick: () => input.click() }, text);
  input.addEventListener("change", async () => {
    if (!input.files.length) return;
    button.disabled = true;
    button.textContent = "Saving the photo…";
    try {
      const data = await change(`plants/${plant.id}/photo`, input.files[0]);
      render();
      const now = data.plants.find((p) => p.id === plant.id);
      const added = now?.photos.find((p) => p.file === data.added);
      toast(!added || now.photo === added.file ? "Photo saved."
        : `Photo saved under ${dayText(added.taken_on)}, the day it was taken. The one on top is newer.`);
    } catch (e) {
      button.disabled = false;
      button.textContent = text;
      input.value = "";
      toast(e.message);
    }
  });
  return h("div", {}, input, button);
}

// --- Photos over time -------------------------------------------------------

function timeline(plant) {
  const top = plant.photos.find((p) => p.file === plant.photo);
  if (!top) return null;
  const caption = h("p", { class: "small" }, `Photo from ${dayText(top.taken_on)}`);
  if (plant.photos.length < 2) return caption;
  const strip = h("ul", { class: "strip", "aria-label": "Photos over time, the newest first" },
    [...plant.photos].reverse().map((p) => h("li", {},
      h("button", { type: "button", "aria-label": `Open the photo from ${dayText(p.taken_on)}`, onclick: () => openPhoto(plant.id, p.file) },
        h("img", { src: `thumbs/${p.file}`, alt: "", loading: "lazy" }), h("span", {}, shortDay(p.taken_on))))));
  return h("div", { class: "over-time" }, caption, h("h2", {}, "Photos over time"), strip);
}

const shortDay = (iso) => new Date(`${iso}T12:00`).toLocaleDateString("en-GB", {
  day: "numeric", month: "short", ...(iso.slice(0, 4) === String(new Date().getFullYear()) ? {} : { year: "2-digit" }),
});

// One photo large, with the ones before and after it. Oldest first, so "next" is later in time.
function openPhoto(plantId, file) {
  const dialog = h("dialog", { class: "viewer", "aria-label": "Photo" });
  const step = async (path, message) => {
    try {
      await change(`plants/${plantId}/photos/${file}/${path}`);
      dialog.close();
      render();
      toast(message);
    } catch (e) { dialog.close(); toast(e.message); }
  };
  const draw = (sure = false) => {
    const plant = state.plants.find((p) => p.id === plantId);
    const i = plant ? plant.photos.findIndex((p) => p.file === file) : -1;
    if (i < 0) return dialog.close();
    const photo = plant.photos[i];
    const go = (to, label) => h("button", {
      class: "btn", type: "button", disabled: !plant.photos[to], onclick: () => { file = plant.photos[to].file; draw(); },
    }, label);
    dialog.replaceChildren(
      h("img", { src: `photos/${file}`, alt: `${plant.name} on ${dayText(photo.taken_on)}` }),
      h("div", { class: "under" },
        h("p", { "aria-live": "polite" }, h("b", {}, dayText(photo.taken_on)), ` · ${i + 1} of ${plant.photos.length}`,
          photo.health_id ? " · from a health check" : null),
        h("div", { class: "row" }, go(i - 1, "‹ Earlier"), go(i + 1, "Later ›"),
          h("button", { class: "btn", type: "button", onclick: () => dialog.close() }, "Close")),
        sure
          ? h("div", { class: "ask" }, h("p", {}, "Remove this photo? You can't get it back."),
            h("div", { class: "row" },
              h("button", { class: "btn danger", type: "button", onclick: () => step("remove", "Photo removed.") }, "Yes, remove it"),
              h("button", { class: "btn", type: "button", onclick: () => draw() }, "Keep it")))
          : h("div", { class: "row" },
            plant.photo === file ? null : h("button", { class: "btn quiet", type: "button", onclick: () => step("top", "This photo is now on top.") }, "Put this one on top"),
            h("button", { class: "btn danger", type: "button", onclick: () => draw(true) }, "Remove"))));
  };
  dialog.addEventListener("close", () => dialog.remove());
  draw();
  document.body.append(dialog);
  dialog.showModal();
}

// --- Health checks ----------------------------------------------------------

const STATES = { healthy: "Looks healthy", watch: "Keep an eye on it", problem: "Needs help" };
const SIGNS = { leaf_colour: "Leaf colour", spots: "Spots", pests: "Pests", wilting: "Wilting", growth: "Growth" };
const HOW_SURE = { high: "Quite sure", medium: "Fairly sure", low: "Not sure" };

const badge = (r) => h("p", { class: "found" }, h("span", { class: `state ${r.state}` }, STATES[r.state]),
  h("span", { class: "small" }, HOW_SURE[r.confidence]));

function causeList(r) {
  if (!r.causes.length) return null;
  return h("div", {}, h("h3", {}, r.causes.length > 1 ? "Likely causes" : "Likely cause"),
    h("ul", { class: "plain" }, r.causes.map((c) => h("li", {}, h("b", {}, c.name), ` (${c.sure}). `, c.why))));
}

function stepList(r) {
  if (!r.steps.length) return null;
  return h("div", {}, h("h3", {}, "What to do"),
    h("ol", { class: "steps" }, r.steps.map((s) => h("li", {}, s.text,
      s.product ? h("span", { class: "small" }, `Follow the label of the product (${s.product}).`) : null,
      s.pets ? h("span", { class: "small" }, h("b", {}, "Pets: "), s.pets) : null))));
}

const lookFor = (r) => (r.look_for ? h("p", {}, h("b", {}, "At the next check: "), r.look_for) : null);

function signList(r) {
  const names = (look) => Object.keys(SIGNS).filter((k) => r.signs[k].look === look).map((k) => SIGNS[k].toLowerCase());
  const line = (label, list) => (list.length ? h("li", {}, h("b", {}, label), list.join(", "), ".") : null);
  return h("div", {}, h("h3", {}, "What the photos show"),
    h("ul", { class: "plain" },
      Object.keys(SIGNS).filter((k) => r.signs[k].look === "problem")
        .map((k) => h("li", {}, h("b", {}, `${SIGNS[k]}: `), r.signs[k].note || "something is off.")),
      line("Looks fine: ", names("fine")),
      line("Couldn't tell: ", names("cannot_tell"))));
}

const changes = (r) => (r.changes ? h("p", {}, h("b", {}, "Since the earlier photos: "), r.changes) : null);

// On the plant's page: the newest saved check, open while its follow-up is still to come.
function healthPanel(plant) {
  const r = plant.health;
  const waiting = state.waiting?.[plant.id];
  const start = (label, primary) => h("button", {
    class: `btn${primary ? " primary" : ""}`, type: "button", onclick: () => healthForm(plant),
  }, label);
  const job = plant.care.jobs.find((j) => j.job === "health");
  const pets = state.places.find((p) => p.id === plant.place_id)?.pets || [];
  const newPets = r ? pets.filter((p) => !r.pets.includes(p)) : [];
  return h("section", { class: "health" }, h("h2", {}, "Health"),
    waiting ? h("div", { class: "ask" }, h("p", {}, "A health check is ready. It isn't saved yet."),
      h("div", {}, h("button", { class: "btn primary", type: "button", onclick: () => healthForm(plant, waiting) }, "Look at it"))) : null,
    r ? [
      badge(r),
      h("p", {}, r.summary),
      h("p", { class: "small" }, `Checked on ${dayText(r.checked_on)}.${r.done_on && r.follow_up ? " Follow-up done." : ""}`),
      job ? h("div", { class: "follow" }, h("span", { class: `next ${job.level}` }, job.text),
        h("div", { class: "row" },
          h("button", { class: "btn quiet", type: "button", "aria-label": "Change the day of the next health check", onclick: () => followUpForm(plant) }, "Change"),
          doneButton(plant, job))) : null,
      newPets.length && r.steps.length ? h("p", { class: "small" }, h("b", {}, "Pets: "),
        `the ${newPets.join(" and ")} can reach this plant now, and this plan was made before that. Check again before you use any product.`) : null,
      r.steps.length ? h("details", { open: Boolean(job) }, h("summary", {}, "Treatment plan"), causeList(r), stepList(r), lookFor(r)) : null,
      h("details", {}, h("summary", {}, "What the photos showed"), changes(r), signList(r)),
      plant.health_count > 1 ? pastChecks(plant) : null,
    ] : h("p", { class: "mute" }, "Take a new photo and see how it's doing. If something is wrong, you get a plan."),
    h("div", {}, start(r ? "Check its health again" : "Check its health", !waiting && Boolean(plant.species) && (!job || job.level !== "later"))));
}

function pastChecks(plant) {
  const box = h("div", {}, h("p", { class: "mute" }, "Loading…"));
  const el = h("details", {}, h("summary", {}, `Earlier checks (${plant.health_count - 1})`), box);
  let loaded = false;
  el.addEventListener("toggle", async () => {
    if (!el.open || loaded) return;
    loaded = true;
    try {
      const { checks } = await api(`plants/${plant.id}/health`);
      box.replaceChildren(...checks.filter((c) => c.id !== plant.health.id).map((c) =>
        h("div", { class: "past" }, h("h3", {}, dayText(c.checked_on)), badge(c), h("p", {}, c.summary), causeList(c), stepList(c))));
    } catch (e) {
      loaded = false;
      box.replaceChildren(h("p", { class: "error" }, e.message));
    }
  });
  return el;
}

const isoDay = (ahead) => {
  const d = new Date();
  d.setDate(d.getDate() + ahead);
  return [d.getFullYear(), d.getMonth() + 1, d.getDate()].map((n) => String(n).padStart(2, "0")).join("-");
};
const followUpInput = (value) => h("input", { type: "date", name: "follow_up", value, min: isoDay(0), max: isoDay(365) });

function followUpForm(plant) {
  const day = followUpInput(plant.health.follow_up);
  openForm({
    title: `Next health check: ${plant.name}`,
    save: "Save",
    body: [field("Check again on", day, "Leave it empty if you don't want to check again.")],
    async submit() {
      await change(`plants/${plant.id}/health/${plant.health.id}`, { follow_up: day.value || null });
      return () => toast("Saved.");
    },
  });
}

// waiting: the ID of a finished check to show straight away, without a new one.
function healthForm(plant, waiting) {
  const answer = h("div", { class: "answer", "aria-live": "polite", tabindex: -1 });
  const ask = h("button", { class: "btn primary", type: "button", onclick: () => run() }, "Check its health");
  let busy = false;
  let result = null;
  let saved = false;
  const sync = () => { ask.disabled = busy || !picker.files.length; };
  const picker = photoPicker(sync);
  const soil = radios("soil", "How does the soil feel, a finger deep?",
    [["wet", "Wet"], ["damp", "Damp"], ["dry", "Dry"], ["", "Didn't check"]], "");
  const note = h("input", { type: "text", maxlength: 300, autocomplete: "off" });
  const inputs = h("section", { class: "recognise" },
    h("p", { class: "hint" }, "Best: the whole plant, and one sharp close-up of what worries you, in daylight. For pests, the underside of a leaf."),
    picker.el, soil, field("Anything you noticed? (optional)", note, "Such as: leaves dropping since last week."),
    h("div", {}, ask),
    h("p", { class: "hint" }, `Each check costs a few cents.${plant.photos.length ? " Earlier photos are used to compare." : ""}`));
  const day = followUpInput();
  const dayField = field("Check again on", day, "This becomes the plant's next job. Leave it empty if you don't want one.");
  const { form, dialog } = openForm({
    title: `Health check: ${plant.name}`,
    save: "Save",
    body: [inputs, answer, dayField],
    extra: h("button", { class: "btn danger", type: "button", hidden: true, onclick: discard }, "Throw away"),
    async submit() {
      if (!result) throw new Error("Do the check first.");
      if (busy) throw new Error("Wait for the check to finish.");
      const planned = day.value;
      await change(`plants/${plant.id}/health`, { check: result.check, follow_up: planned || null });
      saved = true;
      return () => toast(planned ? `Saved. Next check: ${dayText(planned)}.` : "Saved.");
    },
    // An answer that was paid for isn't lost: it waits on the plant's page.
    onclosed: () => { if (!saved && result) reload(); },
  });
  const save = form.querySelector("button[type=submit]");
  const drop = form.querySelector(".actions .danger");
  show(null);

  async function reload() {
    try { state = await api("register"); render(); } catch { /* the page still works */ }
  }

  async function discard() {
    try {
      await change(`plants/${plant.id}/health/forget`);
      saved = true;
      dialog.close();
      render();
      toast("Thrown away. Nothing was changed.");
    } catch (e) { toast(e.message); }
  }

  function show(r) {
    result = r?.usable ? r : null;
    save.hidden = drop.hidden = !result;
    dayField.hidden = !result || result.state === "healthy";
    inputs.hidden = Boolean(result);
    if (!r) return;
    if (!result) {
      answer.replaceChildren(h("p", {}, h("b", {}, "I can't judge it from this. "), r.summary), h("p", {}, r.better_photo));
      return;
    }
    day.value = r.follow_up || "";
    answer.replaceChildren(...[
      badge(r), h("p", {}, r.summary), changes(r),
      r.better_photo ? h("p", {}, h("b", {}, "To be surer: "), r.better_photo) : null,
      r.better_photo ? h("div", {}, h("button", { class: "btn", type: "button", onclick: again }, "Add a photo and check again")) : null,
      r.question ? h("div", { class: "ask" }, h("p", {}, h("b", {}, r.question.text)),
        h("div", { class: "row" }, r.question.options.map((o) => h("button", { class: "btn", type: "button", onclick: () => reply(o) }, o))),
        h("p", { class: "hint" }, "Your answer makes the plan more exact. It looks again, for a few cents more. If you don't know, the plan below is safe either way.")) : null,
      causeList(r), stepList(r), lookFor(r), signList(r),
      h("p", { class: "small" }, "This can be wrong. Nothing changes until you save. Your watering, feeding and repotting stay as they are."),
    ].filter(Boolean));
  }

  // Back to the photos, with the ones already chosen still there.
  function again() {
    inputs.hidden = false;
    dialog.scrollTop = 0;
  }

  async function work(message, start) {
    if (busy) return;
    busy = true;
    sync();
    const before = result;
    save.disabled = true;
    answer.querySelectorAll("button").forEach((b) => { b.disabled = true; });
    const status = h("p", { class: "mute" }, message);
    before ? answer.prepend(status) : answer.replaceChildren(status);
    dialog.scrollTop = before ? 0 : dialog.scrollHeight;
    try {
      const r = await start();
      if (!dialog.isConnected) {
        await reload();
        toast(`The health check of ${plant.name} is ready.`, "Open", () => { location.hash = `#plant/${plant.id}`; });
        return;
      }
      // A second look that can't judge it doesn't take away the first answer.
      show(r.usable || !before ? r : before);
      dialog.scrollTop = 0;
      answer.focus({ preventScroll: true });
    } catch (e) {
      if (!dialog.isConnected) return toast(e.message);
      if (before) show(before);
      const problem = h("p", { class: "error", role: "alert" }, e.message);
      before ? answer.prepend(problem) : answer.replaceChildren(problem);
    } finally {
      busy = false;
      save.disabled = false;
      sync();
    }
  }

  const run = () => work("Looking at the photos… This can take a minute.", () =>
    checkPhotos(picker.files, { soil: form.elements.soil.value, note: note.value.trim() }, `plants/${plant.id}/health/start`));
  const reply = (text) => work("Looking again… This can take a minute.", async () =>
    checkAnswer((await api(`checks/${result.check}/reply`, { answer: text })).check));

  if (waiting) {
    inputs.hidden = true;
    work("Opening the check…", () => checkAnswer(waiting));
  }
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

// --- Reminders and holidays --------------------------------------------------

let reminders = null;
const longDay = (iso) => new Date(`${iso}T12:00`).toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" });

async function showReminders() {
  if (!reminders) view.replaceChildren(h("p", { class: "mute" }, "Loading…"));
  try {
    reminders = await api("reminders");
  } catch (e) {
    view.replaceChildren(h("h1", {}, "Reminders"), h("p", { class: "error" }, e.message));
    return;
  }
  if (location.hash === "#reminders") drawReminders();
}

// Sends a change of the reminders and draws the page again. Plants may have changed too.
async function changeReminders(path, body, message) {
  try {
    reminders = await api(path, body);
    state = await api("register");
    drawReminders();
    if (message) toast(message);
  } catch (e) {
    drawReminders();
    toast(e.message);
  }
}

function drawReminders() {
  const r = reminders;
  const today = isoDay(0);
  const away = r.holiday_from && r.holiday_from <= today && today <= r.holiday_until;
  view.replaceChildren(h("h1", {}, "Reminders"),
    h("div", { class: "stack" },
      h("p", { class: "mute" }, "At 19:00 when a plant needs water or food. At 9:30 for jobs that need daylight: repotting, health checks and new photos. Nothing due means no reminder."),
      away ? h("p", { class: "ask" }, `Holiday until ${longDay(r.holiday_until)}: no reminders until then.`) : null,
      phonePanel(r), previewPanel(r), holidayPanel(r)));
}

function phonePanel(r) {
  if (!r.running_in_ha) {
    return h("section", {}, h("h2", {}, "Phones"),
      h("p", { class: "mute" }, "You choose the phones in Home Assistant. This copy of Plants can't send anything to a phone."));
  }
  if (r.problem) return h("section", {}, h("h2", {}, "Phones"), h("p", { class: "error" }, r.problem));
  // A phone that Home Assistant doesn't list right now stays chosen.
  const pick = (name, list, none) => {
    const all = r[name] && !list.some((o) => o.id === r[name]) ? [...list, { id: r[name], name: r[name] }] : list;
    const el = h("select", { name }, h("option", { value: "" }, none), all.map((o) => h("option", { value: o.id }, o.name)));
    el.value = r[name];
    el.addEventListener("change", () => changeReminders("reminders", { [name]: el.value }, "Saved."));
    return el;
  };
  const nameOf = (list, id, other) => list.find((o) => o.id === id)?.name || other;
  const ready = r.other_phone && r.person;
  const tests = [["phone", false], ["other_phone", true]].filter(([k]) => r[k]);
  return h("section", {}, h("h2", {}, "Phones"),
    field("Send reminders to", pick("phone", r.phones, "Nobody (reminders are off)")),
    field("Second phone", pick("other_phone", r.phones, "None")),
    field("The second phone is for when this person isn't home", pick("person", r.people, "Nobody chosen")),
    h("label", { class: "tick" }, h("input", {
      type: "checkbox", checked: Boolean(r.other_on), disabled: !ready && !r.other_on,
      onchange: (event) => changeReminders("reminders", { other_on: event.target.checked }, "Saved."),
    }), ready ? `When ${nameOf(r.people, r.person, "this person")} isn't home, send reminders to ${nameOf(r.phones, r.other_phone, "the second phone")} instead`
      : "Use the second phone (choose the phone and the person first)"),
    h("div", { class: "row" }, tests.map(([k, other]) => h("button", {
      class: "btn", type: "button", onclick: () => testReminder(other),
    }, `Send a test to ${nameOf(r.phones, r[k], "this phone")}`))),
    h("p", { class: "small", id: "test", role: "status" }, r.listening ? "" : "The buttons on the reminders don't work at the moment. The app is connecting to Home Assistant."));
}

// The test's buttons change nothing. The page waits for a press, to show that it arrives.
async function testReminder(other) {
  await changeReminders("reminders/test", { other });
  const say = (text) => { const el = document.getElementById("test"); if (el) el.textContent = text; };
  if (reminders.test_pressed) return;
  say("Sent. Press one of its buttons on the phone.");
  for (let i = 0; i < 40; i++) {
    await wait(3000);
    if (location.hash !== "#reminders") return;
    const now = await api("reminders").catch(() => null);
    if (now?.test_pressed) return say("The button press arrived. Reminders work.");
  }
  say("No button press arrived. Is the phone online, with notifications allowed for Home Assistant?");
}

function previewPanel(r) {
  return h("section", {}, h("h2", {}, "Today's reminders"),
    r.preview.length ? null : h("p", { class: "mute" }, "Nothing is due today, so nothing is sent."),
    r.preview.length && !r.running_in_ha ? h("p", { class: "small" }, "This is how they look on the phone. The buttons work here too, so you can try them on this copy of the list.") : null,
    h("ul", { class: "notes-list" }, r.preview.map((n) => h("li", { class: "note" },
      h("span", { class: "small" }, `Plants · ${n.at}`), h("b", {}, n.title), h("p", {}, n.message),
      r.running_in_ha ? null : h("div", { class: "row" }, n.buttons.map((b) => h("button", {
        class: "btn quiet", type: "button", "aria-label": `${b.label}: ${n.title}`,
        onclick: () => changeReminders("reminders/try", { slot: n.slot, place: n.place, do: b.do },
          b.do === "later" ? "On the phone it goes away now and comes back tomorrow." : "Saved."),
      }, b.label)))))));
}

function holidayPanel(r) {
  const set = Boolean(r.holiday_from);
  const begun = set && r.holiday_from <= isoDay(0);
  const from = h("input", { type: "date", name: "from", value: r.holiday_from });
  const until = h("input", { type: "date", name: "until", value: r.holiday_until, min: isoDay(0) });
  const end = (watered, message) => changeReminders("holiday/finish", { watered }, message);
  return h("section", {}, h("h2", {}, "Holiday"),
    h("p", { class: "mute" }, "While you're away there are no reminders. Whoever looks after the plants gets a simple watering list."),
    h("div", { class: "days" }, field("First day away", from), field("Last day away", until)),
    h("div", { class: "row" },
      h("button", { class: `btn${set ? "" : " primary"}`, type: "button", onclick: () => changeReminders("holiday", { from: from.value, until: until.value }, "Saved.") }, set ? "Change the days" : "Make the list"),
      set && !begun ? h("button", { class: "btn quiet", type: "button", onclick: () => end(false, "Holiday removed.") }, "Remove") : null),
    begun ? h("div", { class: "ask" }, h("p", {}, h("b", {}, "Back home? "), "Were the plants watered as on the list?"),
      h("div", { class: "row" },
        h("button", { class: "btn", type: "button", onclick: () => end(true, "Welcome back. The watering dates are filled in.") }, "Yes, all done"),
        h("button", { class: "btn", type: "button", onclick: () => end(false, "Welcome back.") }, "No, or not sure"))) : null,
    set ? [
      h("h3", {}, r.visits.length ? `${count(r.visits.length, "day")} to water` : "Nothing needs water in these days"),
      r.visits.length ? h("div", { class: "row" },
        h("a", { class: "btn", href: "api/holiday", download: "plants-to-water.html" }, "Save the list with photos"),
        h("button", { class: "btn", type: "button", onclick: () => listText(r.list_text) }, "Copy as a message")) : null,
      h("ul", { class: "plain visits" }, r.visits.map((v) => h("li", {}, h("b", {}, longDay(v.day)),
        v.rooms.map((room) => h("div", {}, h("span", { class: "mute" }, `${room.name}: `), room.plants.map((p) => p.name).join(", ")))))),
    ] : null);
}

// Copying isn't allowed in every app, so the text is also there to select.
function listText(text) {
  const box = h("textarea", { readonly: true, rows: 12, "aria-label": "The watering list" }, text);
  const { form } = openForm({
    title: "The list as a message",
    save: "Copy",
    body: [h("p", {}, "Copy it and paste it into a message."), box],
    async submit() {
      box.focus();
      box.select();
      let copied = false;
      try { await navigator.clipboard.writeText(text); copied = true; } catch { copied = document.execCommand("copy"); }
      if (!copied) throw new Error("Copying didn't work here. Hold the text to select and copy it.");
      return () => toast("Copied.");
    },
  });
  form.querySelector("button[type=submit]").focus();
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
  const changed = h("p", { class: "hint", hidden: true }, "You changed the plant type, so check that the two pet answers below still fit.",
    plant?.profile ? " The saved care advice was for the old type and will be removed." : null);
  if (plant?.species) {
    species.addEventListener("input", () => { changed.hidden = species.value.trim() === plant.species; });
  }
  return {
    name: field("Name", h("input", { type: "text", name: "name", maxlength: 80, value: plant?.name, autocomplete: "off" }), "What you call it, such as Big ficus."),
    species: h("div", {}, field("Plant type", species, "Leave it empty if you don't know."),
      h("label", { class: "tick" }, h("input", { type: "checkbox", name: "guess", checked: plant ? !plant.species_sure : false }), "This is a guess, still to check"),
      changed),
    speciesInput: species,
    cats: radios("risk_cats", "Risk for cats", RISK, plant?.risk_cats || "unknown"),
    dogs: radios("risk_dogs", "Risk for dogs", RISK, plant?.risk_dogs || "unknown"),
    notes: field("Notes", h("textarea", { name: "notes", maxlength: 1000 }, plant?.notes || "")),
  };
}

// --- Recognising a plant from photos ----------------------------------------
// Fills in the form with what the AI suggests. Nothing is saved until the person saves the form.

const SURE = { high: "Quite sure", medium: "Fairly sure, but check it", low: "Not sure" };
const MAX_PHOTOS = 4;
const wait = (ms) => new Promise((done) => setTimeout(done, ms));

// A phone may drop a long request, so the check runs on the server and the page asks for the answer.
async function checkPhotos(files, query, path = "checks") {
  const params = new URLSearchParams({ ...query, sizes: files.map((f) => f.size).join(",") });
  const { check } = await api(`${path}?${params}`, new Blob(files));
  return checkAnswer(check);
}

async function checkAnswer(check) {
  for (let missed = 0; ;) {
    await wait(1500);
    let got;
    try {
      got = await api(`checks/${check}`);
      missed = 0;
    } catch (e) {
      if (++missed > 20) throw e;
      continue;
    }
    if (got.status === "failed") throw new Error(got.error);
    if (got.status === "done") return { ...got.suggestion, check };
  }
}

// Photos are added one by one or several at once, because not every phone lets you pick several.
function photoPicker(onchange) {
  const files = [];
  const list = h("ul", { class: "shots" });
  const input = h("input", { type: "file", accept: "image/*", multiple: true, hidden: true });
  const add = h("button", { class: "btn", type: "button", onclick: () => input.click() });
  const draw = () => {
    list.replaceChildren(...files.map((file, i) => {
      const url = URL.createObjectURL(file);
      return h("li", {},
        h("img", { src: url, alt: `Photo ${i + 1}`, onload: () => URL.revokeObjectURL(url) }),
        h("button", { class: "btn quiet", type: "button", "aria-label": `Remove photo ${i + 1}`, onclick: () => { files.splice(i, 1); draw(); onchange(); } }, "Remove"));
    }));
    add.textContent = files.length ? "Add another photo" : "Add a photo";
    add.hidden = files.length >= MAX_PHOTOS;
  };
  input.addEventListener("change", () => {
    files.push(...[...input.files].slice(0, MAX_PHOTOS - files.length));
    input.value = "";
    draw();
    onchange();
  });
  draw();
  return { el: h("div", { class: "field" }, list, h("div", {}, input, add)), files };
}

// The eight lines of care advice, open for corrections. They only count for the plant type they were made for.
function adviceFields(profile, species) {
  const inputs = Object.fromEntries(Object.entries(ADVICE).map(([k]) => [k, h("textarea", { maxlength: 400, rows: 2 })]));
  const days = h("p", { class: "hint" });
  const el = h("details", { class: "advice-edit" }, h("summary", {}, "Care advice"), days,
    Object.entries(ADVICE).map(([k, label]) => field(label, inputs[k])));
  let madeFor = null;
  let numbers = {};
  const set = (advice, name) => {
    madeFor = advice ? name.trim() : null;
    el.hidden = !advice;
    if (!advice) return;
    for (const k of Object.keys(ADVICE)) inputs[k].value = advice[k];
    numbers = { water_days: advice.water_days, feed_days: advice.feed_days, repot_days: advice.repot_days };
    const each = (label, n) => (n ? `${label} about every ${daysText(n)}` : `${label}: not needed`);
    days.textContent = `${each("Water", numbers.water_days)}. ${each("Feed", numbers.feed_days)}. ${each("Repot", numbers.repot_days)}. Anything you set yourself stays as it is.`;
  };
  set(profile, species || "");
  return {
    el, set,
    fits: (name) => madeFor !== null && name.trim().toLowerCase() === madeFor.toLowerCase(),
    get: () => ({ ...numbers, ...Object.fromEntries(Object.entries(inputs).map(([k, i]) => [k, i.value])) }),
  };
}

// The box at the top of the plant form. getForm() is the form it fills in.
function recogniser({ plant, details, advice, getForm, placeId }) {
  const answer = h("div", { class: "answer", "aria-live": "polite" });
  const lookup = h("div", { hidden: true });
  const useCurrent = plant?.photo ? h("input", { type: "checkbox", checked: true }) : null;
  const ask = h("button", { class: "btn primary", type: "button", onclick: () => run("") }, "Suggest what it is");
  const have = () => picker.files.length > 0 || Boolean(useCurrent?.checked);
  const sync = () => { ask.disabled = busy || !have(); };
  let busy = false;
  const picker = photoPicker(sync);
  useCurrent?.addEventListener("change", sync);
  sync();

  function fill(s, known) {
    const form = getForm();
    details.speciesInput.value = s.species;
    if (!known) form.elements.guess.checked = s.confidence !== "high";
    if (!form.elements.name.value.trim()) form.elements.name.value = s.name;
    for (const key of ["risk_cats", "risk_dogs"]) form.elements[key].value = s[key];
    advice.set(s.profile, s.species);
    form.dispatchEvent(new Event("change"));
  }

  function show(s, known) {
    if (!s.species) {
      answer.replaceChildren(h("p", {}, h("b", {}, "I can't tell what this is. "), s.reason), h("p", {}, s.better_photo));
      return;
    }
    answer.replaceChildren(...[
      h("p", { class: "found" }, h("b", {}, s.species), known ? null : h("span", { class: "small" }, SURE[s.confidence])),
      h("p", {}, s.reason),
      s.lookalike && !known ? h("p", {}, h("b", {}, `Looks a lot like ${s.lookalike.name}. `), s.lookalike.difference) : null,
      s.better_photo && !known ? h("p", {}, h("b", {}, "To be surer: "), s.better_photo) : null,
      h("p", { class: "small" }, "I filled in the plant type, the pet answers and the care advice below. Check them and change what's wrong. Nothing is saved until you save.")].filter(Boolean));
  }

  async function run(known) {
    if (busy) return;
    busy = true;
    sync();
    lookup.querySelectorAll("button").forEach((b) => { b.disabled = true; });
    answer.replaceChildren(h("p", { class: "mute" }, known ? "Looking up the care… This can take a minute." : "Looking at the photos… This can take a minute."));
    try {
      const query = { known, place: placeId() || "" };
      if (useCurrent?.checked) query.plant = plant.id;
      const s = await checkPhotos(picker.files, query);
      if (!answer.isConnected) return;
      if (s.species) fill(s, known);
      show(s, known);
    } catch (e) {
      answer.replaceChildren(h("p", { class: "error", role: "alert" }, e.message));
    } finally {
      busy = false;
      sync();
      typed();
    }
  }

  // Another plant type than the advice is for: offer to look up the care for that one.
  function typed() {
    const name = details.speciesInput.value.trim();
    const wanted = name && !advice.fits(name);
    advice.el.hidden = !advice.fits(name);
    lookup.hidden = !wanted;
    if (wanted) {
      lookup.replaceChildren(h("p", { class: "hint" }, "There's no care advice for this plant type yet. Looking it up costs a few cents."),
        h("button", { class: "btn", type: "button", onclick: () => run(name) }, "Look up its care"));
    }
  }
  details.speciesInput.addEventListener("input", typed);
  typed();

  const hint = plant
    ? (plant.photo ? "Photos you add here are only used for this check." : "The first photo is also saved as the plant's photo.")
    : "The first one becomes the plant's photo.";
  const el = h("section", { class: "recognise" },
    h("h3", {}, plant ? "Recognise it from photos" : "Photos"),
    h("p", { class: "hint" }, `Best: the whole plant, and one leaf close up, in daylight. ${hint}`),
    useCurrent ? h("label", { class: "tick" }, useCurrent, "Use the photo it has now") : null,
    picker.el, h("div", {}, ask), h("p", { class: "hint" }, "Each check costs a few cents."), answer);
  return { el, lookup, files: picker.files };
}

const spotField = (value) =>
  field("Spot", h("input", { type: "text", name: "spot", maxlength: 120, value, autocomplete: "off" }), "Such as window sill, or shelf by the door.");

// What to send for the plant, with the care advice only if it fits the plant type in the form.
function plantData(form, advice) {
  const data = readPlant(form);
  if (advice.fits(data.species)) data.profile = advice.get();
  return data;
}

// The plant is saved by now, so a photo problem mustn't look as if nothing was saved.
async function firstPhoto(id, files) {
  if (!files.length) return "";
  try { await change(`plants/${id}/photo`, files[0]); } catch (e) { return ` The photo wasn't saved: ${e.message}`; }
  return "";
}

function addPlant() {
  const f = plantDetails();
  const advice = adviceFields(null);
  const box = h("div", { "aria-live": "polite" });
  const photo = recogniser({ details: f, advice, getForm: () => form, placeId: () => form.elements.place_id.value });
  const { form } = openForm({
    title: "Add a plant",
    save: "Add plant",
    body: [photo.el, f.name, field("Room or bed", placeSelect()), f.species, photo.lookup, f.cats, f.dogs, box, advice.el, f.notes],
    async submit() {
      const data = plantData(form, advice);
      if (!data.place_id) throw new Error("Choose the room or bed it's in.");
      const { id } = await change("plants", data);
      const message = `${data.name.trim()} added.${await firstPhoto(id, photo.files)}`;
      return () => { location.hash = `#plant/${id}`; toast(message); };
    },
  });
  liveCheck(form, box, {});
}

// recognise: open the form with the photo check on top.
function editPlant(plant, recognise = false) {
  const f = plantDetails(plant);
  const advice = adviceFields(plant.profile, plant.species);
  const box = h("div", { "aria-live": "polite" });
  const photo = recogniser({ plant, details: f, advice, getForm: () => form, placeId: () => plant.place_id });
  const { form, dialog } = openForm({
    title: recognise ? plant.name : `Edit ${plant.name}`,
    save: "Save",
    body: [recognise ? photo.el : null, f.name, f.species, recognise ? photo.lookup : null, f.cats, f.dogs, box, advice.el, f.notes],
    extra: recognise ? null : h("button", { class: "btn danger", type: "button", onclick: () => { dialog.close(); removePlant(plant); } }, "Remove plant"),
    async submit() {
      await change(`plants/${plant.id}`, plantData(form, advice));
      const problem = plant.photo ? "" : await firstPhoto(plant.id, photo.files);
      return () => toast(`Saved.${problem}`);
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

// to: a suggested place and distance to fill in. The person still checks it and saves.
function movePlant(plant, to) {
  const box = h("div", { "aria-live": "polite" });
  const place = placeSelect(to?.place_id || plant.place_id);
  const distance = radios("distance", "How close to the window?", [...Object.entries(DISTANCES), ["", "Not sure"]],
    (to || plant.light).distance || "");
  const { form } = openForm({
    title: `Move ${plant.name}`,
    save: "Move it",
    body: [field("Room or bed", place), distance, spotField(to ? "" : plant.spot), box],
    async submit() {
      const data = readPlant(form);
      if (!data.place_id) throw new Error("Choose the room or bed it's going to.");
      await change(`plants/${plant.id}`, data);
      return () => toast(`${plant.name} moved.`);
    },
  });
  const sync = () => {
    const room = state.places.find((p) => p.id === place.value);
    distance.hidden = !room || room.kind === "bed" || room.window in NO_WINDOW;
  };
  // Another room: how close it stood in the old one says nothing.
  place.addEventListener("change", () => { distance.querySelector('[value=""]').checked = true; sync(); });
  sync();
  liveCheck(form, box, plant);
}

function placeForm(place, onadded) {
  const windows = h("select", { name: "window" },
    h("option", { value: "" }, "Not known yet"),
    Object.entries(WINDOWS).map(([k, v]) => h("option", { value: k }, v[0].toUpperCase() + v.slice(1))),
    Object.entries(NO_WINDOW).map(([k, v]) => h("option", { value: k }, v)));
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
  else if (page === "reminders") showReminders();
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
