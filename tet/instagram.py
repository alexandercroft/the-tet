"""Instagram reels, posts, carousels & photos.

yt-dlp goes first: it downloads public reels/videos **without any login**, which
is the common case for most users. gallery-dl is the fallback — it's stronger for
multi-image carousels. Both run logged-out only: Chrome cookies are never sent
to Instagram (an automated logged-in session gets the account logged out).
"""
import os
import subprocess

import yt_dlp

from .common import (
    USER_AGENT,
    ensure_h264,
    extract_audio,
    reset_dir,
)


# Only logged-out attempts. Do not add True here: see the note in run().
INSTAGRAM_COOKIE_MODES = (False,)


def _ytdlp(url: str, workdir: str, job: dict, use_cookies: bool, audio: bool) -> list[str]:
    def hook(d):
        if d["status"] == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            if total:
                job["progress"] = int(d.get("downloaded_bytes", 0) / total * 100)

    ydl_opts = {
        "outtmpl": os.path.join(workdir, "%(title).70s [%(id)s].%(ext)s"),
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "http_headers": {"User-Agent": USER_AGENT},
        "progress_hooks": [hook],
        "merge_output_format": "mp4",
        # Prefer h264: macOS QuickTime/Preview can't decode VP9, which Instagram
        # serves for higher resolutions. This picks an h264 rendition whenever one
        # exists (no transcode); the central ensure_h264 guard handles VP9-only posts.
        "format_sort": ["vcodec:h264"],
    }
    if audio:
        ydl_opts["format"] = "ba/b"
        ydl_opts["postprocessors"] = [
            {"key": "FFmpegExtractAudio", "preferredcodec": "mp3"}
        ]
    if use_cookies:
        raise RuntimeError("Instagram cookies are disabled (24.11.2026)")

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)

    files = [os.path.join(workdir, f) for f in os.listdir(workdir)]
    if files and isinstance(info, dict):
        job["title"] = info.get("title") or job.get("title")
        job["uploader"] = info.get("uploader") or info.get("channel")
        job["thumbnail"] = info.get("thumbnail")
    return files


def _gallery_dl(url: str, workdir: str, with_cookies: bool) -> list[str]:
    cmd = ["gallery-dl", "-D", workdir]
    if with_cookies:
        raise RuntimeError("Instagram cookies are disabled (24.11.2026)")
    cmd.append(url)
    subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    return [os.path.join(workdir, f) for f in os.listdir(workdir)]


def run(url: str, workdir: str, job: dict, opts: dict) -> list[str]:
    audio = opts.get("format") == "audio"
    job["progress"] = None

    # Each method runs at most once and only if the previous yielded nothing,
    # so the media is downloaded a single time (no duplicates).
    # Instagram is NEVER fetched with Chrome cookies (24.11.2026): automated
    # requests on a logged-in session got the account logged out. Public reels
    # download fine logged-out; anything login-gated is out of scope.
    # 1) yt-dlp — public reels/videos, no login.
    for use_cookies in INSTAGRAM_COOKIE_MODES:
        reset_dir(workdir)
        try:
            files = _ytdlp(url, workdir, job, use_cookies, audio)
            if files:
                ensure_h264(files, job)  # transcode VP9/AV1 reels for Apple players
                job["progress"] = 100
                return files
        except Exception:
            pass

    # 2) gallery-dl fallback — multi-image carousels, still logged-out.
    for with_cookies in INSTAGRAM_COOKIE_MODES:
        reset_dir(workdir)
        files = _gallery_dl(url, workdir, with_cookies)
        if files:
            if audio:
                files = extract_audio(files, job)  # gallery-dl only fetches the full video
            ensure_h264(files, job)  # transcode VP9/AV1 reels for Apple players
            job["progress"] = 100
            return files

    raise RuntimeError(
        "Instagram: could not download logged-out — the post may be private or "
        "login-gated. Cookies are disabled for Instagram on purpose."
    )
