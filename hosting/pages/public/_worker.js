// Public read-only APT endpoint. No arbitrary bucket paths or upstream requests.
// All three repositories switch together when the publisher replaces live.json.
const fixed = /^(agents|apps|apt)\/dists\/stable\/(InRelease|Release(?:\.gpg)?|main\/binary-(?:arm64|amd64)\/Packages(?:\.gz)?)$/;
const hashed = /^(?:agents|apps|apt)\/dists\/stable\/main\/binary-(?:arm64|amd64)\/by-hash\/SHA256\/([a-f0-9]{64})$/;
const archive = /^(?:agents|apps|apt)\/(pool\/main\/os2121-[a-z0-9-]+_[A-Za-z0-9.+~%-]+_(?:all|arm64|amd64)\.deb)$/;

function response(code, text, extra = {}) {
  return new Response(text, {status: code, headers: {
    "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", ...extra
  }});
}

async function serve(request, store) {
  const head = request.method === "HEAD";
  if (!head && request.method !== "GET") return response(405, null, {Allow: "GET, HEAD"});
  const path = new URL(request.url).pathname.slice(1);
  if (!path) return response(200, head ? null : "OS2121 signed update service\n");
  let key = archive.exec(path)?.[1];
  const digest = hashed.exec(path)?.[1];
  if (digest) key = "indexes/" + digest;
  const stable = fixed.test(path);
  if (stable || path === "releases/current.json") {
    const live = await store.get("live.json");
    if (!live) return response(503, null);
    const release = await live.json();
    if (!stable) return response(200, head ? null : JSON.stringify(release.info), {
      "Content-Type": "application/json"
    });
    const entry = release.files[path];
    if (!entry) return response(404, null);
    if (entry.data) {
      const bytes = Uint8Array.from(atob(entry.data), c => c.charCodeAt(0));
      return response(200, head ? null : bytes, {
        "Content-Type": "application/octet-stream", "Content-Length": String(bytes.length)
      });
    }
    if (!/^[a-f0-9]{64}$/.test(entry.index)) return response(503, null);
    key = "indexes/" + entry.index;
  }
  if (!key) return response(404, null);
  const range = request.headers.get("Range");
  const partial = !head && !stable && range && /^bytes=\d+-\d*$/.test(range);
  const obj = head ? await store.head(key)
    : await store.get(key, partial ? {range: request.headers} : undefined);
  if (!obj) return response(404, null);
  const headers = {
    "Content-Type": "application/octet-stream", "ETag": obj.httpEtag,
    "Content-Length": String(obj.size), "Accept-Ranges": "bytes",
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": stable ? "no-store" : "public, max-age=31536000, immutable, no-transform"
  };
  if (partial && obj.range && obj.range.length > 0) {
    const {offset, length} = obj.range;
    headers["Content-Length"] = String(length);
    headers["Content-Range"] = "bytes " + offset + "-" + (offset + length - 1) + "/" + obj.size;
    return new Response(obj.body, {status: 206, headers});
  }
  return new Response(head ? null : obj.body, {headers});
}

export default {
  async fetch(request, env) {
    try {
      return await serve(request, env.ARCHIVE);
    } catch {
      return response(503, null, {"Retry-After": "30"});
    }
  }
};
