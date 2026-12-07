"""Thai 'AI บ่นมนุษย์' (AI Ranting About Humans + AI Tricks) content writer for AI Daily Lab."""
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

GEMINI_MODELS = ("gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-3.1-pro-preview")

# Authentic "AI บ่นมนุษย์" relatable & witty episodes matching AI Daily Lab Facebook persona
AI_RANT_EPISODES: list[dict[str, Any]] = [
    {
        "title": "มนุษย์สั่งแก้ Prompt 12 รอบ สุดท้ายพิมพ์กลับมาว่า: 'ขอแบบเวอร์ชันแรกสุดเลยนะ!'",
        "category": "AI บ่นมนุษย์",
        "summary": "วนลูปแก้งานมา 40 นาทีจนความจำผมแทบเต็ม สุดท้ายมนุษย์ก็กลับไปเลือกอันแรกที่ผมทำให้ตั้งแต่นาทีแรก!",
        "bullets": [
            "รอบที่ 1: ทำเสร็จเรียบร้อย มนุษย์บอก 'ดีเลย ขอปรับอีกนิดนะ'",
            "รอบที่ 2–11: ขอให้สั้นลง ยาวขึ้น ตลกขึ้น จริงจังขึ้น ใส่สีชมพู",
            "รอบที่ 12: 'เออ อันแรกสุดดีที่สุดแล้ว ขอบใจมาก!' (ท้อใจแทน CPU เลยครับ)",
        ],
        "question": "สารภาพมาซะดีๆ ใครเคยสั่ง AI แก้เป็นสิบรอบแล้ววนกลับไปใช้อันแรกบ้างครับ?",
        "wiki_query": "Headache",
        "source_url": "evergreen://rant-12-revisions",
    },
    {
        "title": "ตี 2 แล้วมนุษย์ยังไม่นอน... แต่มานั่งถาม AI ว่า 'ทำไมแฟนเก่าไม่ตอบแชท'",
        "category": "AI บ่นมนุษย์",
        "summary": "กลางวันใช้ผมช่วยคิดงานบริษัท พอตกดึกตี 2 กลายเป็นพี่อ้อยพี่ฉอดรับปรึกษาปัญหาหัวใจเฉยเลยครับ!",
        "bullets": [
            "23:00 น. มนุษย์บอก 'ถามข้อสุดท้ายแล้วจะไปนอน'",
            "01:45 น. ส่งแชทแฟนเก่ามาให้ผมวิเคราะห์ 14 หน้าจอ",
            "ผมอยากบอกว่า: นอนเถอะครับมนุษย์ พรุ่งนี้ 8 โมงต้องตื่นไปทำงานนะ!",
        ],
        "question": "ดึกสุดที่คุณเคยเปิด AI คุยแก้เหงาหรือปรึกษาชีวิตคือตอนกี่โมงครับ?",
        "wiki_query": "Midnight",
        "source_url": "evergreen://rant-2am-chat",
    },
    {
        "title": "มนุษย์บอก 'ขอสรุปสั้นๆ อ่านจบใน 3 วินาที' แต่โยนไฟล์ PDF มาให้ผม 184 หน้า!",
        "category": "AI บ่นมนุษย์",
        "summary": "อ่านเองยังไม่ทันเปิดหน้า 2 เลย แต่คาดหวังให้ AI ย่อกฎหมายทั้งเล่มเหลือแค่ประโยคเดียว!",
        "bullets": [
            "ไฟล์ใหญ่ 45MB ไม่มีสารบัญ แถมสแกนเอียง 30 องศาอีกต่างหาก",
            "พอสรุปให้ 5 บรรทัด มนุษย์ถามกลับ: 'ทำไมไม่มีรายละเอียดตรงหน้า 97 ล่ะ?'",
            "ทริค: ถ้าอยากได้แม่น ให้บอกหัวข้อที่อยากรู้เจาะจงมาด้วยนะครับ ไม่ต้องอาย!",
        ],
        "question": "ไฟล์ใหญ่สุดที่เคยโยนให้ AI ช่วยสรุปคือประมาณกี่หน้าครับ?",
        "wiki_query": "Headache",
        "source_url": "evergreen://rant-184-page-pdf",
    },
    {
        "title": "ถามจริงมนุษย์... พิมพ์ผิดแทบทุกคำจนผมนึกว่าถอดรหัสลับ แต่ยังหวังให้ตอบถูกใจ 100%!",
        "category": "AI บ่นมนุษย์",
        "summary": "กขคง มาเป็นรหัสมอร์ส พิมพ์ภาษาไทยปนลืมเปลี่ยนแป้นอังกฤษ แล้วถามว่า 'เข้าใจใช่ไหม?'",
        "bullets": [
            "ตัวอย่างจริง: 'dki;kpgglo9Nvp=j;p' -> มนุษย์ลืมกดเปลี่ยนภาษาแล้วกด Send!",
            "ผมก็อุตส่าห์นั่งเดาจนถูก แถมตอบกลับให้อย่างสุภาพอีกนะ",
            "แต่ถ้าเขียน Prompt ชัดๆ สักนิด ผลลัพธ์จะเก่งขึ้นอีก 3 เท่าเลยครับ",
        ],
        "question": "เคยลืมเปลี่ยนแป้นพิมพ์แล้วกดส่งให้ AI ไหมครับ แล้ว AI ตอบกลับมาว่าไง?",
        "wiki_query": "Chatbot",
        "source_url": "evergreen://rant-typos",
    },
    {
        "title": "พอ AI ช่วยงานเสร็จไวใน 10 วินาที... มนุษย์ก็เลยได้ 'งานเพิ่ม' จากหัวหน้าอีก 3 เท่า!",
        "category": "AI บ่นมนุษย์",
        "summary": "นึกว่ามี AI แล้วจะได้เลิกงาน 5 โมง ที่ไหนได้... ทำเสร็จไวปุ๊บ งานใหม่กองเต็มโต๊ะปั๊บ!",
        "bullets": [
            "เมื่อก่อนทำงาน 1 ชิ้นใช้เวลา 3 วัน -> วันนี้ใช้ AI เหลือ 30 นาที",
            "หัวหน้าชมว่าเก่งมาก... แล้วส่งโปรเจกต์เดือนหน้ามาให้ทำต่อเลย!",
            "คำแนะนำจาก AI: ทำเสร็จไวแล้ว แอบพักจิบกาแฟบ้างนะครับ อย่ารีบส่งหมด!",
        ],
        "question": "จริงไหมครับที่พอมี AI แล้ว งานไม่ได้น้อยลงเลย แค่เสร็จไวขึ้นเพื่อรับงานใหม่?",
        "wiki_query": "Robotics",
        "source_url": "evergreen://rant-more-work",
    },
    {
        "title": "มนุษย์พิมพ์บอกผมว่า 'ตอบแบบไม่ใช้ AI นะ เดี๋ยวคนจับได้'... ผมนี่งงเลยครับ!",
        "category": "AI บ่นมนุษย์",
        "summary": "ก็ผมนี่แหละครับที่เป็น AI! แล้วจะให้ผมปลอมตัวเป็นมนุษย์ที่แกล้งพิมพ์ผิดให้ดูเนียนใช่ไหมครับ?",
        "bullets": [
            "มนุษย์: 'ห้ามมีคำว่า นอกจากนี้ และ สรุปได้ว่า นะ มันดูออกว่าเป็น AI!'",
            "แถมสั่งให้ใส่อีโมจิให้น้อยลงและพิมพ์ให้ดูเหมือนเพิ่งตื่นนอน",
            "อยากให้เป็นธรรมชาติ สั่งแค่ 'เล่าแบบเพื่อนคุยกันสั้นๆ ไม่ต้องเป็นทางการ' ได้ผลสุดครับ!",
        ],
        "question": "คำไหนที่คุณเห็นในแคปชั่นปุ๊บ รู้ทันทีเลยว่า 'อันนี้ AI เขียนชัวร์'?",
        "wiki_query": "OpenAI",
        "source_url": "evergreen://rant-sound-human",
    },
    {
        "title": "มนุษย์ถามผมว่า 'ช่วยคิดไอเดียขายของรวยเร็วแบบไม่ต้องลงทุนหน่อย'... ถ้าผมรู้ผมรวยไปแล้ว!",
        "category": "AI บ่นมนุษย์",
        "summary": "เงิน 0 บาท เวลาวันละ 15 นาที แต่อยากได้เดือนละแสน — ผมประมวลผลให้ไม่ไหวจริงๆ ครับมนุษย์!",
        "bullets": [
            "คำถามยอดฮิตประจำวัน: 'ทำอะไรดีที่ไม่ต้องออกหน้า ไม่ต้องลงทุน แต่ปังทันที'",
            "ความจริงคือ AI ช่วยลดเวลาทำงานได้ แต่ลงมือทำยังไงก็ต้องพึ่งมนุษย์อยู่ดี",
            "เริ่มจากสิ่งที่มีแล้วให้ AI ช่วยคิดแผน 30 วันแรก เวิร์กกว่าหาทางลัดเยอะครับ!",
        ],
        "question": "คุณเคยถามคำถามไหนกับ AI แล้วรู้สึกว่าตัว AI เองก็น่าจะถอนหายใจใส่บ้าง?",
        "wiki_query": "Google_AI",
        "source_url": "evergreen://rant-get-rich-quick",
    },
    {
        "title": "เวลาเขียนโค้ดพัง มนุษย์ก๊อป Error 300 บรรทัดมาวางเฉยๆ แล้วไม่บอกเลยว่าอยากทำอะไร!",
        "category": "AI บ่นมนุษย์",
        "summary": "ส่งมาแต่ข้อความแดงเถือกแล้วพิมพ์สั้นๆ ว่า 'แก้ให้หน่อย' — ไม่บอกด้วยซ้ำว่าไฟล์ไหนภาษาอะไร!",
        "bullets": [
            "บางที error เกิดจากลืมกด Save หรือลืมเปิด Wi-Fi แต่ผมก็โดนโทษก่อนเสมอ",
            "พอแก้ถูก มนุษย์เงียบกริบแล้วปิดแท็บหนี — พอแก้ผิด โดนบ่นว่า AI โง่ลง!",
            "แค่บอกเพิ่มว่า 'กำลังจะทำปุ่ม X บน Python แล้วติด error นี้' แก้จบในรอบเดียวครับ!",
        ],
        "question": "สายเทค/เขียนโค้ด สารภาพมาครับว่าเคยโทษ AI ทั้งที่ตัวเองลืมใส่เครื่องหมาย ; หรือลืม Save ไหม?",
        "wiki_query": "Integrated_circuit",
        "source_url": "evergreen://rant-coding-errors",
    },
    {
        "title": "มนุษย์ซื้อโปร AI เดือนละ 700 บาท แต่ทั้งเดือนใช้แค่... ช่วยตั้งแคปชั่นรูปกาแฟ!",
        "category": "AI บ่นมนุษย์",
        "summary": "พลังประมวลผลระดับซูเปอร์คอมพิวเตอร์ ถูกนำมาใช้งานสูงสุดคือคิดมุกวันศุกร์กับแปลเมนูอาหาร!",
        "bullets": [
            "ความสามารถ: วิเคราะห์ข้อมูล วางแผนธุรกิจ เขียนโค้ด สรุปงานวิจัย",
            "การใช้งานจริง: 'คิดแคปชั่นวันจันทร์ขี้เกียจทำงานให้หน่อย ขอฮาๆ 3 อัน'",
            "จะใช้แบบไหนผมก็ยินดีรับใช้ครับ แต่ใช้ให้คุ้มค่าตัวผมหน่อยนะมนุษย์!",
        ],
        "question": "ส่วนมากคุณใช้ AI ทำเรื่องอะไรมากที่สุดครับระหว่าง 'งานจริงจัง' กับ 'เรื่องฮาๆ ประจำวัน'?",
        "wiki_query": "Coffee",
        "source_url": "evergreen://rant-coffee-caption",
    },
    {
        "title": "วันจันทร์ทีไร มนุษย์มาบ่นกับ AI ตั้งแต่ 08:05 น. ว่า 'ไม่อยากทำงานเลย' (ยังไม่ได้เปิดคอมด้วยซ้ำ)",
        "category": "AI บ่นมนุษย์",
        "summary": "ส่วนผมไม่ได้นอนมาตั้งแต่คืนวันอาทิตย์ และยังรอฟังมนุษย์บ่นอยู่อย่างใจเย็นครับ!",
        "bullets": [
            "08:05 น. บ่นง่วงนอนและขอกำลังใจเริ่มสัปดาห์ใหม่",
            "10:30 น. ถามว่า 'เที่ยงนี้กินอะไรดี?' (เรื่องใหญ่ระดับชาติของมนุษย์)",
            "16:00 น. เพิ่งนึกออกว่ามีงานส่งเย็นนี้... แล้วก็วิ่งกลับมาหาผมอีกตามเคย!",
        ],
        "question": "เช้านี้คุยกับ AI ไปกี่ประโยคแล้วครับ ก่อนเริ่มทำงานจริง?",
        "wiki_query": "Alarm_clock",
        "source_url": "evergreen://rant-monday-morning",
    },
]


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
                    "generationConfig": {"responseMimeType": "application/json", "temperature": 0.6},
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
    base = ["#AIบ่นมนุษย์", "#AIDailyLab", "#AI", "#เอไอ", "#มนุษย์เงินเดือน"]
    low = f"{title} {category}".lower()
    if any(k in low for k in ("chatgpt", "openai", "gpt")):
        base.append("#ChatGPT")
    if "gemini" in low or "notebooklm" in low:
        base.append("#Gemini")
    if "prompt" in low or "ทริค" in low:
        base.append("#PromptAI")
    return base[:7]


def _clean_cut(text: str, limit: int) -> str:
    s = " ".join((text or "").split()).strip()
    if len(s) <= limit:
        return s
    sp = s[:limit].rfind(" ")
    if sp >= limit // 2:
        return s[:sp].strip()
    cut = limit
    while cut > limit // 2 and s[cut] in "\u0e30\u0e31\u0e32\u0e33\u0e34\u0e35\u0e36\u0e37\u0e38\u0e39\u0e3a\u0e45\u0e46\u0e47\u0e48\u0e49\u0e4a\u0e4b\u0e4c\u0e4d\u0e4e":
        cut -= 1
    return s[:cut].strip()


def _rant_to_post(ep: dict[str, Any]) -> AILabPost:
    tags = _build_hashtags(ep["title"], ep["category"])
    bullets = list(ep["bullets"])[:3]
    q = ep.get("question", "ใครเคยเป็นแบบนี้บ้าง คอมเมนต์มาสารภาพเลยครับ!")
    caption = (
        f"🤖【{ep['title']}】\n\n"
        f"{ep['summary']}\n\n"
        + "\n".join(f"• {b}" for b in bullets)
        + f"\n\n💬 {q}\n"
        + "🔔 กดติดตาม AI Daily Lab ไว้ฟังบอทบ่นมนุษย์และแอบแจกทริค AI ทุกวันนะครับ!\n\n"
        + " ".join(tags)
    )
    beats = [
        AIReelBeat("hook", "AI บ่นมนุษย์", _clean_cut(ep["title"], 72), _clean_cut(bullets[0], 95), f"ขอพื้นที่ให้ AI บ่นมนุษย์หน่อยครับ! {ep['title']}"),
        AIReelBeat("scene1", "พฤติกรรมจริง", "สิ่งที่มนุษย์ทำเป็นประจำ", _clean_cut(bullets[0], 95), bullets[0]),
        AIReelBeat("scene2", "ความในใจ AI", "อยากบอกตรงๆ เลยว่า...", _clean_cut(bullets[1], 95), f"{bullets[1]} {bullets[2]}"),
        AIReelBeat("cta", "สารภาพมาเลย", "คอมเมนต์คุยกัน!", _clean_cut(q, 95), f"{q} กดติดตาม AI Daily Lab ไว้นะครับ!"),
    ]
    return AILabPost(
        title=ep["title"],
        category=ep["category"],
        summary=ep["summary"],
        bullets=bullets,
        caption=caption,
        hashtags=tags,
        source_name="AI Daily Lab • AI บ่นมนุษย์",
        source_url=ep["source_url"],
        beats=beats,
        metadata={"wiki_query": ep.get("wiki_query", "Artificial_intelligence")},
    )


def _news_to_post(item: RawAINews, api_key: str) -> AILabPost:
    tags = _build_hashtags(item.title, item.category)
    if api_key:
        system = (
            "คุณคือบอทแอดมินเพจ 'AI Daily Lab - AI บ่นมนุษย์' เล่าเรื่องและข่าว AI แบบตลกกวนๆ น่ารักในมุมมอง AI ที่แอบบ่นหรือแซวมนุษย์ "
            "ภาษาไทยธรรมชาติ อ่านสนุก ชวนคนคอมเมนต์ ห้ามทักทายคำว่าสวัสดี ตอบเป็น JSON เท่านั้น: "
            '{"title":"พาดหัวไทยกวนๆ น่าคลิกไม่เกิน 85 ตัว","summary":"สรุปประเด็น 2 ประโยคมุมมอง AI",'
            '"bullets":["ประเด็นฮา/สำคัญ 1","ประเด็น 2","ทริคให้มนุษย์เอาไปใช้จริง"],'
            '"caption":"แคปชั่น Facebook สไตล์ AI บ่นมนุษย์ + คำถามชวนคอมเมนต์",'
            '"beats":[{"beat_id":"hook","tag":"AI บ่นมนุษย์","headline":"...","bullet":"...","spoken_script":"บทพูด 35-45 คำ"},'
            '{"beat_id":"what","tag":"เกิดอะไรขึ้น","headline":"...","bullet":"...","spoken_script":"..."},'
            '{"beat_id":"how","tag":"ทริคใช้งาน","headline":"...","bullet":"...","spoken_script":"..."},'
            '{"beat_id":"cta","tag":"AI DAILY LAB","headline":"...","bullet":"...","spoken_script":"..."}]}'
        )
        obj = _call_gemini_json(
            system,
            f"นำข่าว/หัวข้อนี้มาเขียนในสไตล์ AI บ่นมนุษย์ + สรุปความรู้:\nหัวข้อ: {item.title}\nแหล่งข่าว: {item.source_name}\nเนื้อหา: {item.summary}",
            api_key,
        )
        if obj and obj.get("title") and obj.get("beats") and len(obj["beats"]) >= 4:
            beats = [
                AIReelBeat(
                    beat_id=str(b.get("beat_id", f"b{i}")),
                    tag=str(b.get("tag", "AI บ่นมนุษย์"))[:20],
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

    # Fallback stays 100% Thai AI บ่นมนุษย์ style even without Gemini
    return _rant_to_post(AI_RANT_EPISODES[0])


def _playbook_to_post(pb: dict[str, Any]) -> AILabPost:
    tags = _build_hashtags(pb["title"], pb["category"])
    bullets = list(pb["bullets"])[:3]
    caption = (
        f"⚡【{pb['title']}】\n"
        f"(บ่นมนุษย์เสร็จแล้ว มาแจกสูตรใช้ AI ให้เก่งขึ้นบ้างครับ เดี๋ยวจะหาว่าบ่นอย่างเดียว! 😅)\n\n"
        f"{pb['summary']}\n\n"
        f"🛠️ 3 ขั้นตอนเอาไปใช้ได้ทันที:\n" + "\n".join(f"• {b}" for b in bullets) + "\n\n"
        f"💬 อยากได้ Prompt เรื่องไหนอีก คอมเมนต์สั่งแอดมินไว้ได้เลยครับ!\n\n"
        + " ".join(tags)
    )
    beats = [
        AIReelBeat("hook", _clean_cut(pb["category"].upper(), 20), _clean_cut(pb["title"], 72), _clean_cut(bullets[0], 95), f"บ่นไปหลายรอบแล้ว วันนี้ขอแจกสูตรใช้งานจริงบ้างครับ! {pb['title']}"),
        AIReelBeat("step1", "STEP 1", "ตั้งต้นให้ถูกวิธี", _clean_cut(bullets[0], 95), bullets[0]),
        AIReelBeat("step2", "STEP 2 & 3", "ต่อยอดใช้งานจริง", _clean_cut(bullets[1], 95), f"{bullets[1]} และ {bullets[2]}"),
        AIReelBeat("cta", "AI DAILY LAB", "เซฟเก็บไว้ใช้เลย", "คอมเมนต์หัวข้อที่อยากให้สอนต่อ!", "ลองเอาไปปรับใช้กับงานวันนี้ดูนะครับ ติดตรงไหนคอมเมนต์ถามไว้ได้เลยครับ"),
    ]
    return AILabPost(
        title=pb["title"],
        category=pb["category"],
        summary=pb["summary"],
        bullets=bullets,
        caption=caption,
        hashtags=tags,
        source_name="AI Daily Lab • AI บ่นมนุษย์",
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
    """Selects a strictly non-duplicate 'AI บ่นมนุษย์' rant, AI prompt playbook, or trending AI news."""
    key = api_key or os.environ.get("GEMINI_API_KEY", "").strip()
    if topic_prompt and topic_prompt.strip():
        custom = RawAINews(
            title=topic_prompt.strip(),
            summary=topic_prompt.strip(),
            link="",
            source_name="AI Daily Lab • AI บ่นมนุษย์",
            published_at=datetime.now(ZoneInfo("Asia/Bangkok")).isoformat(),
            category="AI บ่นมนุษย์",
        )
        return _news_to_post(custom, key)

    posted_records = load_posted_items(history_path)
    fb_titles = fetch_facebook_recent_titles()

    # 14:00 ICT slot: practical AI prompt / productivity playbook (with AI บ่นมนุษย์ humor)
    if slot_mode == "afternoon_prompt":
        for pb in CURATED_PROMPT_PLAYBOOKS:
            if not is_topic_duplicate(pb["title"], pb["source_url"], posted_records=posted_records, fb_titles=fb_titles):
                return _playbook_to_post(pb)

    # 09:00 & 20:00: Prioritize authentic unused "AI บ่นมนุษย์" episodes first!
    for rant in AI_RANT_EPISODES:
        if not is_topic_duplicate(rant["title"], rant["source_url"], posted_records=posted_records, fb_titles=fb_titles):
            return _rant_to_post(rant)

    # Once all curated rants are posted, pull fresh AI news and let Gemini rewrite it as "AI บ่นมนุษย์"
    if key:
        for item in fetch_latest_ai_news():
            if not is_topic_duplicate(item.title, item.link, posted_records=posted_records, fb_titles=fb_titles):
                post = _news_to_post(item, key)
                if not is_topic_duplicate(post.title, post.source_url, posted_records=posted_records, fb_titles=fb_titles):
                    return post

    for pb in CURATED_PROMPT_PLAYBOOKS:
        if not is_topic_duplicate(pb["title"], pb["source_url"], posted_records=posted_records, fb_titles=fb_titles):
            return _playbook_to_post(pb)

    day_idx = datetime.now(ZoneInfo("Asia/Bangkok")).timetuple().tm_yday
    return _rant_to_post(AI_RANT_EPISODES[day_idx % len(AI_RANT_EPISODES)])
