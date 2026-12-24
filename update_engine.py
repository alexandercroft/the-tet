"""Keep yt-dlp in The TET's venv current.

  venv/bin/python update_engine.py                update if a newer release passes the live check
  venv/bin/python update_engine.py --check        report only
  venv/bin/python update_engine.py --schedule     do it every day at 06:45 (macOS launchd)
  venv/bin/python update_engine.py --unschedule   stop the daily run

A new release is first installed into a temporary folder and must really download 40 MB from
YouTube there: an outdated yt-dlp gets HTTP 403 only after the first 10-30 MB, so asking for
the format list proves nothing. Releases are taken two days after publication, or at once when
the current version no longer downloads.
"""
import datetime as dt
import json
import os
import plistlib
import shutil
import site
import subprocess
import sys
import tempfile
import time
import urllib.request
from importlib.metadata import version
from pathlib import Path

LIVE_URL = "https://www.youtube.com/watch?v=aqz-KE-bpKQ"  # Big Buck Bunny, 10 min, 1080p60
PROBE_BYTES = 40_000_000
PROBE_TRIES = 2  # the 403 is intermittent: every try has to pass
COOLDOWN_DAYS = 2
BUSY_SECONDS = 600
SITE = Path(site.getsitepackages()[0])
LABEL = "the-tet.update-engine"
AGENT = Path.home() / "Library/LaunchAgents" / f"{LABEL}.plist"
LOG = Path.home() / "Library/Logs/the-tet-update.log"


def log(text: str) -> None:
    print(f"{dt.datetime.now():%Y-%m-%d %H:%M} {text}", flush=True)


def notify(text: str) -> None:
    log(text)
    if sys.platform != "darwin":
        return
    script = f'display notification {json.dumps(text, ensure_ascii=False)} with title "The TET"'
    subprocess.run(["/usr/bin/osascript", "-e", script], check=False, capture_output=True)


def probe() -> None:
    """Child process: download PROBE_BYTES with the same choices as tet/video.py."""
    import yt_dlp
    from tet.common import USER_AGENT  # also puts Homebrew (deno, ffmpeg) on PATH

    class Enough(BaseException):
        pass

    def hook(d):
        if d.get("downloaded_bytes", 0) >= PROBE_BYTES:
            raise Enough

    with tempfile.TemporaryDirectory(prefix="tetengine_") as folder:
        options = {
            "outtmpl": f"{folder}/x.%(ext)s", "quiet": True, "noprogress": True,
            "http_headers": {"User-Agent": USER_AGENT}, "progress_hooks": [hook],
            "format": "bv*", "format_sort": ["vcodec:h264"],
        }
        try:
            with yt_dlp.YoutubeDL(options) as ydl:
                ydl.extract_info(LIVE_URL)
        except Enough:
            pass


def works(packages: Path | None = None) -> bool:
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    if packages:
        env["PYTHONPATH"] = str(packages)
    for _ in range(PROBE_TRIES):
        try:
            result = subprocess.run([sys.executable, __file__, "--probe"], env=env,
                                    capture_output=True, text=True, timeout=180)
        except subprocess.TimeoutExpired:
            log("live check timed out")
            return False
        if result.returncode:
            log("live check: " + (result.stderr.strip().splitlines() or ["no output"])[-1])
            return False
    return True


def latest_release() -> tuple[str, int]:
    with urllib.request.urlopen("https://pypi.org/pypi/yt-dlp/json", timeout=60) as response:
        data = json.load(response)
    uploaded = dt.datetime.fromisoformat(data["urls"][0]["upload_time_iso_8601"])
    return data["info"]["version"], (dt.datetime.now(dt.timezone.utc) - uploaded).days


def key(number: str) -> tuple[int, ...]:
    return tuple(int(part) for part in number.split("."))


def busy() -> bool:
    """A download by the app or the CLI is writing files right now."""
    root = Path(tempfile.gettempdir())
    return any(
        time.time() - path.stat().st_mtime < BUSY_SECONDS
        for pattern in ("tet_*", "tet_*/*") for path in root.glob(pattern)
    )


def pip(*args: str) -> bool:
    result = subprocess.run([sys.executable, "-m", "pip", "install", "-q", *args],
                            capture_output=True, text=True, timeout=600)
    if result.returncode:
        log("pip: " + result.stderr.strip()[-500:])
    return result.returncode == 0


def engine_dirs() -> list[Path]:
    return [*SITE.glob("yt_dlp*")]


def replace_engine(target: str, backup: Path) -> bool:
    """Install into the venv; put the previous files back if the result does not work."""
    for folder in engine_dirs():
        shutil.copytree(folder, backup / folder.name)
    if pip(target) and works():
        return True
    for folder in engine_dirs():
        shutil.rmtree(folder)
    for folder in backup.iterdir():
        shutil.copytree(folder, SITE / folder.name)
    return False


def unschedule() -> int:
    if sys.platform != "darwin":
        print("--schedule and --unschedule work on macOS only")
        return 1
    subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}/{LABEL}"], capture_output=True)
    AGENT.unlink(missing_ok=True)
    return 0


def schedule() -> int:
    if unschedule():
        return 1
    AGENT.parent.mkdir(parents=True, exist_ok=True)
    AGENT.write_bytes(plistlib.dumps({
        "Label": LABEL,
        "ProgramArguments": [sys.executable, str(Path(__file__).resolve())],
        "StartCalendarInterval": {"Hour": 6, "Minute": 45},
        "StandardOutPath": str(LOG),
        "StandardErrorPath": str(LOG),
    }))
    result = subprocess.run(["launchctl", "bootstrap", f"gui/{os.getuid()}", str(AGENT)],
                            capture_output=True, text=True)
    if result.returncode:
        print("launchctl: " + result.stderr.strip())
        return 1
    print(f"Scheduled: every day at 06:45. Log: {LOG}")
    if any(Path(__file__).resolve().is_relative_to(Path.home() / name)
           for name in ("Documents", "Desktop", "Downloads")):
        print("Note: macOS may block background access to this folder. If the log says "
              "'Operation not permitted', move the-tet to your home folder and schedule again.")
    return 0


def main() -> int:
    current = version("yt-dlp")
    try:
        latest, age = latest_release()
    except OSError as error:
        log(f"no connection, will try tomorrow: {error}")
        return 0
    healthy = works()
    log(f"installed {current} | live check {'passed' if healthy else 'FAILED'} | latest {latest}, {age} d old")

    if key(latest) <= key(current):
        if not healthy:
            notify(f"yt-dlp {current} failed the YouTube check and there is no newer version yet.")
            return 1
        return 0
    if "--check" in sys.argv:
        return 0
    if healthy and age < COOLDOWN_DAYS:
        log("waiting: the release is too fresh and the current version works")
        return 0

    target = f"yt-dlp[default]=={latest}"
    with tempfile.TemporaryDirectory(prefix="tetengine_") as folder:
        candidate, backup = Path(folder, "candidate"), Path(folder, "backup")
        backup.mkdir()
        if not (pip("--target", str(candidate), target) and works(candidate)):
            notify(f"yt-dlp {latest} failed the check, staying on {current}.")
            return 1
        if busy():
            log("a download is running, will update tomorrow")
            return 0
        if not replace_engine(target, backup):
            notify(f"yt-dlp {latest} did not install, {current} is back.")
            return 1
    notify(f"yt-dlp updated to {latest}. If The TET is running, restart it.")
    return 0


if __name__ == "__main__":
    if "--probe" in sys.argv:
        probe()
    elif "--schedule" in sys.argv:
        raise SystemExit(schedule())
    elif "--unschedule" in sys.argv:
        raise SystemExit(unschedule())
    else:
        raise SystemExit(main())
