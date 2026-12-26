"""Threads posts — exact media via SSR-JSON.

The linked post's media (image_versions2 / video_versions) is embedded in the
page's initial JSON, bound to the post's shortcode. We fetch with Chrome cookies,
parse that JSON, and download EXACTLY that post's media. This fixes the old
headless-DOM scrape that grabbed every large <img> on the rendered page —
including neighbouring feed/recommended posts (1 photo -> 5 files, wrong media).

Requirements: Chrome logged into Threads (cookies for .threads.com) and the
`Accept: text/html` header — without it Threads serves a lighter variant with no
SSR thread JSON.

If the deterministic path comes up empty, an optional `threads_fallback` module
(if present) gets a chance to fetch the media; absent that, we raise cleanly.
"""
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

import browser_cookie3
import requests

from .common import USER_AGENT, extract_audio, safe_name


def _author(url: str) -> str:
    m = re.search(r"@([A-Za-z0-9_.]+)", url)
    return m.group(1) if m else "threads"


def _shortcode(url: str) -> str | None:
    m = re.search(r"/post/([A-Za-z0-9_-]+)", url)
    return m.group(1) if m else None


def _session() -> requests.Session:
    s = requests.Session()
    # Only Threads cookies authenticate the page. Merging instagram/cdn cookies by
    # name would clobber the threads `sessionid` with the instagram one and we'd get
    # the truncated anonymous page (0 thread_items). threads.com wins (setdefault).
    jar = {}
    for dom in (".threads.com", ".threads.net"):
        try:
            for c in browser_cookie3.chrome(domain_name=dom):
                jar.setdefault(c.name, c.value)
        except Exception:
            pass
    s.cookies.update(jar)  # host-agnostic: same trick lets the signed CDN fetch succeed
    s.headers.update({
        "User-Agent": USER_AGENT,
        # Accept: text/html is REQUIRED — with the default */* Threads serves a
        # lighter variant without the SSR thread JSON (0 thread_items).
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en,ru;q=0.9",
        "Sec-Fetch-Site": "same-origin",
    })
    return s


# ── SSR-JSON parsing (media bound to the post, not the DOM) ───────────────────

class _JSONScripts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.scripts = []
        self._attrs = None
        self._buf = None

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            self._attrs = dict(attrs)
            self._buf = []

    def handle_data(self, data):
        if self._buf is not None:
            self._buf.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self._buf is not None:
            self.scripts.append((self._attrs or {}, "".join(self._buf)))
            self._attrs = None
            self._buf = None


def _json_blobs(page: str):
    parser = _JSONScripts()
    parser.feed(page)
    for attrs, body in parser.scripts:
        if attrs.get("type") == "application/json" and body.lstrip().startswith("{"):
            try:
                yield json.loads(body)
            except Exception:
                continue


def _walk(obj):
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from _walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk(v)


def _find_post(page: str, shortcode: str | None) -> dict | None:
    """The exact post node: matched by shortcode, else the first thread post.

    Older markup nests posts under thread_items[].post; newer markup (seen
    10.2026) drops thread_items and keeps the post as a bare node with its code.
    Accept either — any node whose code matches and that carries media fields.
    """
    first = None
    for blob in _json_blobs(page):
        for node in _walk(blob):
            for item in node.get("thread_items") or []:
                post = item.get("post") or {}
                if not post:
                    continue
                if first is None:
                    first = post
                if shortcode and post.get("code") == shortcode:
                    return post
            if (shortcode and node.get("code") == shortcode
                    and ("image_versions2" in node or "carousel_media" in node
                         or "text_post_app_info" in node)):
                return node
    # A known shortcode that isn't on the page means Threads served something
    # else (deleted post -> redirect to the profile / ?error=invalid_post).
    # Never hand back a neighbouring post's media in that case.
    return None if shortcode else first


def _pick_image(node: dict) -> str | None:
    cands = [c for c in ((node.get("image_versions2") or {}).get("candidates") or []) if c.get("url")]
    if not cands:
        return None
    return max(cands, key=lambda c: (c.get("width") or 0) * (c.get("height") or 0))["url"]


def _pick_video(node: dict) -> str | None:
    vers = [v for v in (node.get("video_versions") or []) if v.get("url")]
    if not vers:
        return None
    return max(vers, key=lambda v: (v.get("width") or 0) * (v.get("height") or 0))["url"]


def _ext_from_url(url: str, default: str) -> str:
    m = re.search(r"\.(jpg|jpeg|png|webp|mp4|mov|webm)(?:\?|$)", url, re.I)
    return m.group(1).lower() if m else default


def _media_source(post: dict) -> dict:
    """The node that actually carries the media.

    A text post with an attached photo/video/carousel keeps it under
    text_post_app_info.linked_inline_media — a nested post node — rather than on
    the post node itself. So if this post carries no media of its own, drop into
    the inline-media node before giving up.
    """
    if post.get("carousel_media") or _pick_image(post) or _pick_video(post):
        return post
    inline = (post.get("text_post_app_info") or {}).get("linked_inline_media")
    return inline or post


def _parent_with_media(page: str, post: dict) -> dict | None:
    """For a reply without media: the nearest post up the chain that has some.

    Matched strictly by reply_to_post_id == pk — the page also carries recommended
    posts, sometimes by the same author, and their media must never be picked up.
    """
    nodes = {}
    for blob in _json_blobs(page):
        for node in _walk(blob):
            if node.get("pk") and node.get("code"):
                nodes.setdefault(str(node["pk"]), []).append(node)
    seen = set()
    while True:
        parent = (post.get("text_post_app_info") or {}).get("reply_to_post_id")
        if not parent or parent in seen or str(parent) not in nodes:
            return None
        seen.add(parent)
        copies = nodes[str(parent)]  # a post may also appear as a shortened stub
        for node in copies:
            if _post_media(node):
                return node
        post = max(copies, key=lambda n: bool((n.get("text_post_app_info") or {}).get("reply_to_post_id")))


def _post_media(post: dict) -> list[tuple[str, str]]:
    """(url, ext) for EXACTLY this post — single or carousel, one file per item."""
    post = _media_source(post)
    items = post.get("carousel_media") or [post]
    media = []
    for it in items:
        v = _pick_video(it)
        if v:
            media.append((v, _ext_from_url(v, "mp4")))
            continue
        img = _pick_image(it)
        if img:
            media.append((img, _ext_from_url(img, "jpg")))
    return media


def _dash_manifests(post: dict) -> list[str | None]:
    """DASH manifest (or None) for every item of _post_media, in the same order."""
    post = _media_source(post)
    items = post.get("carousel_media") or [post]
    return [it.get("video_dash_manifest") if _pick_video(it) else None
            for it in items if _pick_video(it) or _pick_image(it)]


# ── Downloads ─────────────────────────────────────────────────────────────────

def _download(session: requests.Session, media: list, workdir: str, author: str, job: dict) -> list[str]:
    paths = []
    try:
        for i, (url, ext) in enumerate(media, 1):
            # The fbcdn edge sometimes stalls on a read; one stall used to sink
            # the whole post. Retry a couple of times before giving up.
            for attempt in range(3):
                try:
                    r = session.get(url, timeout=60, headers={"Referer": "https://www.threads.com/"})
                    r.raise_for_status()
                    break
                except requests.RequestException:
                    if attempt == 2:
                        raise
            name = safe_name(f"{author}_threads_{i}") + f".{ext}"
            path = os.path.join(workdir, name)
            with open(path, "wb") as f:
                f.write(r.content)
            paths.append(path)
            job["progress"] = int(i / len(media) * 100)
    except Exception:
        for p in paths:  # don't leave a partial set behind for the fallback to mix with
            try:
                os.remove(p)
            except OSError:
                pass
        raise
    return paths


def _area(path: str) -> int:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x", path],
        capture_output=True, text=True, timeout=30,
    ).stdout.strip()
    w, h = out.split("x")[:2]
    return int(w) * int(h)


def _upgrade(session: requests.Session, manifest: str, path: str, job: dict) -> None:
    """Replace a video with its larger DASH version, if there is one.

    video_versions is often capped (720p, sometimes 360p) while the DASH manifest goes
    up to 1080p, as VP9 without sound. So: DASH picture re-encoded to h264 plus the
    soundtrack of the file we already have. TET_MAX_BYTES caps the result (the Telegram
    bot sets it). Any trouble leaves the original file untouched.
    """
    limit = int(os.environ.get("TET_MAX_BYTES") or 0)
    src, out = path + ".dash", path + ".hq.mp4"
    try:
        streams = {}  # frame area -> (bandwidth, url), the best bitrate of each size
        for rep in ET.fromstring(manifest).iterfind(".//{*}Representation"):
            url = rep.findtext("{*}BaseURL")
            area = int(rep.get("width") or 0) * int(rep.get("height") or 0)  # 0 for audio
            if url and area:
                streams[area] = max(streams.get(area, (0, "")), (int(rep.get("bandwidth") or 0), url))
        floor = _area(path) * 1.05
        for area in sorted((a for a in streams if a > floor), reverse=True):
            r = session.get(streams[area][1], timeout=60, headers={"Referer": "https://www.threads.com/"})
            r.raise_for_status()
            if limit and len(r.content) > limit:
                continue
            with open(src, "wb") as f:
                f.write(r.content)
            job["progress"] = None  # indeterminate: transcoding
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-i", src, "-i", path, "-map", "0:v:0", "-map", "1:a?",
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                 "-c:a", "copy", "-movflags", "+faststart", out],
                check=True, capture_output=True, timeout=900,
            )
            if not limit or os.path.getsize(out) <= limit:
                os.replace(out, path)
                return
    except Exception as e:
        print(f"[the-tet] threads: kept the regular version ({e})", file=sys.stderr)
    finally:
        for p in (src, out):
            if os.path.exists(p):
                os.remove(p)


def _optional_fallback(url: str, shortcode: str | None, workdir: str, job: dict) -> list[str]:
    """Pluggable local-only fallback. No-op if the optional module isn't installed."""
    try:
        from .threads_fallback import fetch as fallback_fetch
    except Exception:
        return []
    try:
        return fallback_fetch(url, shortcode, workdir, job)
    except Exception as e:
        print(f"[the-tet] threads: fallback failed: {e}", file=sys.stderr)
        return []


def run(url: str, workdir: str, job: dict, opts: dict) -> list[str]:
    author = _author(url)
    shortcode = _shortcode(url)
    job["title"] = job.get("title") or f"Threads — @{author}"
    job["uploader"] = f"@{author}"
    job["progress"] = None

    session = _session()

    # deterministic: media bound to the post's pk
    media, manifests = [], []
    try:
        resp = session.get(url, timeout=30)
        page = resp.text
        # /share/<id>/ links carry no author or shortcode — the redirect target does.
        if not shortcode:
            shortcode = _shortcode(resp.url)
            if author == "threads":
                author = _author(resp.url)
                job["uploader"] = f"@{author}"
        # A /share/ link that lands on a profile instead of /post/ is a deleted or
        # hidden post: the page's first post belongs to someone else's media.
        post = None if (not shortcode and "/share/" in url) else _find_post(page, shortcode)
        if post:
            media = _post_media(post)
            if not media:
                parent = _parent_with_media(page, post)
                if parent:
                    post, media = parent, _post_media(parent)
                    author = (parent.get("user") or {}).get("username") or author
            manifests = _dash_manifests(post)
    except Exception as e:
        print(f"[the-tet] threads: SSR fetch/parse failed: {e}", file=sys.stderr)

    paths = []
    if media:
        job["total"] = len(media)
        try:
            paths = _download(session, media, workdir, author, job)
            if opts.get("format") != "audio":
                for path, manifest in zip(paths, manifests):
                    if manifest:
                        _upgrade(session, manifest, path, job)
        except Exception as e:
            print(f"[the-tet] threads: download failed ({e})", file=sys.stderr)

    # optional fallback (local-only; absent in the public repo)
    if not paths:
        paths = _optional_fallback(url, shortcode, workdir, job)

    if not paths:
        raise RuntimeError("No media found on this Threads post")

    if opts.get("format") == "audio":
        paths = extract_audio(paths, job)
    job["thumbnail"] = None
    return paths
