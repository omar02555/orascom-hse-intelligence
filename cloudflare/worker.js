/**
 * Cloudflare Edge Gateway Worker for ORASCOM HSE Intelligence.
 * Proxies HTTPS requests on *.workers.dev to the deployed Vercel origin while preserving
 * Django CSRF/Origin/Session cookies and rewriting redirect Location headers back cleanly.
 */

export default {
  async fetch(request, env) {
    const upstreamOrigin = (env.UPSTREAM_ORIGIN || "https://orascom-hse-intelligence.vercel.app").replace(/\/+$/, "");
    const incomingUrl = new URL(request.url);
    const upstreamUrl = new URL(incomingUrl.pathname + incomingUrl.search, upstreamOrigin);

    const headers = new Headers(request.headers);
    const originalHost = incomingUrl.host;
    headers.set("Host", new URL(upstreamOrigin).host);
    headers.set("X-Forwarded-Host", originalHost);
    headers.set("X-Forwarded-Proto", "https");

    if (headers.has("Origin")) {
      headers.set("Origin", upstreamOrigin);
    }
    if (headers.has("Referer")) {
      try {
        const ref = new URL(headers.get("Referer"));
        headers.set("Referer", `${upstreamOrigin}${ref.pathname}${ref.search}`);
      } catch {
        // Ignore malformed referer
      }
    }

    const init = {
      method: request.method,
      headers,
      redirect: "manual",
    };
    if (request.method !== "GET" && request.method !== "HEAD") {
      init.body = request.body;
    }

    const response = await fetch(upstreamUrl.toString(), init);
    const respHeaders = new Headers(response.headers);

    const location = respHeaders.get("Location");
    if (location && location.startsWith(upstreamOrigin)) {
      respHeaders.set("Location", incomingUrl.origin + location.slice(upstreamOrigin.length));
    }
    respHeaders.set("X-Cloudflare-Gateway", "orascom-hse-intelligence");

    return new Response(response.body, {
      status: response.status,
      statusText: response.statusText,
      headers: respHeaders,
    });
  },
};
