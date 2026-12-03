/** Server-only helper imported by a Node.js Route Handler, never browser code or middleware. */
type Environment = Record<string, string | undefined>;
const MAX_BODY_BYTES = 4 * 1024 * 1024;
const REQUEST_HEADERS = ["authorization", "x-organization-id", "content-type", "accept", "accept-language", "cookie", "x-request-id", "x-razorpay-signature"];
const RESPONSE_HEADERS = ["content-type", "content-disposition", "retry-after", "x-request-id"];

function failure(message: string, status: number): Response {
  return Response.json({ detail: message }, { status, headers: { "Cache-Control": "private, no-store" } });
}

async function boundedBody(request: Request): Promise<Uint8Array | undefined> {
  if (!request.body || request.method === "GET" || request.method === "HEAD") return undefined;
  if (Number(request.headers.get("content-length")) > MAX_BODY_BYTES) throw new RangeError("Body too large");
  const reader = request.body.getReader();
  const chunks: Uint8Array[] = [];
  let size = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > MAX_BODY_BYTES) { await reader.cancel(); throw new RangeError("Body too large"); }
      chunks.push(value);
    }
  } finally { reader.releaseLock(); }
  const body = new Uint8Array(size);
  let offset = 0;
  for (const chunk of chunks) { body.set(chunk, offset); offset += chunk.byteLength; }
  return body;
}

export async function proxyBackend(
  request: Request,
  segments: string[],
  environment: Environment = process.env,
  fetcher: typeof fetch = fetch,
): Promise<Response> {
  if (!segments.length || segments.some(part => !part || part === "." || part === ".." || /[/\\?#]/.test(part))) {
    return failure("Invalid API path", 400);
  }
  // Vercel injects this only into the calling service's runtime functions.
  // The fallback variable is for standalone local development / Docker, never the Vercel binding.
  const base = environment.BACKEND_INTERNAL_URL || (!environment.VERCEL ? environment.CAREFLOW_BACKEND_URL : undefined);
  if (!base) return failure("Backend service binding is not configured", 503);
  let target: URL;
  try {
    target = new URL(base.endsWith("/") ? base : base + "/");
    if (!["http:", "https:"].includes(target.protocol) || target.username || target.password) throw new Error("Invalid base");
    target.pathname = target.pathname.replace(/\/$/, "") + "/api/v1/" + segments.map(encodeURIComponent).join("/");
    target.search = new URL(request.url).search;
    target.hash = "";
  } catch { return failure("Backend service URL is invalid", 503); }
  const headers = new Headers();
  for (const name of REQUEST_HEADERS) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  let body: Uint8Array | undefined;
  try { body = await boundedBody(request); }
  catch (error) { return failure(error instanceof RangeError ? "Request exceeds the 4 MiB proxy upload limit" : "Could not read request body", error instanceof RangeError ? 413 : 400); }
  try {
    const upstream = await fetcher(target, {
      method: request.method, headers, body: body as BodyInit | undefined,
      redirect: "manual", cache: "no-store",
      signal: AbortSignal.any([request.signal, AbortSignal.timeout(60_000)]),
    });
    const output = new Headers({ "Cache-Control": "private, no-store" });
    for (const name of RESPONSE_HEADERS) {
      const value = upstream.headers.get(name);
      if (value) output.set(name, value);
    }
    const location = upstream.headers.get("location");
    if (location) {
      const redirected = new URL(location, target);
      const prefix = target.pathname.slice(0, target.pathname.indexOf("/api/v1/"));
      if (redirected.origin !== target.origin || !redirected.pathname.startsWith(prefix + "/api/v1/")) return failure("Unexpected backend redirect", 502);
      output.set("Location", redirected.pathname.slice(prefix.length) + redirected.search);
    }
    return new Response(request.method === "HEAD" || [204, 304].includes(upstream.status) ? null : upstream.body,
      { status: upstream.status, headers: output });
  } catch { return failure("Backend service is temporarily unavailable", 502); }
}
