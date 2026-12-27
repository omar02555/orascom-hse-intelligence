"""PWA manifest and service worker views (static shell caching only; no offline approval forgery)."""

from __future__ import annotations

import json

from django.http import HttpResponse
from django.views.decorators.http import require_GET


@require_GET
def web_manifest_view(request):
    manifest = {
        "name": "ORASCOM HSE Intelligence",
        "short_name": "ORASCOM HSE",
        "description": "Enterprise HSE Management Platform — Field Operations, SIMOPS, PTW, Environmental Audits & Chemical Safety.",
        "start_url": "/",
        "display": "standalone",
        "background_color": "#0b1f3a",
        "theme_color": "#013d7d",
        "orientation": "any",
        "icons": [
            {
                "src": "/static/img/pwa-192.png",
                "sizes": "192x192",
                "type": "image/png",
                "purpose": "any maskable",
            },
            {
                "src": "/static/img/pwa-512.png",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "any maskable",
            },
        ],
    }
    response = HttpResponse(
        json.dumps(manifest, indent=2),
        content_type="application/manifest+json",
    )
    response["Cache-Control"] = "public, max-age=3600"
    return response


@require_GET
def service_worker_view(request):
    """Serve conservative service worker: caches public static assets only.

    Authenticated HTML pages, private media, and POST/API mutations always hit
    the network so stale permissions or fake offline approvals can never occur.
    """
    sw_js = """
const STATIC_CACHE = 'orascom-hse-static-v1';
const STATIC_ASSETS = [
  '/static/css/orascom-hse.css',
  '/static/js/orascom-ui.js',
  '/static/img/pwa-192.png',
  '/static/img/pwa-512.png'
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(STATIC_CACHE).then((cache) => cache.addAll(STATIC_ASSETS)).catch(() => {})
  );
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== STATIC_CACHE).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  // Cache-first strictly for public /static/ assets
  if (url.pathname.startsWith('/static/')) {
    event.respondWith(
      caches.match(req).then((cached) => cached || fetch(req).then((res) => {
        if (res.ok) {
          const clone = res.clone();
          caches.open(STATIC_CACHE).then((cache) => cache.put(req, clone));
        }
        return res;
      }))
    );
    return;
  }

  // Network-only for authenticated pages & APIs with an honest offline notice
  event.respondWith(
    fetch(req).catch(() => new Response(
      '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Offline — ORASCOM HSE Intelligence</title></head><body style="font-family:Segoe UI,Arial,sans-serif;padding:32px;background:#f4f6fa;color:#0b1f3a;"><h1>You are currently offline</h1><p>ORASCOM HSE Intelligence requires a live network connection to submit observations, approve permits, or view confidential records. No offline approvals or queued changes are performed automatically.</p></body></html>',
      { status: 503, headers: { 'Content-Type': 'text/html; charset=utf-8' } }
    ))
  );
});
""".strip()
    response = HttpResponse(sw_js, content_type="application/javascript; charset=utf-8")
    response["Service-Worker-Allowed"] = "/"
    response["Cache-Control"] = "no-cache"
    return response
