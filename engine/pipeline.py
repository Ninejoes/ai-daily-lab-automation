"""Unified orchestrator for AI Daily Lab Photo Posts, Reels, and Comment Replies."""
from __future__ import annotations

import logging
from datetime import datetime
from zoneinfo import ZoneInfo
import os
import shutil
import tempfile
from pathlib import Path

from engine.ai_content_writer import select_next_ai_lab_post
from engine.ai_news_fetcher import download_best_ai_photo
from engine.comment_responder import process_pending_facebook_comments
from engine.fb_publisher import notify_telegram_status, publish_fb_photo_post, publish_fb_reel
from engine.history_store import record_posted_item
from engine.media_renderer import render_ai_photo_card, render_ai_reel

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def run_publish_pipeline(
    *,
    mode: str = "photo-news",
    topic_prompt: str | None = None,
    output_path: Path | None = None,
    publish: bool = False,
    history_path: Path | None = None,
) -> dict[str, str]:
    """Generates a Photo Card (`photo-news`/`photo-prompt`) or Reel (`reel`) and publishes to FB only."""
    repo_root = Path(__file__).resolve().parent.parent
    fonts_dir = repo_root / "assets" / "fonts"
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()

    hour = datetime.now(ZoneInfo("Asia/Bangkok")).hour
    practical = mode == "photo-prompt" or (mode == "reel" and 15 <= hour < 18)
    slot_mode = "afternoon_prompt" if practical else "morning_news"
    post = select_next_ai_lab_post(
        slot_mode=slot_mode,
        topic_prompt=topic_prompt,
        api_key=gemini_key,
        history_path=history_path,
    )
    logger.info("Selected AI Daily Lab [%s]: %s", mode, post.title)

    with tempfile.TemporaryDirectory(prefix="ai-daily-lab-") as tmp_str:
        work_dir = Path(tmp_str)
        hero_kw = f"{post.title} {post.metadata.get('wiki_query', '')}"
        hero_photo = download_best_ai_photo(
            post.source_url,
            post.image_url,
            hero_kw,
            work_dir / "hero.jpg",
        )

        duration_str = "0.0s"
        if mode == "reel":
            final_out = output_path or (repo_root / "outputs" / "ai-daily-lab-reel.mp4")
            temp_mp4 = work_dir / "reel.mp4"
            _, dur = render_ai_reel(
                post=post,
                hero_photo=hero_photo,
                fonts_dir=fonts_dir,
                work_dir=work_dir,
                output_path=temp_mp4,
            )
            final_out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(temp_mp4, final_out)
            duration_str = f"{dur:.1f}s"
            fb_status = publish_fb_reel(final_out, post) if publish else "render_only"
        else:
            final_out = output_path or (repo_root / "outputs" / "ai-daily-lab-photo.png")
            render_ai_photo_card(
                post=post,
                hero_photo=hero_photo,
                fonts_dir=fonts_dir,
                output_path=final_out,
            )
            fb_status = publish_fb_photo_post(final_out, post) if publish else "render_only"

        if publish and str(fb_status).startswith("http"):
            record_posted_item(
                title=post.title,
                mode=mode,
                source_url=post.source_url,
                fb_result=fb_status,
                history_path=history_path,
            )
            notify_telegram_status(post.title, mode, fb_status)

        return {
            "title": post.title,
            "mode": mode,
            "output_path": str(final_out),
            "size": str(final_out.stat().st_size),
            "duration": duration_str,
            "facebook": fb_status,
        }


def run_comment_responder_pipeline(
    *,
    replied_path: Path | None = None,
    dry_run: bool = False,
) -> dict[str, object]:
    return process_pending_facebook_comments(replied_path=replied_path, dry_run=dry_run)
