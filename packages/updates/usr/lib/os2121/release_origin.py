"""Resolve the live GitHub release independently of branch-based APT caches."""
import concurrent.futures
from email.utils import parsedate_to_datetime
import hashlib
import json
import re
import secrets
import time
from urllib.request import Request, urlopen

REPO = "dhavalbhatti/os2121"
CDN = f"https://cdn.jsdelivr.net/gh/{REPO}@"
RAW = f"https://raw.githubusercontent.com/{REPO}/"
SHA = re.compile(r"[0-9a-f]{40}")


def fresh_get(url, maximum):
    # Each request uses a new cache key. Refuse redirects, old HTTP responses,
    # unbounded bodies, and any data received after the discovery deadline.
    request = Request(url, headers={"Cache-Control": "no-cache, max-age=0",
                                    "Pragma": "no-cache", "User-Agent": "OS2121-Updater"})
    with urlopen(request, timeout=10) as reply:
        if reply.geturl() != url or reply.status != 200:
            raise ValueError("Unexpected release origin")
        if abs(time.time() - parsedate_to_datetime(reply.headers["Date"]).timestamp()) > 300:
            raise ValueError("Release origin response has an old timestamp")
        if not 0 <= int(reply.headers.get("Age", 0)) <= 60:
            raise ValueError("Release origin response was cached")
        data = reply.read(maximum + 1)
        if not data or len(data) > maximum:
            raise ValueError("Invalid release metadata length")
        return data


def rest_head(nonce):
    data = fresh_get(f"https://api.github.com/repos/{REPO}/git/ref/heads/main?check={nonce}", 32768)
    ref = json.loads(data)
    obj = ref["object"]
    if ref["ref"] != "refs/heads/main" or obj["type"] != "commit" or not SHA.fullmatch(obj["sha"]):
        raise ValueError("Invalid release commit")
    return obj["sha"]


def git_head(nonce):
    data = fresh_get(f"https://github.com/{REPO}.git/info/refs?service=git-upload-pack&check={nonce}", 262144)
    offset = 0
    while offset + 4 <= len(data):
        size = int(data[offset:offset + 4], 16)
        offset += 4
        if size == 0:
            continue
        if size < 4 or offset + size - 4 > len(data):
            raise ValueError("Invalid Git reference advertisement")
        line = data[offset:offset + size - 4].split(b"\0", 1)[0].rstrip(b"\n")
        offset += size - 4
        match = re.fullmatch(rb"([a-f0-9]{40}) refs/heads/main", line)
        if match:
            return match[1].decode("ascii")
    raise ValueError("Missing Git main ref")


def raw_release(nonce):
    # APT subsequently authenticates these exact bytes. A reachable or signed
    # copy from a mutable CDN alone does not attest freshness.
    return hashlib.sha256(fresh_get(RAW + f"main/apt/dists/stable/InRelease?check={nonce}", 65536)).hexdigest()


def resolve():
    nonce = secrets.token_hex(16)
    values = {}
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=3)
    futures = {pool.submit(fn, nonce): name for name, fn in (
        ("rest", rest_head), ("git", git_head), ("raw", raw_release))}
    try:
        done, _ = concurrent.futures.wait(futures, timeout=11)
        for future in done:
            try:
                values[futures[future]] = future.result()
            except (OSError, ValueError, TypeError, AttributeError, KeyError):
                pass
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    if values.get("rest") and values.get("git") and values["rest"] != values["git"]:
        raise RuntimeError("A new Magnesium release is being published. Check again.")
    commit = values.get("rest") or values.get("git") or ""
    if not commit and not values.get("raw"):
        raise RuntimeError("The live Magnesium release could not be verified. Check your connection and try again.")
    return commit, values.get("raw", "")
