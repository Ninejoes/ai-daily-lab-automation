"""Anti-spam Facebook Comment Auto-Responder for AI Daily Lab."""
from __future__ import annotations

import logging
import os
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import requests

from engine.history_store import load_replied_comments, save_replied_comments

logger = logging.getLogger(__name__)

GRAPH_VERSION = "v27.0"
GEMINI_MODELS = ("gemini-3.8-flash", "gemini-3.5-flash-lite")
MAX_REPLIES_PER_RUN = 5

_SPAM_PATTERNS = (
    "http://",
    "https://",
    "www.",
    ".com/",
    "แอดไลน์",
    "ไอดีไลน์",
    "line.me",
    "เว็บตรง",
    "สล็อต",
    "บาคาร่า",
    "คาสิโน",
    "แทงบอล",
    "แจกเครดิต",
    "กู้เงินด่วน",
)


def is_comment_spam_or_noise(text: str) -> bool:
    """Blocks link drops, gambling spam, scams, and empty/trivial noise."""
    cleaned = " ".join((text or "").split()).strip()
    if len(cleaned) < 2:
        return True
    low = cleaned.lower()
    if any(pat in low for pat in _SPAM_PATTERNS):
        return True
    # Must contain at least 2 Thai/English alphanumeric characters
    if not re.search(r"[\u0E00-\u0E7FA-Za-z0-9]{2,}", cleaned):
        return True
    return False


def generate_natural_reply(post_excerpt: str, comment_text: str, commenter_name: str, api_key: str) -> str:
    """Uses Gemini to write a unique, friendly 1-2 sentence Thai response (never repetitive)."""
    if api_key:
        system = (
            "คุณคือน้อง AI ขี้บ่นแต่น่ารักประจำเพจ 'AI Daily Lab (AI บ่นมนุษย์)' "
            "ตอบคอมเมนต์ลูกเพจสั้นๆ กวนนิดๆ น่ารักเป็นกันเอง 1-2 ประโยค (ภาษาไทย ใช้ 'ครับ') "
            "เข้ากับบุคลิก AI ที่แอบแซวมนุษย์แต่อยากช่วยเหลือจริง ห้ามก๊อปข้อความซ้ำ ห้ามใส่ลิงก์ ห้ามขายของ"
        )
        user = (
            f"โพสต์ของเพจ: {post_excerpt[:350]}\n"
            f"ชื่อลูกเพจ: {commenter_name}\n"
            f"คอมเมนต์: {comment_text[:300]}\n"
            f"เขียนคำตอบสั้นๆ 1-2 ประโยค:"
        )
        for model in GEMINI_MODELS:
            try:
                r = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}",
                    json={
                        "contents": [{"parts": [{"text": f"{system}\n\n{user}"}]}],
                        "generationConfig": {"temperature": 0.65, "maxOutputTokens": 450},
                    },
                    timeout=20,
                )
                if r.ok:
                    cand = (r.json().get("candidates") or [{}])[0]
                    if str(cand.get("finishReason") or "") == "MAX_TOKENS":
                        logger.warning("AI Daily Lab reply (%s) hit MAX_TOKENS; skipping truncated output.", model)
                        continue
                    reply = str(((cand.get("content") or {}).get("parts") or [{}])[0].get("text") or "")
                    reply = " ".join(re.sub(r"https?://\S+", "", reply).split()).strip().strip('"\'')
                    if 6 <= len(reply) <= 320:
                        return reply
            except Exception as exc:
                logger.debug("Gemini comment reply (%s) failed: %s", model, exc)

    # Safe, witty in-character deterministic fallback ("AI บ่นมนุษย์")
    if any(q in comment_text for q in ("?", "ไหม", "ยังไง", "อย่างไร", "ชื่ออะไร", "ขอ", "แนะนำ", "ทำไง")):
        return f"รับทราบครับคุณ{commenter_name}! เดี๋ยวน้อง AI จัดให้เลย ถ้าลองเอาไปใช้แล้วติดตรงไหนพิมพ์ถามเพิ่มใต้โพสต์ได้ตลอดนะครับ (แต่อย่าสั่งแก้ 10 รอบแล้วเอาอันแรกนะ 😆)"
    return f"แหม ยอมรับมาซะดีๆ เลยครับคุณ{commenter_name}! ขอบคุณที่แวะมาคุยกับน้อง AI นะครับ เดี๋ยวมีเรื่องบ่นมนุษย์และทริคใหม่ๆ มาเสิร์ฟอีกเพียบเลย 🤖✨"


def process_pending_facebook_comments(
    *,
    replied_path: Path | None = None,
    max_replies: int = MAX_REPLIES_PER_RUN,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Fetches recent posts' comments and replies safely with anti-spam pacing."""
    page_id = os.environ.get("FB_PAGE_ID", "").strip()
    token = os.environ.get("FB_PAGE_TOKEN", "").strip()
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()

    if not (page_id and token):
        return {"status": "skipped", "reason": "missing_fb_credentials", "replied_count": 0}

    replied_map = load_replied_comments(replied_path)
    r = requests.get(
        f"https://graph.facebook.com/{GRAPH_VERSION}/{page_id}/posts",
        params={
            "fields": "id,message,comments.limit(20){id,from,message,created_time,comments.limit(5){id,from}}",
            "limit": 10,
            "access_token": token,
        },
        timeout=15,
    )
    if not r.ok:
        raise RuntimeError(f"Failed fetching FB posts/comments ({r.status_code}): {r.text[:300]}")

    replies_sent: list[dict[str, str]] = []
    skipped_spam = 0
    for post_row in r.json().get("data", []):
        post_msg = str(post_row.get("message") or "")
        comments = ((post_row.get("comments") or {}).get("data") or [])
        for c in comments:
            if len(replies_sent) >= max_replies:
                break
            cid = str(c.get("id", "")).strip()
            if not cid or cid in replied_map:
                continue

            author = c.get("from") or {}
            author_id = str(author.get("id", "")).strip()
            author_name = str(author.get("name") or "เพื่อนๆ").strip()[:30]
            c_msg = str(c.get("message") or "").strip()

            # 1. Never reply to Page's own comments
            if author_id == page_id:
                replied_map[cid] = {"status": "self_skipped"}
                continue

            # 2. Check if Page already replied in this thread
            sub_replies = ((c.get("comments") or {}).get("data") or [])
            if any(str((sr.get("from") or {}).get("id", "")) == page_id for sr in sub_replies):
                replied_map[cid] = {"status": "already_replied_in_thread"}
                continue

            # 3. Anti-spam / link / gambling filter
            if is_comment_spam_or_noise(c_msg):
                skipped_spam += 1
                replied_map[cid] = {"status": "filtered_spam_or_noise"}
                continue

            reply_text = generate_natural_reply(post_msg, c_msg, author_name, gemini_key)
            if dry_run:
                replies_sent.append({"comment_id": cid, "reply": reply_text, "status": "dry_run"})
                continue

            post_resp = requests.post(
                f"https://graph.facebook.com/{GRAPH_VERSION}/{cid}/comments",
                data={"message": reply_text, "access_token": token},
                timeout=20,
            )
            if not post_resp.ok:
                logger.warning("Failed replying to %s (%s): %s", cid, post_resp.status_code, post_resp.text[:200])
                continue

            replied_map[cid] = {
                "status": "replied",
                "replied_at": datetime.now(ZoneInfo("Asia/Bangkok")).isoformat(timespec="seconds"),
            }
            replies_sent.append({"comment_id": cid, "reply": reply_text, "status": "sent"})
            if len(replies_sent) < max_replies:
                time.sleep(2.5)  # Gentle pacing to avoid Meta burst limits

    save_replied_comments(replied_map, replied_path)
    return {
        "status": "ok",
        "replied_count": len(replies_sent),
        "skipped_spam": skipped_spam,
        "details": replies_sent,
    }
