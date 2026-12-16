/**
 * Cloudflare Edge Gateway Worker for ORASCOM HSE Intelligence.
 * Proxies HTTPS requests on *.workers.dev to the permanent production backend origin
 * while preserving HTTP methods, paths, query strings, bodies, Django CSRF/Session
 * cookies, and rewriting Location redirect headers cleanly.
 */

export default {
  async fetch(request, env) {
    const rawOrigin = (env.UPSTREAM_ORIGIN || "").trim().replace(/\/+$/, "");
    if (!rawOrigin || rawOrigin.includes("trycloudflare.com")) {
      console.error("Worker misconfigured: UPSTREAM_ORIGIN missing or temporary tunnel:", rawOrigin);
      return new Response(
        JSON.stringify({
          ok: false,
          error: "Production upstream backend origin is not configured.",
        }),
        {
          status: 503,
          headers: { "Content-Type": "application/json" },
        }
      );
    }

    const incomingUrl = new URL(request.url);

    // Lightweight gateway health check confirming Worker -> Backend reachability
    if (incomingUrl.pathname === "/_worker_health") {
      try {
        const probe = await fetch(`${rawOrigin}/health/`, {
          method: "GET",
          headers: { "X-Forwarded-Proto": "https", "X-Forwarded-Host": incomingUrl.host },
        });
        return new Response(
          JSON.stringify({
            ok: probe.ok,
            worker: "orascom-hse-intelligence",
            upstream_status: probe.status,
          }),
          {
            status: probe.ok ? 200 : 502,
            headers: {
              "Content-Type": "application/json",
              "X-Cloudflare-Gateway": "orascom-hse-intelligence",
            },
          }
        );
      } catch (err) {
        console.error("Worker health probe failed:", err);
        return new Response(
          JSON.stringify({
            ok: false,
            worker: "orascom-hse-intelligence",
            error: "Upstream health check unreachable",
          }),
          {
            status: 502,
            headers: { "Content-Type": "application/json" },
          }
        );
      }
    }

    const upstreamUrl = new URL(incomingUrl.pathname + incomingUrl.search, rawOrigin);
    const headers = new Headers(request.headers);
    const originalHost = incomingUrl.host;
    headers.set("Host", new URL(rawOrigin).host);
    headers.set("X-Forwarded-Host", originalHost);
    headers.set("X-Forwarded-Proto", "https");

    if (headers.has("Origin")) {
      headers.set("Origin", rawOrigin);
    }
    if (headers.has("Referer")) {
      try {
        const ref = new URL(headers.get("Referer"));
        headers.set("Referer", `${rawOrigin}${ref.pathname}${ref.search}`);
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

    try {
      const response = await fetch(upstreamUrl.toString(), init);
      const respHeaders = new Headers(response.headers);

      const location = respHeaders.get("Location");
      if (location && location.startsWith(rawOrigin)) {
        respHeaders.set("Location", incomingUrl.origin + location.slice(rawOrigin.length));
      }
      respHeaders.set("X-Cloudflare-Gateway", "orascom-hse-intelligence");

      return new Response(response.body, {
        status: response.status,
        statusText: response.statusText,
        headers: respHeaders,
      });
    } catch (err) {
      console.error("Worker upstream proxy error:", err);
      return new Response(
        JSON.stringify({
          ok: false,
          error: "ORASCOM HSE Intelligence backend is temporarily unreachable.",
        }),
        {
          status: 502,
          headers: {
            "Content-Type": "application/json",
            "X-Cloudflare-Gateway": "orascom-hse-intelligence",
          },
        }
      );
    }
  },
};
