"""Discover the current OS2121 release independently of mutable APT mirrors."""
import concurrent.futures
import hashlib
from http.client import HTTPException
import json
import re
import secrets
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from xml.etree import ElementTree

REPO = "dhavalbhatti/os2121"
CDN = f"https://cdn.jsdelivr.net/gh/{REPO}@"
RAW = f"https://raw.githubusercontent.com/{REPO}/"
GITHUB = f"https://github.com/{REPO}"
SHA = re.compile(r"[0-9a-f]{40}")
ATTEMPT_SECONDS = 16


def request(url, maximum, deadline, *, headers=None, data=None, witness=True):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("release lookup timed out")
    req = Request(url, data=data, headers={"Cache-Control": "no-cache, max-age=0",
                  "Pragma": "no-cache", "User-Agent": "OS2121-Updater", **(headers or {})})
    with urlopen(req, timeout=min(12, remaining)) as reply:
        if reply.geturl() != url or reply.status != 200:
            raise ValueError("unexpected release origin response")
        # New per-check URLs / a non-cacheable Git POST establish freshness.
        # Do not compare the guest's clock to the server's clock.
        if witness:
            cache = " ".join(reply.headers.get(name, "") for name in ("X-Cache", "CF-Cache-Status", "X-Cache-Status"))
            if int(reply.headers.get("Age", 0)) != 0 or re.search(
                    r"(?<![a-z0-9])(?:HIT|STALE|UPDATING)(?![a-z0-9])", cache, re.I):
                raise ValueError("cached release response")
        body = reply.read(maximum + 1)
        if not body or len(body) > maximum:
            raise ValueError("invalid release metadata length")
        if time.monotonic() > deadline:
            raise TimeoutError("release lookup timed out")
        return body


def rest_head(nonce, deadline):
    data = request(f"https://api.github.com/repos/{REPO}/git/ref/heads/main?check={nonce}", 32768, deadline)
    ref = json.loads(data)
    obj = ref["object"]
    if ref["ref"] != "refs/heads/main" or obj["type"] != "commit" or not SHA.fullmatch(obj["sha"]):
        raise ValueError("invalid release commit")
    return obj["sha"]


def atom_head(nonce, deadline):
    # GitHub's website also publishes branch commits when its REST API is rate-limited.
    body = request(GITHUB + f"/commits/main.atom?check={nonce}", 512 * 1024, deadline)
    feed = ElementTree.fromstring(body)
    ns = {"a": "http://www.w3.org/2005/Atom"}
    if feed.findtext("a:id", namespaces=ns) != f"tag:github.com,2008:/{REPO}/commits/main":
        raise ValueError("unexpected GitHub branch feed")
    entry = feed.find("a:entry", ns)
    if entry is not None:
        link = entry.find("a:link[@rel='alternate']", ns)
        match = re.fullmatch(r"tag:github.com,2008:Grit::Commit/([0-9a-f]{40})",
                             entry.findtext("a:id", default="", namespaces=ns))
        if match and link is not None and link.get("href") == GITHUB + "/commit/" + match[1]:
            return match[1]
    raise ValueError("invalid GitHub branch feed commit")


def packet_lines(data):
    offset = 0
    while offset < len(data):
        prefix = data[offset:offset + 4]
        if not re.fullmatch(rb"[0-9a-fA-F]{4}", prefix):
            raise ValueError("invalid Git packet length")
        size = int(prefix, 16)
        offset += 4
        if size in (0, 1, 2):
            continue
        if size < 4 or offset + size - 4 > len(data):
            raise ValueError("invalid Git packet")
        yield data[offset:offset + size - 4].rstrip(b"\n")
        offset += size - 4


def git_head(nonce, deadline):
    # Smart HTTP permits exactly the service parameter. The advertisement only
    # negotiates v2; the ref itself comes from a fresh read-only ls-refs POST.
    base = GITHUB + ".git"
    headers = {"Git-Protocol": "version=2", "Accept": "application/x-git-upload-pack-advertisement"}
    caps = set(packet_lines(request(base + "/info/refs?service=git-upload-pack", 262144, deadline,
                                    headers=headers, witness=False)))
    if b"version 2" not in caps or not any(cap.split(b"=", 1)[0] == b"ls-refs" for cap in caps):
        raise ValueError("Git server did not advertise ls-refs")

    def packet(line):
        return f"{len(line) + 4:04x}".encode("ascii") + line

    payload = packet(b"command=ls-refs\n")
    if any(cap.startswith(b"agent=") for cap in caps):
        payload += packet(f"agent=os2121/{nonce}\n".encode("ascii"))
    payload += b"0001" + packet(b"ref-prefix refs/heads/main\n") + b"0000"
    headers.update({"Accept": "application/x-git-upload-pack-result",
                    "Content-Type": "application/x-git-upload-pack-request"})
    result = request(base + "/git-upload-pack", 262144, deadline, headers=headers, data=payload)
    for line in packet_lines(result):
        match = re.fullmatch(rb"([a-f0-9]{40}) refs/heads/main", line)
        if match:
            return match[1].decode("ascii")
    raise ValueError("Git did not return the main branch")


def raw_release(nonce, deadline):
    body = request(RAW + f"main/apt/dists/stable/InRelease?check={nonce}", 65536, deadline)
    if not body.startswith(b"-----BEGIN PGP SIGNED MESSAGE-----") or b"-----BEGIN PGP SIGNATURE-----" not in body:
        raise ValueError("missing signed release metadata")
    # APT verifies these exact bytes against the OS2121 archive key before use.
    return hashlib.sha256(body).hexdigest()


def resolve():
    probes = {"GitHub API": rest_head, "Git": git_head, "GitHub feed": atom_head, "raw release": raw_release}
    reasons = set()
    conflict_seen = False
    for attempt in range(2):
        deadline = time.monotonic() + ATTEMPT_SECONDS
        nonce = secrets.token_hex(16)
        pool = concurrent.futures.ThreadPoolExecutor(max_workers=len(probes))
        futures = {pool.submit(fn, nonce, deadline): name for name, fn in probes.items()}
        values = {}
        try:
            done, pending = concurrent.futures.wait(futures, timeout=max(0, deadline - time.monotonic()))
            if pending:
                reasons.add("connection timed out")
            for future in done:
                try:
                    values[futures[future]] = future.result()
                except HTTPError as error:
                    reasons.add(f"HTTP {error.code}")
                except (OSError, HTTPException, ValueError, TypeError, AttributeError, KeyError, ElementTree.ParseError):
                    pass
        finally:
            pool.shutdown(wait=False, cancel_futures=True)
        digest = values.pop("raw release", "")
        heads = set(values.values())
        if len(heads) > 1:
            # A concurrent publisher can advance main between any two probes.
            conflict_seen = True
            if attempt == 0:
                continue
        if conflict_seen and (len(heads) != 1 or len(values) < 2):
            raise RuntimeError("The release sources disagree about the newest Magnesium version. Check again shortly.")
        if heads or digest:
            return next(iter(heads), ""), digest
    detail = f" ({', '.join(sorted(reasons))})" if reasons else ""
    raise RuntimeError(f"The live Magnesium release could not be verified{detail}. Check again when GitHub is reachable.")
