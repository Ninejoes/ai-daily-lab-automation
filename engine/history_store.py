"""Git-backed posted topic & replied comment ledgers + live Facebook Page dedup."""
from __future__ import annotations

import json
import logging
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import requests

logger = logging.getLogger(__name__)

GRAPH_VERSION = "v27.0"
REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_POSTED_PATH = REPO_ROOT / "history" / "posted_items.json"
DEFAULT_REPLIED_PATH = REPO_ROOT / "history" / "replied_comments.json"

_FILLER_TOKENS = frozenset({
    "ai",
    "daily",
    "lab",
    "ใหม่",
    "ล่าสุด",
    "อัปเดต",
    "สรุป",
    "วิธีใช้",
    "เทคนิค",
    "เครื่องมือ",
    "ทำงาน",
    "prompt",
    "คืออะไร",
    "ของ",
    "ที่",
    "และ",
    "สำหรับ",
    "with",
    "for",
    "the",
    "new",
    "update",
    "how",
    "to",
})


def _meaningful_tokens(text: str) -> set[str]:
    raw = re.findall(r"[\u0E00-\u0E7FA-Za-z0-9]{2,}", (text or "").lower())
    return {t for t in raw if t not in _FILLER_TOKENS}


def _normalize_url(url: str) -> str:
    return re.sub(r"[?#].*$", "", (url or "").strip().lower()).rstrip("/")


def load_posted_items(history_path: Path | None = None) -> list[dict[str, Any]]:
    path = history_path or DEFAULT_POSTED_PATH
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        rows = data.get("posted") if isinstance(data, dict) else data
        if isinstance(rows, list):
            return [dict(r) for r in rows if isinstance(r, dict) and r.get("title")]
    except Exception as exc:
        logger.warning("Failed reading posted history %s: %s", path, exc)
    return []


def fetch_facebook_recent_titles() -> list[str]:
    """Queries live Facebook Page posts and reels to prevent cross-session repeats."""
    page_id = os.environ.get("FB_PAGE_ID", "").strip()
    token = os.environ.get("FB_PAGE_TOKEN", "").strip()
    if not (page_id and token):
        return []

    titles: list[str] = []
    for edge, fields in (("posts", "message"), ("video_reels", "title,description")):
        try:
            r = requests.get(
                f"https://graph.facebook.com/{GRAPH_VERSION}/{page_id}/{edge}",
                params={"fields": fields, "limit": 30, "access_token": token},
                timeout=10,
            )
            if not r.ok:
                continue
            for row in r.json().get("data", []):
                for f in fields.split(","):
                    val = row.get(f)
                    if val:
                        first_line = str(val).splitlines()[0].strip()
                        if first_line:
                            titles.append(first_line)
        except Exception as exc:
            logger.debug("FB live dedup check (%s) skipped: %s", edge, exc)
    return titles


def is_topic_duplicate(
    candidate_title: str,
    candidate_url: str = "",
    *,
    posted_records: list[dict[str, Any]] | None = None,
    fb_titles: list[str] | None = None,
) -> bool:
    """Returns True if topic URL, normalized title, or semantic token overlap matches prior posts."""
    cand_norm = re.sub(r"[^\u0E00-\u0E7Fa-z0-9]+", "", (candidate_title or "").lower())
    cand_url_norm = _normalize_url(candidate_url)
    cand_tokens = _meaningful_tokens(candidate_title)

    for rec in posted_records or []:
        prev_url = _normalize_url(str(rec.get("source_url", "")))
        if cand_url_norm and prev_url and cand_url_norm == prev_url and not cand_url_norm.startswith("evergreen://"):
            return True

    all_prev_titles = [str(r.get("title", "")) for r in (posted_records or []) if r.get("title")] + list(fb_titles or [])
    for prev in all_prev_titles:
        prev_norm = re.sub(r"[^\u0E00-\u0E7Fa-z0-9]+", "", prev.lower())
        if not prev_norm or not cand_norm:
            continue
        if cand_norm == prev_norm or cand_norm[:28] == prev_norm[:28]:
            return True
        if len(cand_norm) >= 14 and (cand_norm in prev_norm or prev_norm in cand_norm):
            return True
        prev_tokens = _meaningful_tokens(prev)
        if cand_tokens and prev_tokens:
            overlap = cand_tokens & prev_tokens
            ratio = len(overlap) / max(1, min(len(cand_tokens), len(prev_tokens)))
            if ratio >= 0.55 or len(overlap) >= 3:
                return True
    return False


def record_posted_item(
    *,
    title: str,
    mode: str,
    source_url: str = "",
    fb_result: str = "",
    history_path: Path | None = None,
) -> Path:
    path = history_path or DEFAULT_POSTED_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    records = load_posted_items(path)

    entry = {
        "title": title.strip(),
        "mode": mode,
        "source_url": source_url.strip(),
        "facebook": fb_result,
        "published_at": datetime.now(ZoneInfo("Asia/Bangkok")).isoformat(timespec="seconds"),
    }
    norm_new = re.sub(r"\s+", " ", entry["title"].lower())
    filtered = [r for r in records if re.sub(r"\s+", " ", str(r.get("title", "")).lower()) != norm_new]
    filtered.append(entry)
    path.write_text(json.dumps({"posted": filtered[-300:]}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def load_replied_comments(replied_path: Path | None = None) -> dict[str, Any]:
    path = replied_path or DEFAULT_REPLIED_PATH
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("replied"), dict):
            return dict(data["replied"])
    except Exception as exc:
        logger.warning("Failed reading replied comments ledger %s: %s", path, exc)
    return {}


def save_replied_comments(replied_map: dict[str, Any], replied_path: Path | None = None) -> Path:
    path = replied_path or DEFAULT_REPLIED_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    # Keep latest 1000 comment IDs cleanly bounded
    items = list(replied_map.items())[-1000:]
    path.write_text(json.dumps({"replied": dict(items)}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path
