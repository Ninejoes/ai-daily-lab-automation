"""Unit tests for AI Daily Lab non-duplicate publishing and anti-spam comment responder."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from PIL import Image

from engine.ai_content_writer import CURATED_PROMPT_PLAYBOOKS, select_next_ai_lab_post
from engine.comment_responder import is_comment_spam_or_noise, process_pending_facebook_comments
from engine.history_store import is_topic_duplicate, record_posted_item
from engine.pipeline import run_publish_pipeline


class AIDailyLabTests(unittest.TestCase):
    def test_zero_duplicate_post_selection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            hist = Path(tmp) / "posted_items.json"
            pb0 = CURATED_PROMPT_PLAYBOOKS[0]
            record_posted_item(
                title=pb0["title"],
                mode="photo-prompt",
                source_url=pb0["source_url"],
                fb_result="https://www.facebook.com/1",
                history_path=hist,
            )
            self.assertTrue(
                is_topic_duplicate(
                    pb0["title"],
                    pb0["source_url"],
                    posted_records=[{"title": pb0["title"], "source_url": pb0["source_url"]}],
                )
            )
            with patch.dict(os.environ, {}, clear=True):
                next_post = select_next_ai_lab_post(slot_mode="afternoon_prompt", history_path=hist)
            self.assertNotEqual(next_post.title, pb0["title"])

    def test_photo_card_pipeline_renders_dark_tech_card(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            hist = Path(tmp) / "posted_items.json"
            out_png = Path(tmp) / "card.png"
            with (
                patch.dict(os.environ, {}, clear=True),
                patch("engine.pipeline.download_best_ai_photo", return_value=None),
            ):
                res = run_publish_pipeline(
                    mode="photo-prompt",
                    output_path=out_png,
                    publish=False,
                    history_path=hist,
                )
            self.assertTrue(out_png.exists() and out_png.stat().st_size > 40_000)
            with Image.open(out_png) as im:
                self.assertEqual(im.size, (1080, 1350))
            self.assertEqual(res["facebook"], "render_only")

    def test_anti_spam_comment_responder_filters_and_persists(self) -> None:
        self.assertTrue(is_comment_spam_or_noise("เว็บตรงสล็อต แอดไลน์ https://bad.link"))
        self.assertTrue(is_comment_spam_or_noise("👍"))
        self.assertFalse(is_comment_spam_or_noise("ขอตัวอย่าง Prompt สำหรับเขียนอีเมลหน่อยครับ"))

        fake_posts = MagicMock(ok=True)
        fake_posts.json.return_value = {
            "data": [
                {
                    "id": "post_1",
                    "message": "แจกสูตร Prompt 3 ชั้น",
                    "comments": {
                        "data": [
                            {"id": "c_self", "from": {"id": "PAGE123", "name": "AI Daily Lab"}, "message": "ลิงก์อยู่ตรงนี้", "comments": {"data": []}},
                            {"id": "c_spam", "from": {"id": "U2", "name": "Spam"}, "message": "แอดไลน์เว็บตรง http://scam.test", "comments": {"data": []}},
                            {"id": "c_good", "from": {"id": "U3", "name": "สมชาย"}, "message": "ลองใช้แล้วดีมากครับ มีเทคนิค Gemini เพิ่มไหม", "comments": {"data": []}},
                        ]
                    },
                }
            ]
        }
        fake_reply = MagicMock(ok=True)
        fake_reply.json.return_value = {"id": "reply_1"}

        with tempfile.TemporaryDirectory() as tmp:
            rep_path = Path(tmp) / "replied.json"
            with (
                patch.dict(os.environ, {"FB_PAGE_ID": "PAGE123", "FB_PAGE_TOKEN": "TOK"}, clear=True),
                patch("engine.comment_responder.requests.get", return_value=fake_posts),
                patch("engine.comment_responder.requests.post", return_value=fake_reply) as mock_post,
            ):
                r1 = process_pending_facebook_comments(replied_path=rep_path)
                self.assertEqual(r1["replied_count"], 1)
                self.assertEqual(r1["skipped_spam"], 1)
                self.assertEqual(mock_post.call_count, 1)

                # Running again immediately MUST NOT double-reply to c_good
                r2 = process_pending_facebook_comments(replied_path=rep_path)
                self.assertEqual(r2["replied_count"], 0)
                self.assertEqual(mock_post.call_count, 1)

    def test_shake_free_reel_render_30fps(self) -> None:
        import wave
        import numpy as np
        from engine.media_renderer import render_ai_reel

        def _fake_voice(_text: str, out_wav: Path) -> float:
            sr = 44100
            n = int(sr * 1.2)
            t = np.linspace(0.0, 1.2, n, endpoint=False, dtype=np.float32)
            pcm = (np.sin(2 * np.pi * 220 * t) * 8000).astype(np.int16)
            stereo = np.stack([pcm, pcm], axis=1)
            with wave.open(str(out_wav), "wb") as wf:
                wf.setnchannels(2)
                wf.setsampwidth(2)
                wf.setframerate(sr)
                wf.writeframes(stereo.tobytes())
            return 1.2

        repo_root = Path(__file__).resolve().parent.parent
        with tempfile.TemporaryDirectory() as tmp:
            post = select_next_ai_lab_post(slot_mode="morning_news", history_path=Path(tmp) / "empty.json")
            out_mp4 = Path(tmp) / "test_reel.mp4"
            work_dir = Path(tmp) / "w"
            work_dir.mkdir(parents=True, exist_ok=True)
            with patch("engine.media_renderer.synthesize_thai_voice", side_effect=_fake_voice):
                res_path, dur = render_ai_reel(
                    post=post,
                    hero_photo=None,
                    fonts_dir=repo_root / "assets" / "fonts",
                    work_dir=work_dir,
                    output_path=out_mp4,
                )
            self.assertTrue(res_path.is_file() and res_path.stat().st_size > 20_000)
            self.assertGreaterEqual(dur, 4.0)

    def test_studio_aspect_ratio_rule_and_16x9_render(self) -> None:
        from engine.media_renderer import _compose_studio_beat_bg, resolve_ai_video_dimensions

        self.assertEqual(resolve_ai_video_dimensions(55.0), (1080, 1920, "9:16"))
        self.assertEqual(resolve_ai_video_dimensions(179.9), (1080, 1920, "9:16"))
        self.assertEqual(resolve_ai_video_dimensions(180.0), (1920, 1080, "16:9"))
        self.assertEqual(resolve_ai_video_dimensions(310.0), (1920, 1080, "16:9"))

        with tempfile.TemporaryDirectory() as tmp:
            post = select_next_ai_lab_post(slot_mode="morning_news", history_path=Path(tmp) / "empty.json")
        fonts_dir = Path(__file__).resolve().parent.parent / "assets" / "fonts"
        bg_9 = _compose_studio_beat_bg(post=post, beat_idx=0, fonts_dir=fonts_dir, width=1080, height=1920, aspect="9:16")
        bg_16 = _compose_studio_beat_bg(post=post, beat_idx=0, fonts_dir=fonts_dir, width=1920, height=1080, aspect="16:9")
        self.assertEqual(bg_9.size, (1080, 1920))
        self.assertEqual(bg_16.size, (1920, 1080))


if __name__ == "__main__":
    unittest.main()
