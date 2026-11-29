// The domain in front of the server. Cloudflare holds the domain, and this Worker passes each request on to ORIGIN,
// the server's own HTTPS name, which is a secret of the Worker so that the server's address stays out of the DNS.
// Nothing is cached: what /v1/state gives the phone app, which has the app key, holds more than a reader without it
// may see, so no copy of it may go to anyone else. Plain HTTP goes to HTTPS first, so the key never travels in the clear.

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.protocol === "http:") {
      url.protocol = "https:";
      return Response.redirect(url.toString(), 301);
    }
    if (!env.ORIGIN) return new Response("This Worker has no ORIGIN yet.\n", { status: 503 });
    const origin = new URL(env.ORIGIN).origin;
    const headers = new Headers(request.headers);
    headers.delete("host");
    const response = await fetch(origin + url.pathname + url.search, {
      method: request.method,
      headers,
      body: request.body,
      redirect: "manual",
      cache: "no-store",
    });
    const location = response.headers.get("location");
    if (!location || !location.startsWith(origin)) return response;
    const moved = new Response(response.body, response);
    moved.headers.set("location", url.origin + location.slice(origin.length));
    return moved;
  },
};
