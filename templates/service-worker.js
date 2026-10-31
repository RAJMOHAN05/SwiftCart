{% load static %}
const CACHE_PREFIX = "swiftcart-";
const CACHE_NAME = "swiftcart-phase2-v25";
const OFFLINE_URL = "{% url 'offline' %}";
const APP_SHELL = [
    OFFLINE_URL,
    "{% static 'css/sticker.css' %}?v=20261031.10",
    "{% static 'js/app.js' %}?v=20261031.10",
    "{% static 'images/pwa-icon.svg' %}?v=20261031.10",
    "{% static 'manifest.webmanifest' %}?v=20261031.10"
];

self.addEventListener("install", (event) => {
    event.waitUntil(caches.open(CACHE_NAME).then((cache) => cache.addAll(APP_SHELL)));
    self.skipWaiting();
});

self.addEventListener("activate", (event) => {
    event.waitUntil(
        caches.keys().then((keys) =>
            Promise.all(
                keys
                    .filter((key) => key.startsWith(CACHE_PREFIX) && key !== CACHE_NAME)
                    .map((key) => caches.delete(key))
            )
        )
    );
    self.clients.claim();
});

async function networkFirst(request, fallback) {
    try {
        const response = await fetch(request);
        if (response.ok) {
            const cache = await caches.open(CACHE_NAME);
            cache.put(request, response.clone());
        }
        return response;
    } catch (error) {
        return (await caches.match(request)) || (fallback ? caches.match(fallback) : Response.error());
    }
}

async function cacheFirst(request) {
    const cached = await caches.match(request);
    if (cached) return cached;
    const response = await fetch(request);
    if (response.ok) {
        const cache = await caches.open(CACHE_NAME);
        cache.put(request, response.clone());
    }
    return response;
}

// Pages show the offline screen when the network is down, but are never stored:
// they can hold a signed-in shopper's orders, cart or account details.
async function pageOrOffline(request) {
    try {
        return await fetch(request);
    } catch (error) {
        return (await caches.match(OFFLINE_URL)) || Response.error();
    }
}

self.addEventListener("fetch", (event) => {
    if (event.request.method !== "GET") return;
    const url = new URL(event.request.url);
    if (url.origin !== self.location.origin) return;

    if (event.request.mode === "navigate") {
        event.respondWith(pageOrOffline(event.request));
        return;
    }

    // Only static files are cached. APIs, invoices and other dynamic responses
    // always go to the network so nobody sees stale or another user's data.
    if (!url.pathname.startsWith("/static/")) return;

    const freshAsset =
        event.request.destination === "style" ||
        event.request.destination === "script" ||
        url.pathname.endsWith("manifest.webmanifest");
    event.respondWith(freshAsset ? networkFirst(event.request) : cacheFirst(event.request));
});
