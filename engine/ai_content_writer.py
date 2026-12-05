"""Thai AI content & Reel script writer for AI Daily Lab (with multi-model Gemini fallback)."""
from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import requests

from engine.ai_news_fetcher import (
    CURATED_PROMPT_PLAYBOOKS,
    RawAINews,
    fetch_latest_ai_news,
)
from engine.history_store import (
    fetch_facebook_recent_titles,
    is_topic_duplicate,
    load_posted_items,
)

logger = logging.getLogger(__name__)

GEMINI_MODELS = ("gemini-2.5-flash", "gemini-2.0-flash", "gemini-3.1-pro-preview")


@dataclass
class AIReelBeat:
    beat_id: str
    tag: str
    headline: str
    bullet: str
    spoken_script: str


@dataclass
class AILabPost:
    title: str
    category: str
    summary: str
    bullets: list[str]
    caption: str
    hashtags: list[str]
    source_name: str
    source_url: str
    image_url: str = ""
    beats: list[AIReelBeat] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


def _call_gemini_json(system_prompt: str, user_prompt: str, api_key: str) -> dict[str, Any] | None:
    if not api_key:
        return None
    for model in GEMINI_MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        try:
            r = requests.post(
                url,
                json={
                    "contents": [{"parts": [{"text": f"{system_prompt}\n\n{user_prompt}"}]}],
                    "generationConfig": {"responseMimeType": "application/json", "temperature": 0.45},
                },
                timeout=45,
            )
            if not r.ok:
                logger.warning("Gemini (%s) HTTP %s", model, r.status_code)
                continue
            raw = r.json()["candidates"][0]["content"]["parts"][0]["text"]
            dec = json.JSONDecoder()
            idx = raw.find("{")
            if idx != -1:
                obj, _ = dec.raw_decode(raw, idx)
                if isinstance(obj, dict):
                    return obj
        except Exception as exc:
            logger.warning("Gemini (%s) failed: %s", model, exc)
    return None


def _build_hashtags(title: str, category: str) -> list[str]:
    base = ["#AIDailyLab", "#ข่าวAI", "#เครื่องมือAI", "#AIทำงานไว"]
    low = f"{title} {category}".lower()
    if any(k in low for k in ("chatgpt", "openai", "gpt")):
        base.append("#ChatGPT")
    if "gemini" in low or "notebooklm" in low:
        base.append("#GeminiAI")
    if "claude" in low:
        base.append("#ClaudeAI")
    if "prompt" in low:
        base.append("#PromptAI")
    if "excel" in low or "automation" in low:
        base.append("#AIAutomation")
    return base[:7]


def _news_to_post(item: RawAINews, api_key: str) -> AILabPost:
    tags = _build_hashtags(item.title, item.category)
    if api_key:
        system = (
            "คุณคือบรรณาธิการเพจ 'AI Daily Lab' แปลและสรุปข่าว/เทรนด์ AI สำหรับคนไทย "
            "ภาษาอ่านง่าย น่าสนใจ ไม่ขายฝัน ไม่มีคำว่าสวัสดี ตอบเป็น JSON เท่านั้น: "
            '{"title":"พาดหัวไทยน่าสนใจไม่เกิน 85 ตัว","summary":"สรุป 2 ประโยคเข้าใจทันที",'
            '"bullets":["ประเด็นสำคัญ 1","ประเด็นสำคัญ 2","เอาไปใช้ทำอะไรได้บ้าง"],'
            '"caption":"แคปชั่น Facebook อ่านเพลิน + ชวนคอมเมนต์แลกเปลี่ยน (ห้ามลิงก์สแปม)",'
            '"beats":[{"beat_id":"hook","tag":"BREAKING AI","headline":"...","bullet":"...","spoken_script":"บทพูด 35-45 คำ"},'
            '{"beat_id":"what","tag":"WHAT CHANGED","headline":"...","bullet":"...","spoken_script":"..."},'
            '{"beat_id":"how","tag":"USE CASE","headline":"...","bullet":"...","spoken_script":"..."},'
            '{"beat_id":"cta","tag":"AI DAILY LAB","headline":"...","bullet":"...","spoken_script":"..."}]}'
        )
        obj = _call_gemini_json(
            system,
            f"ข่าวต้นฉบับ:\nหัวข้อ: {item.title}\nแหล่งข่าว: {item.source_name}\nเนื้อหา: {item.summary}",
            api_key,
        )
        if obj and obj.get("title") and obj.get("beats") and len(obj["beats"]) >= 4:
            beats = [
                AIReelBeat(
                    beat_id=str(b.get("beat_id", f"b{i}")),
                    tag=str(b.get("tag", "AI DAILY LAB"))[:20],
                    headline=str(b.get("headline", ""))[:42],
                    bullet=str(b.get("bullet", ""))[:80],
                    spoken_script=str(b.get("spoken_script", "")),
                )
                for i, b in enumerate(obj["beats"][:4])
            ]
            bullets = [str(x).strip() for x in (obj.get("bullets") or []) if str(x).strip()][:3]
            cap = str(obj.get("caption", "")).strip()
            tag_line = " ".join(tags)
            if "#" not in cap:
                cap = f"{cap}\n\n{tag_line}"
            if all(b.spoken_script.strip() for b in beats):
                return AILabPost(
                    title=str(obj["title"]).strip(),
                    category=item.category,
                    summary=str(obj.get("summary", item.summary)).strip(),
                    bullets=bullets or [item.summary[:85]],
                    caption=cap,
                    hashtags=tags,
                    source_name=item.source_name,
                    source_url=item.link,
                    image_url=str(item.metadata.get("image_url", "")),
                    beats=beats,
                )

    # Deterministic fallback when Gemini key isn't present
    bullets = [
        f"อัปเดตล่าสุดจาก {item.source_name}: {item.title[:70]}",
        item.summary[:85],
        "ติดตามวิธีนำไปประยุกต์ใช้งานจริงได้ในเพจ AI Daily Lab",
    ]
    tag_line = " ".join(tags)
    caption = (
        f"🤖【{item.title}】\n\n"
        f"{item.summary}\n\n"
        f"📌 สิ่งที่น่าจับตา:\n" + "\n".join(f"• {b}" for b in bullets) + "\n\n"
        f"💬 เพื่อนๆ ลองใช้ตัวนี้แล้วหรือยังครับ? คอมเมนต์มาแชร์ผลลัพธ์กันได้เลย!\n"
        f"📰 ที่มา: {item.source_name}\n\n{tag_line}"
    )
    beats = [
        AIReelBeat("hook", "AI UPDATE", item.title[:38], bullets[0][:75], f"อัปเดตสาย AI ที่ต้องรู้วันนี้ครับ! {item.title} เรื่องนี้สำคัญยังไงมาดูกัน"),
        AIReelBeat("what", "KEY DETAIL", "รายละเอียดที่เปลี่ยนไป", bullets[1][:75], f"สรุปใจความสำคัญคือ {item.summary[:160]}"),
        AIReelBeat("how", "PRACTICAL USE", "เอาไปใช้งานยังไงดี?", bullets[2][:75], "สำหรับคนทำงานและสายสร้างคอนเทนต์ สามารถนำเครื่องมือนี้มาช่วยลดเวลาทำงานซ้ำๆ ได้ชัดเจนเลยครับ"),
        AIReelBeat("cta", "AI DAILY LAB", "ติดตามอัปเดตทุกวัน", "คอมเมนต์เครื่องมือที่อยากให้รีวิวต่อได้เลย", "ใครลองใช้แล้วชอบตรงไหน คอมเมนต์คุยกันใต้คลิป และกดติดตาม AI Daily Lab ไว้ได้เลยครับ"),
    ]
    return AILabPost(
        title=item.title,
        category=item.category,
        summary=item.summary,
        bullets=bullets,
        caption=caption,
        hashtags=tags,
        source_name=item.source_name,
        source_url=item.link,
        image_url=str(item.metadata.get("image_url", "")),
        beats=beats,
    )


def _playbook_to_post(pb: dict[str, Any]) -> AILabPost:
    tags = _build_hashtags(pb["title"], pb["category"])
    bullets = list(pb["bullets"])[:3]
    caption = (
        f"⚡【{pb['title']}】\n\n"
        f"{pb['summary']}\n\n"
        f"🛠️ 3 ขั้นตอนเอาไปใช้ได้ทันที:\n" + "\n".join(f"• {b}" for b in bullets) + "\n\n"
        f"💬 อยากได้ Prompt เพิ่มเติมเรื่องไหน พิมพ์บอกไว้ในคอมเมนต์ได้เลย เดี๋ยวแอดมินช่วยตอบให้ครับ!\n\n"
        + " ".join(tags)
    )
    beats = [
        AIReelBeat("hook", pb["category"].upper(), pb["title"][:38], bullets[0][:75], f"รู้ยังครับว่าเราใช้เทคนิคนี้ได้! {pb['title']}"),
        AIReelBeat("step1", "STEP 1", "ตั้งต้นให้ถูกวิธี", bullets[0][:75], bullets[0]),
        AIReelBeat("step2", "STEP 2 & 3", "ต่อยอดใช้งานจริง", bullets[1][:75], f"{bullets[1]} และ {bullets[2]}"),
        AIReelBeat("cta", "AI DAILY LAB", "เซฟโพสต์เก็บไว้ใช้เลย", "คอมเมนต์หัวข้อที่อยากให้สอนต่อ!", "ลองเอาไปปรับใช้กับงานวันนี้ดูนะครับ ติดตรงไหนคอมเมนต์ถามไว้ได้เลยครับ"),
    ]
    return AILabPost(
        title=pb["title"],
        category=pb["category"],
        summary=pb["summary"],
        bullets=bullets,
        caption=caption,
        hashtags=tags,
        source_name="AI Daily Lab Playbook",
        source_url=pb["source_url"],
        image_url="",
        beats=beats,
        metadata={"wiki_query": pb.get("wiki_query", "Artificial_intelligence")},
    )


def select_next_ai_lab_post(
    *,
    slot_mode: str = "morning_news",
    topic_prompt: str | None = None,
    api_key: str = "",
    history_path: Path | None = None,
) -> AILabPost:
    """Selects a strictly non-duplicate AI news or practical playbook post."""
    key = api_key or os.environ.get("GEMINI_API_KEY", "").strip()
    if topic_prompt and topic_prompt.strip():
        custom = RawAINews(
            title=topic_prompt.strip(),
            summary=topic_prompt.strip(),
            link="",
            source_name="AI Daily Lab",
            published_at=datetime.now(ZoneInfo("Asia/Bangkok")).isoformat(),
            category="AI Guide",
        )
        return _news_to_post(custom, key)

    posted_records = load_posted_items(history_path)
    fb_titles = fetch_facebook_recent_titles()

    # 14:00 ICT afternoon slot prefers practical evergreen AI playbooks (guaranteed zero repeat)
    if slot_mode == "afternoon_prompt":
        for pb in CURATED_PROMPT_PLAYBOOKS:
            if not is_topic_duplicate(pb["title"], pb["source_url"], posted_records=posted_records, fb_titles=fb_titles):
                return _playbook_to_post(pb)

    # 09:00 & 20:00 (or fallback if playbooks exhausted) pulls fresh non-duplicate AI news
    news_pool = fetch_latest_ai_news()
    for item in news_pool:
        if not is_topic_duplicate(item.title, item.link, posted_records=posted_records, fb_titles=fb_titles):
            post = _news_to_post(item, key)
            if not is_topic_duplicate(post.title, post.source_url, posted_records=posted_records, fb_titles=fb_titles):
                return post

    # Fallback to any unused playbook before ever cycling
    for pb in CURATED_PROMPT_PLAYBOOKS:
        if not is_topic_duplicate(pb["title"], pb["source_url"], posted_records=posted_records, fb_titles=fb_titles):
            return _playbook_to_post(pb)

    day_idx = datetime.now(ZoneInfo("Asia/Bangkok")).timetuple().tm_yday
    return _playbook_to_post(CURATED_PROMPT_PLAYBOOKS[day_idx % len(CURATED_PROMPT_PLAYBOOKS)])
