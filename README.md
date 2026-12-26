<div align="center">

# The TET

**English** · [Русский](README.ru.md)

**A self-hosted, universal media extractor with a light tactical-HUD interface.**

Paste a link — YouTube, Instagram, Threads, a public Telegram post, or a direct
file — and The TET auto-detects the source and downloads the media straight into
your folder. No accounts, no ads, runs entirely on your machine.

![Python](https://img.shields.io/badge/python-3.10+-blue)
![Platform](https://img.shields.io/badge/platform-macOS-lightgrey)
![License](https://img.shields.io/badge/license-MIT-green)

<br>

<img src="assets/preview.jpg" alt="The TET interface" width="840">

</div>

---

## Features

- **One box, any link.** The source is detected from the URL and routed to the
  right download engine automatically.
- **Five engines under one roof** — video sites, Instagram, Threads, Telegram,
  and plain file links (see the table below).
- **Saves straight to a folder** — no "Save as" dialog dance. Default
  `~/Downloads`, configurable.
- **Live extraction queue** with an ERC "magnetic-tape" progress bar — diagonal
  stripes light up as the download is written.
- **Reveal in Finder** — jump straight to the downloaded file.
- **Clean, dependency-light UI** — vanilla HTML/CSS/JS, no build step.
- **Uses your browser session** — reads cookies from Chrome for content
  that needs a login. Never for Instagram.

## Supported sources

| Source | What it grabs | Engine |
|--------|---------------|--------|
| **Video** | YouTube, TikTok, X/Twitter, Vimeo, Reddit, Facebook, Twitch, Instagram **Reels**, and [1000+ other sites](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md) | [yt-dlp](https://github.com/yt-dlp/yt-dlp) |
| **Instagram** | Reels, posts, carousels, photos | [yt-dlp](https://github.com/yt-dlp/yt-dlp) (public posts, no login) → [gallery-dl](https://github.com/mikf/gallery-dl) fallback |
| **Threads** | Post videos and images | post's embedded media JSON (cookies from Chrome) |
| **Telegram** | Media from **public** channel posts (video + photos) | built-in `t.me` embed scraper |
| **File** | Any direct file URL — `.mp4`, `.pdf`, `.zip`, `.jpg`, … | streamed HTTP download |

### What do "Video" and "File" mean?

- **Video** is the catch-all engine powered by yt-dlp. It's **not just YouTube** —
  it handles YouTube *and* 1000+ other video/audio sites (TikTok, X, Vimeo,
  Reddit, Twitch, SoundCloud, …). If you paste a link to a known video platform,
  it goes here.
- **File** is for **direct links to a file** — a URL that points straight at the
  bytes, e.g. `https://example.com/clip.mp4` or `…/report.pdf`. The TET just
  streams that file to disk as-is. Use it for anything that isn't a social
  platform page.

## How it works

```
                ┌──────────────┐
  paste URL ──▶ │  detect()    │ ──▶ threads   → post JSON (Chrome cookies)
                │  by hostname │ ──▶ instagram → yt-dlp
                │  + extension │ ──▶ telegram  → t.me embed scraper
                └──────────────┘ ──▶ file      → HTTP stream
                                 └─▶ video     → yt-dlp (1000+ sites)
                                          │
                                          ▼
                                   ~/Downloads
```

Each download runs in its own background thread; the UI polls job status and
animates the progress tape until the file lands in your output folder.

## Quick start

```bash
# 1. system prerequisites
brew install python ffmpeg

# 2. get the code
git clone https://github.com/alexandercroft/the-tet.git
cd the-tet

# 3. run it (first run sets everything up)
./run.sh
```

Then open **http://127.0.0.1:8900**, paste a link, and hit **EXTRACT**.

`run.sh` creates a virtualenv, installs the Python dependencies, and downloads a
Chromium build for Playwright (~150 MB). Subsequent runs
just start the server.

### Manual setup (instead of run.sh)

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python -m playwright install chromium
python app.py
```

## Usage

1. Paste a link into the input box. The matching **SOURCE** chip lights up so you
   can see how it was detected.
2. Press **EXTRACT** (or Enter).
3. A card appears in the **Extraction Queue** with a live progress tape.
4. When it reads **TAPE COMPLETE**, the file is already in your output folder.
5. Hit **REVEAL IN FINDER** to open it.

You can queue several links one after another — each gets its own card.

### Command line

Prefer the terminal? The same engines are available via a CLI:

```bash
source venv/bin/activate
python cli.py "https://www.youtube.com/watch?v=…"      # auto-detects source
python cli.py "https://t.me/channel/123"               # telegram
python cli.py "https://example.com/file.pdf"           # direct file
python cli.py "<url>" --audio                           # mp3 for video sources
python cli.py "<url>" -o ~/Movies                       # custom output folder
```

It prints the saved file paths to stdout.

## Configuration

All settings are environment variables:

| Variable | Default | Purpose |
|----------|---------|---------|
| `TET_OUTPUT` | `~/Downloads` | folder downloads are saved to |
| `TET_CHROME_PROFILE` | *(Chrome's default)* | which Chrome profile to read cookies from, e.g. `"Default"` or `"Profile 1"` |
| `PORT` | `8900` | local server port |

```bash
TET_OUTPUT="$HOME/Movies/TET" TET_CHROME_PROFILE="Default" ./run.sh
```

## Automatic updates of yt-dlp

Sites change often, and an outdated yt-dlp stops downloading from them. On a Mac
you can turn on a daily check:

```bash
venv/bin/python update_engine.py --schedule     # every day at 06:45
venv/bin/python update_engine.py --unschedule   # turn it off
venv/bin/python update_engine.py                # check and update right now
```

- Every check downloads up to about 80 MB from YouTube (more when there is a new
  version to test), because an outdated yt-dlp often fails only after the first
  10–30 MB.
- A new version is tested in a temporary folder first. If it does not work, the
  current one stays.
- New versions are installed two days after release, or at once if the current one
  no longer works.
- If a download is running, the update waits until the next day.
- You get a notification after an update. Restart The TET if it is open.

The log is in `~/Library/Logs/the-tet-update.log`. Keep the `the-tet` folder outside
Documents, Desktop and Downloads: macOS may block background access to them. If you
move the folder, run `--schedule` again.

## Cookies & logins

The TET reads cookies from your local **Chrome** so it can fetch content that
requires being signed in.

- **Instagram is always read without your account.** Cookies are never sent
  there: automated requests on a signed-in session can get the account logged
  out or restricted. Public reels, photos and carousels work. Private posts
  do not.
- If your session lives in a **non-default Chrome profile**, point
  `TET_CHROME_PROFILE` at it (e.g. `"Profile 1"`).
- **Threads** reads the post's embedded media JSON; being logged into Threads in
  Chrome helps with private or restricted posts. Videos come in the largest size
  Threads has, up to 1080p. A reply without media gives the media of the post it
  answers. To cap the size of a Threads video, set `TET_MAX_BYTES`.
- **Telegram** works only for **public** channels/posts (the `t.me` web preview).

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| Instagram private post fails | Expected: The TET does not use your Instagram account. Private posts are not available |
| Threads → "No media found" | The post may be private, or you're not logged into Threads in Chrome |
| `ffmpeg not found` | `brew install ffmpeg` |
| Video download fails, YouTube says `403 Forbidden` | yt-dlp is out of date: `venv/bin/pip install -U "yt-dlp[default]"`, then restart the app. To keep it current, see [Automatic updates](#automatic-updates-of-yt-dlp) |
| Wrong cookies used | Set `TET_CHROME_PROFILE` to the profile where you're logged in |

## Project structure

```
the-tet/
├── app.py              # Flask server, job queue, source routing
├── tet/
│   ├── detect.py       # URL → engine
│   ├── common.py       # output dir, cookies, filename/move helpers
│   ├── video.py        # yt-dlp
│   ├── instagram.py    # yt-dlp (public) + gallery-dl fallback
│   ├── threads.py      # post JSON (Chrome cookies)
│   ├── telegram.py     # t.me embed scraper
│   ├── file.py         # direct HTTP download
│   └── logo.py         # inline logo (data URI)
├── templates/index.html
├── update_engine.py    # daily yt-dlp update (optional)
├── requirements.txt
└── run.sh
```

## Stack

- **Backend:** Python + Flask, one focused module per engine
- **Frontend:** vanilla HTML/CSS/JS, no framework, no build step
- **Engines:** yt-dlp · gallery-dl · Playwright · requests

## Inspired by ReClip

The TET is a spiritual successor to [ReClip](https://github.com/averygan/reclip) —
the same "paste a link, run it on localhost" idea, expanded to more sources and
saving straight to a folder. If you're looking for a **self-hosted media /
video / reels downloader** for **YouTube, TikTok, Instagram, Threads or
Telegram**, this is for you.

## FAQ

**How do I download an Instagram reel without logging in?**
Paste the link and press EXTRACT. Public reels, photos and carousels need no login. Private posts are not supported, because The TET never uses your Instagram account.

**Can it download Telegram videos?**
Yes, from posts in public channels. Private channels are not supported.

**Can I get only the audio from a YouTube video?**
Yes: `python cli.py "<url>" --audio` saves an MP3.

**Are my links sent to a server?**
There is no server of ours. The app runs on your Mac and contacts the sites you download from.

## Disclaimer

For personal use only. Respect copyright and the terms of service of the
platforms you download from. The author is not responsible for misuse.

## More tools by the author

- [WASH](https://github.com/alexandercroft/wash) — removes GPS, metadata and C2PA from photos and videos on your Mac
- [Telegram media bot](https://github.com/alexandercroft/telegram-media-bot) — your own bot: a link in, a file or a transcript out
- [SCRIBE](https://github.com/alexandercroft/scribe) — turns audio and video into text locally on a Mac
- [FFMPEG Converter](https://github.com/alexandercroft/ffmpeg-converter) — converts media to MOV, MP3 or WAV
- [SCOUT](https://github.com/alexandercroft/scout) — collects a competitor's public content and builds a dossier
- [AI video editing](https://github.com/alexandercroft/ai-video-editing) — how to edit video with Claude Code or Codex

## Author

**Alexander Croft (Александр Крофт)** — blogger and teacher: Reels, personal brand and AI for content.

[alexandercroft.com](https://alexandercroft.com) · [YouTube](https://www.youtube.com/channel/UCBrvDDFaPYonf-a8apTNDpA) · [Telegram](https://t.me/alexandercroft1) · [Instagram](https://instagram.com/alexandercroft)

## License

[MIT](LICENSE)
