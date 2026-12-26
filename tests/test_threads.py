"""python -m unittest tests.test_threads — no network; needs ffmpeg."""
import json
import os
import subprocess
import tempfile
import unittest
from unittest import mock

from tet import threads


def clip(path, size, codec="libx264", audio=False, extra=()):
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"testsrc=s={size}:d=1:r=10"]
    if audio:
        cmd += ["-f", "lavfi", "-i", "sine=d=1", "-c:a", "aac"]
    subprocess.run(cmd + ["-c:v", codec, "-pix_fmt", "yuv420p", *extra, "-f", "mp4", path], check=True)
    with open(path, "rb") as f:
        return f.read()


def probe(path, stream, field):
    return subprocess.run(["ffprobe", "-v", "error", "-select_streams", stream, "-show_entries",
                           f"stream={field}", "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip()


def manifest(*reps):
    body = "".join(f'<Representation width="{w}" height="{h}" bandwidth="{b}" mimeType="video/mp4">'
                   f"<BaseURL>{u}</BaseURL></Representation>" for w, h, b, u in reps)
    return ('<MPD xmlns="urn:mpeg:dash:schema:mpd:2011"><Period>'
            f'<AdaptationSet contentType="video">{body}</AdaptationSet>'
            '<AdaptationSet contentType="audio"><Representation bandwidth="9" mimeType="audio/mp4">'
            "<BaseURL>https://cdn/audio.mp4</BaseURL></Representation></AdaptationSet></Period></MPD>")


def post(code, pk, user="me", video=None, dash=None, reply_to=None):
    return {"code": code, "pk": pk, "taken_at": 1, "user": {"username": user}, "video_dash_manifest": dash,
            "video_versions": [{"url": video, "width": 1, "height": 1}] if video else None,
            "text_post_app_info": {"is_reply": bool(reply_to), "reply_to_post_id": reply_to}}


class ThreadsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = cls.tmp.name
        cls.files = {
            "https://cdn/plain.mp4": clip(f"{d}/p", "160x120", audio=True),
            "https://cdn/mid.mp4": clip(f"{d}/m", "320x240"),
            "https://cdn/big.mp4": clip(f"{d}/b", "640x480"),
            "https://cdn/junk.mp4": b"not a video",
        }

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def download(self, posts, code="AAA", fmt="video", env=None):
        page = ('<script type="application/json">' + json.dumps({"posts": posts}) + "</script>")
        self.got = []

        def get(url, **kw):
            r = mock.Mock(url=url, text=page)
            if url.startswith("https://cdn/"):
                self.got.append(url)
                if url not in self.files:
                    raise threads.requests.ConnectionError("404")
                r.content = self.files[url]
            return r
        work = tempfile.mkdtemp(dir=self.tmp.name)
        with mock.patch.object(threads, "_session", return_value=mock.Mock(get=get)), \
                mock.patch.dict(os.environ, env or {}):
            paths = threads.run(f"https://www.threads.com/@me/post/{code}", work, {}, {"format": fmt})
        self.assertEqual(sorted(os.listdir(work)), sorted(os.path.basename(p) for p in paths))  # no leftovers
        return paths

    def width(self, path):
        return probe(path, "v:0", "width")

    def test_reply_takes_media_from_parent(self):
        [p] = self.download([
            post("AAA", "3", reply_to="2"), post("BBB", "2", "mid", reply_to="1"),
            post("ZZZ", "9", "root", video="https://cdn/big.mp4"),  # same author, unrelated post
            post("CCC", "1", "root", video="https://cdn/plain.mp4")])
        self.assertEqual(self.width(p), "160")
        self.assertTrue(os.path.basename(p).startswith("root_threads"))

    def test_reply_keeps_its_own_media(self):
        [p] = self.download([post("AAA", "2", video="https://cdn/plain.mp4", reply_to="1"),
                             post("CCC", "1", "root", video="https://cdn/big.mp4")])
        self.assertEqual(self.width(p), "160")

    def test_neighbour_media_is_never_used(self):
        for reply_to in (None, "1", "404"):
            with self.assertRaisesRegex(RuntimeError, "No media"):
                self.download([post("AAA", "2", reply_to=reply_to), post("CCC", "1", "root"),
                               post("ZZZ", "9", "root", video="https://cdn/big.mp4")])

    def test_reply_loop_ends(self):
        with self.assertRaisesRegex(RuntimeError, "No media"):
            self.download([post("AAA", "2", reply_to="1"), post("CCC", "1", reply_to="2")])

    def test_better_dash_replaces_plain(self):
        [p] = self.download([post("AAA", "1", video="https://cdn/plain.mp4", dash=manifest(
            (320, 240, 5, "https://cdn/mid.mp4"), (640, 480, 9, "https://cdn/big.mp4")))])
        self.assertEqual((self.width(p), probe(p, "v:0", "codec_name"), probe(p, "a:0", "codec_name")),
                         ("640", "h264", "aac"))

    def test_plain_file_survives_any_dash_trouble(self):
        for dash in (None, "<oops", manifest(), manifest((160, 120, 9, "https://cdn/big.mp4")),
                     manifest((640, 480, 9, "https://cdn/gone.mp4")), manifest((640, 480, 9, "https://cdn/junk.mp4"))):
            [p] = self.download([post("AAA", "1", video="https://cdn/plain.mp4", dash=dash)])
            self.assertEqual(self.width(p), "160", dash)

    def test_size_limit_keeps_plain_file(self):
        dash = manifest((640, 480, 9, "https://cdn/big.mp4"))
        [p] = self.download([post("AAA", "1", video="https://cdn/plain.mp4", dash=dash)], env={"TET_MAX_BYTES": "100"})
        self.assertEqual(self.width(p), "160")

    def test_next_stream_is_tried_when_best_is_too_big(self):
        dash = manifest((320, 240, 5, "https://cdn/mid.mp4"), (640, 480, 9, "https://cdn/big.mp4"))
        posts = [post("AAA", "1", video="https://cdn/plain.mp4", dash=dash)]
        big = os.path.getsize(self.download(posts)[0])
        [p] = self.download(posts, env={"TET_MAX_BYTES": str(big - 1)})
        self.assertEqual(self.width(p), "320")

    def test_audio_skips_dash(self):
        [p] = self.download([post("AAA", "1", video="https://cdn/plain.mp4",
                                  dash=manifest((640, 480, 9, "https://cdn/big.mp4")))], fmt="audio")
        self.assertTrue(p.endswith(".mp3"))
        self.assertEqual(self.got, ["https://cdn/plain.mp4"])


if __name__ == "__main__":
    unittest.main()
