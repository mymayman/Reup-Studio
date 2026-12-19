import json
from pathlib import Path
import tempfile
import shutil
import unittest
from unittest.mock import patch
import wave

import engine
from speech import Cue, DATA, generate, parse, srt, synthesize, ffmpeg


class Speaker:
    def synthesize_wav(self, text, wav):
        wav.setparams((1, 2, 22050, 0, "NONE", ""))
        wav.writeframes(b"\x01\x00" * 4410)


class SpeechTests(unittest.TestCase):
    def test_roundtrip(self):
        rows = [Cue(25, 510, "你好"), Cue(3600001, 3600455, "Tiếng Việt")]
        self.assertEqual(parse(srt(rows).replace("\n", "\r\n")), rows)

    def test_bad_timing(self):
        for text in ["", "1\ninvalid", srt([Cue(2, 1, "a")]),
                     srt([Cue(0, 230, "a"), Cue(210, 450, "b")])]:
            with self.assertRaises(ValueError):
                parse(text)

    @patch("speech.requests.Session")
    def test_translate_and_rewrite(self, session):
        post = session.return_value.__enter__.return_value.post
        reply = post.return_value.json
        reply.return_value = {"response": json.dumps({"0": "Xin chào"})}
        for rewrite in (False, True):
            self.assertEqual(generate([Cue(230, 700, "你好")], rewrite), [Cue(230, 700, "Xin chào")])
        self.assertFalse(post.call_args.kwargs["allow_redirects"])
        self.assertTrue(post.call_args.args[0].startswith("http://127.0.0.1:"))
        reply.return_value = {"response": "{}"}
        with self.assertRaises(RuntimeError):
            generate([Cue(0, 800, "A")])

    def test_too_long(self):
        with tempfile.TemporaryDirectory() as root, self.assertRaises(ValueError):
            synthesize([Cue(0, 40, "A")], "a", 0, 0, Path(root), Speaker())

    def test_render_and_clip_binding(self):
        parent = DATA / "speech"
        parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=parent) as folder, tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "mẫu.mp4"
            ffmpeg("-f", "lavfi", "-i", "color=black:s=320x180:d=1", "-c:v", "libx264", src)
            rows = [Cue(200, 950, "Xin chào")]
            with patch("speech.uuid4") as uid:
                uid.return_value.hex = Path(folder).name + "_test"
                voice = synthesize(rows, src, 0, 1, parent, Speaker())
            self.addCleanup(shutil.rmtree, voice.parent)
            with wave.open(str(voice)) as wav:
                self.assertEqual(wav.readframes(4410), bytes(8820))
                self.assertEqual(wav.readframes(1), b"\x01\x00")
            with self.assertRaises(ValueError):
                engine.render(src, tmp, 0.1, 1, voice=voice)
            video = engine.render(src, tmp, 0, 1, voice=voice)
            raw = Path(tmp) / "frame.raw"
            ffmpeg("-ss", 0.5, "-i", video, "-frames:v", 1, "-pix_fmt", "gray", "-f", "rawvideo", raw)
            self.assertGreater(max(raw.read_bytes()), 100)

    @patch("speech.requests.Session")
    def test_retry_invalid_batch_without_duplicate(self, session):
        post = session.return_value.__enter__.return_value.post
        post.return_value.json.side_effect = [
            {"response": '{"0":"A","1":""}'}, {"response":"Một"}, {"response":"Hai"}]
        self.assertEqual(generate([Cue(0, 500, "一"), Cue(500, 800, "二")]),
                         [Cue(0, 500, "Một"), Cue(500, 800, "Hai")])
        self.assertNotIn("format", post.call_args.kwargs["json"])

    @patch("speech.requests.Session")
    def test_ollama_diagnostics(self, session):
        import requests
        post = session.return_value.__enter__.return_value.post
        response = requests.Response()
        response.status_code = 404
        response._content = b'{"error":"model not found"}'
        for error, hint in [(requests.ConnectionError(), "ollama serve"),
                            (requests.Timeout(), "thời gian"),
                            (requests.HTTPError(response=response), "ollama pull")]:
            post.side_effect = error
            with self.assertRaisesRegex(RuntimeError, hint):
                generate([Cue(0, 500, "一")])

    def test_borrow_gap_and_clip_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows = [Cue(0, 50, "Một"), Cue(300, 340, "Hai")]
            voice = synthesize(rows, "a", 0, 0.5, Path(tmp), Speaker())
            saved = parse(voice.with_suffix(".srt").read_text(encoding="utf-8"))
            self.assertEqual(saved, [Cue(0, 200, "Một"), Cue(300, 500, "Hai")])
            self.assertEqual(rows[0].end, 50)
            with wave.open(str(voice)) as wav:
                self.assertEqual(wav.getnframes(), 11025)

    def test_adjacent_short_cues(self):
        from speech import fit_cue
        rows = [Cue(0, 600, "A"), Cue(700, 750, "B"), Cue(750, 950, "C")]
        self.assertEqual(fit_cue(rows, 1, 600, 950, 4410), Cue(650, 750, "B"))

    def test_list_all_overflows(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaisesRegex(ValueError, r"(?s)Câu 1.*Câu 2"):
            synthesize([Cue(0, 30, "A"), Cue(30, 60, "B")], "a", 0, 0, Path(tmp), Speaker())
