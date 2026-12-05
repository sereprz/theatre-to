"""Download each show's image next to shows.json, so the website serves its own copies.

Files are named after a hash of the source URL, so an image is downloaded once and reused on later
runs. Images no current show uses are deleted.
"""

import hashlib
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from .http import USER_AGENT

MAX_BYTES = 15_000_000
EXTENSIONS = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/gif": ".gif", "image/avif": ".avif"}


def _stem(url: str) -> str:
    return hashlib.sha1(url.encode()).hexdigest()[:16]


def download(url: str) -> tuple[bytes, str]:
    """(bytes, extension). Raises ValueError for anything that isn't a reasonably sized image."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        ctype = resp.headers.get_content_type()
        if ctype not in EXTENSIONS:
            raise ValueError(f"not an image ({ctype})")
        data = resp.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError(f"larger than {MAX_BYTES // 1_000_000} MB")
    return data, EXTENSIONS[ctype]


def attach(rows: list[dict], folder: Path, delays: dict[str, float] | None = None,
           download=download, sleep=time.sleep) -> tuple[int, list[str]]:
    """Set each row's `image` to its local copy, as a path relative to folder's parent ('images/<hash>.jpg'),
    or None. delays maps a host to the seconds to wait between its requests (robots.txt crawl-delay).
    Returns (number downloaded this run, warnings)."""
    delays = delays or {}
    folder.mkdir(parents=True, exist_ok=True)
    existing = {p.stem: p for p in folder.iterdir() if p.is_file()}
    local: dict[str, Path] = {}
    hosts_hit: set[str] = set()
    downloaded, warnings = 0, []
    for url in dict.fromkeys(r["image_url"] for r in rows if r.get("image_url")):
        stem = _stem(url)
        if stem in existing:
            local[url] = existing[stem]
            continue
        host = urlsplit(url).netloc
        if host in hosts_hit and delays.get(host):
            sleep(delays[host])
        hosts_hit.add(host)
        try:
            data, ext = download(url)
        except Exception as e:
            warnings.append(f"image {url}: {type(e).__name__}: {e}")
            continue
        path = folder / f"{stem}{ext}"
        path.write_bytes(data)
        local[url] = path
        downloaded += 1
    for r in rows:
        path = local.get(r.get("image_url"))
        r["image"] = f"{folder.name}/{path.name}" if path else None
    for path in set(existing.values()) - set(local.values()):
        path.unlink()
    return downloaded, warnings
