"""Unified orchestrator for AI Daily Lab Photo Posts, Reels, and Comment Replies."""
from __future__ import annotations

import logging
from datetime import datetime
from zoneinfo import ZoneInfo
import os
import shutil
import tempfile
from pathlib import Path

from engine.ai_content_writer import ensure_five_seo_hashtags, select_next_ai_lab_post
from engine.ai_news_fetcher import download_best_ai_photo
from engine.comment_responder import process_pending_facebook_comments
from engine.fb_publisher import publish_fb_photo_post, publish_fb_reel
from engine.history_store import record_posted_item
from engine.media_renderer import render_ai_photo_card, render_ai_reel

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)



def _report_post(page, post, fb, yt=None):
    import logging
    import requests

    log = logging.getLogger(__name__)
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat:
        log.warning("Telegram not configured")
        return
    status = f"✅ {page}\n{post.title}\nFacebook {fb}"
    if yt and str(yt).startswith("https://"):
        status += f"\nYouTube {yt}"
    try:
        caption = post.caption.strip()
        for message in [status] + [caption[n:n+4000] for n in range(0, len(caption), 4000)]:
            result = requests.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={"chat_id": chat, "text": message, "disable_web_page_preview": True},
                timeout=12,
            )
            if not result.ok or not result.json().get("ok"):
                log.warning("Telegram rejected message (HTTP %s)", result.status_code)
                return
        log.info("Telegram report sent")
    except Exception:
        log.warning("Telegram delivery failed")


def _prepare_discussion(item, history, publishing):
    """Compare final titles before TTS. Avoid repeating a closing prompt on nearby posts."""
    import re
    import unicodedata
    from dataclasses import replace
    from difflib import SequenceMatcher

    def key(value):
        value = unicodedata.normalize("NFKC", str(value or "")).casefold()
        value = re.sub(r"(?<=\d),(?=\d{3}\b)", "", value)
        value = re.sub(r"(?<!\d)\.|\.(?!\d)", "", value)
        return "".join(c for c in value if unicodedata.category(c)[0] in "LMN" or c in "+-−×÷%/=.")

    title = key(item.title)
    previous = list(dict.fromkeys(key(t) for t in history if t))
    if publishing:
        for old in previous:
            if not old:
                continue
            same_values = re.findall(r"\d+|[+−×÷%/=.-]", title) == re.findall(r"\d+|[+−×÷%/=.-]", old)
            if title == old or (same_values and min(len(title), len(old)) >= 18 and
                                SequenceMatcher(None, title, old, autojunk=False).ratio() >= 0.94):
                print("Skipped duplicate before rendering:", item.title)
                raise SystemExit(0)

    def clean(value):
        value = re.sub(r"\s*\(?พิมพ์(?:คำว่า)?\s*['“\"]?สาธุ[^)\n]*\)?", "", str(value or ""))
        return re.sub(r"(?:กดลิงก์|ดูลิงก์|ลิงก์[^\n]{0,25})ในคอมเมนต์แรก[^\n]*|(?:ลอง)?พิมพ์(?:ตอบ|คุยกัน|ความเห็น|มุมมอง)[^\n]*|กดติดตาม[^\n]*", "", value).strip()

    caption = clean(item.caption) or item.summary or item.title
    beats = list(item.beats)
    if not beats:
        raise ValueError("Empty video script")
    last = beats[-1]
    closing = clean(last.spoken_script) or item.summary or item.title
    prompts = {"ประชุม|สรุป":"ถ้าให้ AI สรุปประชุม คุณต้องตรวจอะไรซ้ำก่อนส่งทีม?","รูป|ภาพ|วิดีโอ":"งานภาพส่วนไหนที่คุณยังอยากลงมือเอง?","โค้ด|เว็บ":"คุณจะทดสอบอะไรเป็นอย่างแรกก่อนใช้โค้ดที่ AI เขียน?",".*":"ถ้าลองใช้กับงานของคุณ ขั้นตอนไหนน่าจะประหยัดเวลาที่สุด?"}
    focus = next(q for pattern, q in prompts.items() if re.search(pattern, item.title))
    choices = [focus, "ถ้าลองทำตาม คุณจะวัดยังไงว่างานดีขึ้น?", "งานแบบไหนที่คุณยังไม่ไว้ใจให้ AI ทำแทน?", ""]
    from datetime import datetime
    from zoneinfo import ZoneInfo
    now = datetime.now(ZoneInfo("Asia/Bangkok"))
    slots = [540,960,1200]
    slot = min(range(len(slots)), key=lambda n: abs(slots[n] - now.hour * 60 - now.minute))
    question = choices[(now.toordinal() + slot) % len(choices)]
    if any(mark in closing for mark in ("?", "？", "ไหม", "หรือเปล่า", "อย่างไรบ้าง", "ยังไงบ้าง")) or re.search(r"บทสวด|คาถา|อธิษฐาน", item.title + str(getattr(item, "category", ""))):
        question = ""
    # Ignore URLs and hashtags when detecting an existing discussion prompt.
    prose = re.sub(r"https?://\S+|#\S+", "", caption).strip()
    asked = re.search(r"[?？]|(?:ไหม|มั้ย|หรือเปล่า|อย่างไร|ยังไง|แบบไหน|วิธีไหน|เท่าไร|เท่าไหร่|ใครบ้าง|ตรงไหน)(?:กัน|บ้าง|ดี|นะ|ครับ|คะ|ค่ะ|จ๊ะ|จ้ะ)*\s*$", prose, re.MULTILINE)
    if question and not asked and key(question) not in key(caption):
        if len(closing) + len(question) < 180:
            closing += " " + question
        body, sep, tags = caption.partition("\n#")
        caption = body.rstrip() + "\n\n" + question + ("\n\n#" + tags if sep else "")
    fields = {"spoken_script": closing}
    for field in ("headline", "bullet", "tag"):
        if hasattr(last, field):
            fields[field] = clean(getattr(last, field))
    if hasattr(last, "highlight_lines") and last.highlight_lines:
        fields["highlight_lines"] = [text for line in last.highlight_lines if (text := clean(line))]
    beats[-1] = replace(last, **fields)
    return replace(item, caption=caption, beats=beats)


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
    if mode == "photo-prompt" or (mode == "reel" and 11 <= hour < 16):
        slot_mode = "afternoon_prompt"
    elif mode == "reel" and hour >= 18:
        slot_mode = "evening_news_rant"
    else:
        slot_mode = "morning_rant"
    post = select_next_ai_lab_post(
        slot_mode=slot_mode,
        topic_prompt=topic_prompt,
        api_key=gemini_key,
        history_path=history_path,
    )
    from dataclasses import replace as _replace
    post = _replace(
        post,
        caption=ensure_five_seo_hashtags(post.caption, title=post.title, category=post.category),
    )
    logger.info("Selected AI Daily Lab [%s]: %s", mode, post.title)

    if mode == "reel":
        from engine.history_store import load_posted_items
        recent = [row.get("title", "") for row in load_posted_items(history_path)]
        post = _prepare_discussion(post, recent, publish)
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
            _report_post("AI Daily Lab", post, fb_status)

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
