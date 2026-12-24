// Shows that the page can reach the app's API through Home Assistant Ingress.
// The URL is relative on purpose: Ingress serves the app under a path prefix.
fetch("api/meta")
  .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
  .then((m) => {
    document.getElementById("status").textContent =
      `Version ${m.version} · ${m.running_in_ha ? "running in Home Assistant" : "running on this computer"}`;
  })
  .catch(() => {
    document.getElementById("status").textContent += " · can't reach the app right now";
  });
