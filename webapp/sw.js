/* Shell-only cache. Never cache API responses, conversations or credentials. */
const SHELL = "hydra-shell-v4";
const ASSETS = [
  "/app/",
  "/app/index.html",
  "/app/styles.css",
  "/app/app.js",
  "/app/i18n.js",
  "/app/manifest.webmanifest",
  "/app/icons/icon.svg",
];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(SHELL).then((c) => c.addAll(ASSETS)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== SHELL).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (url.pathname.startsWith("/assistant/api/") || url.pathname.startsWith("/admin/api/") ||
      url.pathname.startsWith("/v1/")) {
    return; // never touch API traffic
  }
  if (event.request.mode === "navigate") {
    event.respondWith(
      fetch(event.request).catch(() => caches.match("/app/index.html"))
    );
    return;
  }
  event.respondWith(
    caches.match(event.request).then((hit) => hit || fetch(event.request).catch(() => hit))
  );
});
/* ---------- Web Push ---------- */
self.addEventListener("push", (event) => {
  let data = {};
  try { data = event.data ? event.data.json() : {}; } catch { data = { title: "HYDRA", body: "" }; }
  const title = data.title || "HYDRA";
  const body = data.body || "";
  event.waitUntil(self.registration.showNotification(title, {
    body,
    icon: "/app/icons/icon-192.png",
    badge: "/app/icons/icon-192.png",
    tag: data.id ? `hydra-${data.id}` : undefined,
    data: { url: data.url || "/app/", id: data.id || null },
    silent: false,
  }));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const url = (event.notification.data && event.notification.data.url) || "/app/";
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((list) => {
      for (const c of list) {
        if (c.url.includes("/app/")) { c.navigate(url); return c.focus(); }
      }
      return self.clients.openWindow(url);
    })
  );
});