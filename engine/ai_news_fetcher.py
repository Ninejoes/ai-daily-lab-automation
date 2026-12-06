"""Live AI News RSS & Practical Thai AI Prompt/Tool Library fetcher."""
from __future__ import annotations

import html
import logging
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from io import BytesIO
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import requests
from PIL import Image

logger = logging.getLogger(__name__)

BROWSER_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
WIKIPEDIA_API = "https://en.wikipedia.org/w/api.php"

AI_NEWS_FEEDS = [
    {
        "name": "Blognone (Thai Tech & AI)",
        "rss": "https://www.blognone.com/atom.xml",
        "category": "ข่าว AI ไทย & โลก",
    },
    {
        "name": "TechCrunch AI",
        "rss": "https://techcrunch.com/category/artificial-intelligence/feed/",
        "category": "ข่าว AI ระดับโลก",
    },
    {
        "name": "OpenAI News",
        "rss": "https://openai.com/news/rss.xml",
        "category": "OpenAI & ChatGPT",
    },
    {
        "name": "Google Blog (AI)",
        "rss": "https://blog.google/technology/ai/rss/",
        "category": "Google Gemini & AI",
    },
    {
        "name": "Hugging Face Blog",
        "rss": "https://huggingface.co/blog/feed.xml",
        "category": "Open-Source AI",
    },
    {
        "name": "Google News TH (AI Trends)",
        "rss": "https://news.google.com/rss/search?q=ChatGPT+OR+Gemini+OR+Claude+OR+AI+%E0%B8%9B%E0%B8%B1%E0%B8%8D%E0%B8%8D%E0%B8%B2%E0%B8%9B%E0%B8%A3%E0%B8%B0%E0%B8%94%E0%B8%B4%E0%B8%A9%E0%B8%90%E0%B9%8C&hl=th&gl=TH&ceid=TH:th",
        "category": "เทรนด์ AI ในไทย",
    },
]

AI_SEO_KEYWORDS: dict[str, float] = {
    "openai": 5.5,
    "chatgpt": 6.0,
    "gpt": 5.0,
    "gemini": 6.0,
    "claude": 5.5,
    "anthropic": 4.5,
    "google": 4.0,
    "agent": 5.0,
    "coding": 4.5,
    "cursor": 5.0,
    "notebooklm": 5.5,
    "sora": 5.0,
    "veo": 5.0,
    "video": 4.0,
    "voice": 4.0,
    "deepseek": 5.0,
    "llama": 4.0,
    "ai": 3.0,
    "free": 4.5,
    "ฟรี": 5.0,
    "เปิดตัว": 5.0,
    "อัปเดต": 4.5,
}

# Practical Thai AI Tool & Prompt guides for the 14:00 ICT afternoon slot (zero-repeat via posted_items)
CURATED_PROMPT_PLAYBOOKS: list[dict[str, Any]] = [
    {
        "title": "แจกสูตร Prompt 3 ชั้น สั่ง ChatGPT / Gemini ให้ตอบระดับผู้เชี่ยวชาญ ไม่ออกทะเล!",
        "category": "Prompt Engineering",
        "summary": "โครงสร้าง Role + Context + Output Format ที่ช่วยลดการถามซ้ำ และได้คำตอบพร้อมใช้งานทันทีใน 1 รอบ",
        "bullets": [
            "1) Role: ระบุบทบาทชัด เช่น 'คุณคือผู้เชี่ยวชาญการตลาดสาย B2B 10 ปี'",
            "2) Constraints: ใส่ข้อห้ามและกลุ่มเป้าหมาย เช่น 'ห้ามใช้ศัพท์ยาก ตอบสั้น 5 ข้อ'",
            "3) Format + Critic: สั่งให้จัดเป็นตารางและตรวจจุดอ่อนของตัวเองก่อนตอบ",
        ],
        "wiki_query": "Artificial_intelligence",
        "source_url": "evergreen://prompt-3-layer",
    },
    {
        "title": "วิธีใช้ NotebookLM สรุป PDF 100 หน้า + ทำไฟล์เสียงพอดแคสต์คุยโต้ตอบภาษาไทยฟรี!",
        "category": "AI ทำงานไว",
        "summary": "เครื่องมือฟรีจาก Google ที่อ่านเฉพาะเอกสารที่เราอัปโหลด ลดอาการ AI มั่วข้อมูล (Hallucination) ได้เกือบ 100%",
        "bullets": [
            "อัปโหลดไฟล์ PDF รายงาน, สัญญา, หรือลิงก์ YouTube ได้สูงสุดหลายสิบแหล่งพร้อมกัน",
            "ถามเจาะเฉพาะจุดพร้อมลิงก์อ้างอิงเลขหน้าเป๊ะๆ ตรวจสอบย้อนหลังได้ทันที",
            "กดสร้าง Audio Overview เปลี่ยนเอกสารวิชาการน่าเบื่อให้เป็นเสียงคุย 2 คนฟังระหว่างขับรถ",
        ],
        "wiki_query": "Google_AI",
        "source_url": "evergreen://notebooklm-guide",
    },
    {
        "title": "5 คำสั่งลับ Claude & Gemini ช่วยเขียนอีเมลธุรกิจและตรวจสัญญา PDF แบบมือโปร",
        "category": "AI ออฟฟิศ",
        "summary": "เปลี่ยนงานเอกสารและอีเมลภาษาไทย/อังกฤษที่ใช้เวลา 1 ชั่วโมง ให้เสร็จสมบูรณ์ภายใน 2 นาที",
        "bullets": [
            "แนบไฟล์ร่างสัญญาแล้วสั่ง 'ชี้ 5 จุดเสียเปรียบที่ฝ่ายตรงข้ามอาจใช้เอาเปรียบเรา'",
            "สั่งปรับโทนอีเมล 3 ระดับ: นุ่มนวลรักษาสัมพันธ์ / กระชับตรงประเด็น / เด็ดขาดตามสิทธิ์",
            "ให้สรุป Action Items พร้อมวันกำหนดส่งของทุกคนหลังประชุมทันที",
        ],
        "wiki_query": "Chatbot",
        "source_url": "evergreen://claude-gemini-office",
    },
    {
        "title": "สร้าง Automation ทำงานแทน 24 ชม. ด้วย AI + Webhook (ไม่ต้องเขียนโค้ดเก่งก็ทำได้)",
        "category": "AI Automation",
        "summary": "ต่อจิ๊กซอว์เชื่อมข่าว RSS, Google Sheets, Line/Telegram และ LLM ให้ทำงานวนลูปอัตโนมัติทุกวัน",
        "bullets": [
            "Trigger: ตั้งเวลาดึงข้อมูลใหม่หรือรับแจ้งเตือนจากอีเมล/ฟอร์มลูกค้าอัตโนมัติ",
            "AI Node: ให้ Gemini / OpenAI แยกหมวดหมู่ สรุปใจความ และร่างคำตอบเบื้องต้น",
            "Action: ส่งเข้า Telegram ทีมงานหรือบันทึกลง Google Sheets พร้อมสถานะเรียบร้อย",
        ],
        "wiki_query": "Workflow_automation",
        "source_url": "evergreen://ai-automation-blueprint",
    },
    {
        "title": "รวม 4 AI ค้นหาข้อมูลพร้อมอ้างอิงแหล่งจริง แทนการกดไล่ดูทีละเว็บ (อัปเดตล่าสุด)",
        "category": "AI Research",
        "summary": "ใช้ Perplexity, ChatGPT Search และ Gemini Deep Research หาสถิติและเทียบราคาแบบมีลิงก์อ้างอิงทุกตัวเลข",
        "bullets": [
            "ระบุกรอบปีล่าสุดในคำสั่งเสมอ เช่น 'ใช้ข้อมูลปี 2025-2026 จากแหล่งราชการหรือรายงานจริง'",
            "สั่งให้ทำตารางเปรียบเทียบข้อดี-ข้อเสีย และราคา 3 ตัวเลือกในหน้าเดียว",
            "คลิกลิงก์อ้างอิงมุมข้อความเพื่อเช็กตัวเลขต้นทางทุกครั้งก่อนเอาไปนำเสนอบอส",
        ],
        "wiki_query": "Search_engine",
        "source_url": "evergreen://ai-deep-research",
    },
    {
        "title": "สูตรใช้ AI ตรวจสูตร Excel & Google Sheets พังๆ ให้กลับมาคำนวณเป๊ะใน 10 วินาที!",
        "category": "AI Excel & Data",
        "summary": "แคปภาพ error #VALUE! / #N/A หรือส่งหัวคอลัมน์ให้ AI ช่วยเขียน XLOOKUP / QUERY ให้จบเลย",
        "bullets": [
            "บอกชื่อคอลัมน์จริงเช่น 'คอลัมน์ A คือวันที่, คอลัมน์ D คือยอดขาย' แทนการอธิบายลอยๆ",
            "แนบภาพหน้าจอตารางที่มี error แล้วพิมพ์ 'ขอสูตรเดียวที่ใช้ได้ทั้ง Google Sheets และ Excel'",
            "ให้ AI ช่วยเขียนคำอธิบายทีละวงเล็บ จะได้เอาไปแก้ต่อเองในอนาคตได้",
        ],
        "wiki_query": "Spreadsheet",
        "source_url": "evergreen://ai-excel-formulas",
    },
    {
        "title": "วิธีคุมโทนภาพ AI ให้ตัวละครหน้าเดิมเป๊ะทุกฉาก สำหรับทำคอนเทนต์และโฆษณาสินค้า",
        "category": "AI Image & Creative",
        "summary": "แก้ปัญหาเจนรูปคน/มาสคอตด้วย AI แล้วหน้าเปลี่ยนทุกภาพ ด้วยเทคนิค Lock Character Description & Seed",
        "bullets": [
            "เขียน Prompt บรรยายตัวละครแบบล็อกสเปก (ทรงผม สีผิว เสื้อผ้า แสง) เก็บเป็นก้อนตั้งต้น",
            "เปลี่ยนเฉพาะส่วน Action และฉากหลัง เช่น 'Scene: standing at train station'",
            "หลีกเลี่ยงคำกว้างเกินไป ใส่สไตล์แสงและมุมกล้องที่ชัดเจนทุกภาพ",
        ],
        "wiki_query": "Text-to-image_model",
        "source_url": "evergreen://consistent-ai-characters",
    },
    {
        "title": "เปลี่ยนไอเดียเป็นแอป/เว็บใช้งานจริงใน 30 นาที ด้วยเทคนิค Vibe Coding อย่างปลอดภัย",
        "category": "AI Coding",
        "summary": "วิธีสั่ง AI ช่วยเขียนเว็บและสคริปต์อัตโนมัติแบบเป็นขั้นตอน ไม่พังกลางทางและไม่เผลอหลุดรหัสลับ",
        "bullets": [
            "ห้ามวาง API Key หรือรหัสผ่านจริงลงในโค้ด ให้ใช้ Environment Variable (.env / Secrets) เสมอ",
            "สั่งให้ AI วางโครงสร้างและเขียน Test ทีละโมดูลเล็กๆ แทนการขอทั้งระบบทีเดียว",
            "รันทดสอบทุกฟังก์ชันหลังแก้แต่ละส่วนก่อนอัปขึ้นเซิร์ฟเวอร์จริง",
        ],
        "wiki_query": "Software_engineering",
        "source_url": "evergreen://safe-vibe-coding",
    },
]

_WIKIPEDIA_TOPICS: dict[str, str] = {
    "headache": "Headache",
    "coffee": "Coffee",
    "alarm_clock": "Alarm_clock",
    "midnight": "Midnight",
    "office": "Office",
    "laptop": "Laptop",
    "openai": "Data_center",
    "chatgpt": "Laptop",
    "gemini": "Googleplex",
    "google": "Googleplex",
    "claude": "Server_(computing)",
    "anthropic": "Server_(computing)",
    "nvidia": "Nvidia",
    "chip": "Integrated_circuit",
    "robot": "Robot",
    "coding": "Laptop",
    "software_engineering": "Laptop",
    "artificial_intelligence": "Data_center",
    "chatbot": "Smartphone",
    "agent": "Office",
    "video": "Video_production",
    "voice": "Microphone",
    "spreadsheet": "Office",
    "search_engine": "Laptop",
    "workflow_automation": "Server_(computing)",
}


@dataclass
class RawAINews:
    title: str
    summary: str
    link: str
    source_name: str
    published_at: str
    category: str = "AI News"
    metadata: dict[str, Any] = field(default_factory=dict)


def _clean_html(raw: str) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", raw or ""))
    return re.sub(r"\s+", " ", txt).strip()


def _freshness_score(pub_str: str) -> float:
    if not pub_str:
        return 0.0
    try:
        dt = parsedate_to_datetime(pub_str)
    except Exception:
        try:
            dt = datetime.fromisoformat(pub_str.replace("Z", "+00:00"))
        except Exception:
            return 0.0
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    hours = max(0.0, (datetime.now(timezone.utc) - dt).total_seconds() / 3600.0)
    if hours <= 6:
        return 14.0
    if hours <= 18:
        return 10.0
    if hours <= 48:
        return 5.0
    return 0.0


def score_ai_story(title: str, summary: str, pub_date: str, has_img: bool) -> float:
    combined = f"{title} {summary[:300]}".lower()
    score = _freshness_score(pub_date)
    for kw, w in AI_SEO_KEYWORDS.items():
        if kw in combined:
            score += w
    if has_img:
        score += 3.0
    return round(score, 2)


def fetch_latest_ai_news() -> list[RawAINews]:
    """Fetches and ranks fresh global + Thai AI news across RSS/Atom feeds."""
    ns = {
        "atom": "http://www.w3.org/2005/Atom",
        "media": "http://search.yahoo.com/mrss/",
        "content": "http://purl.org/rss/1.0/modules/content/",
    }
    items: list[RawAINews] = []
    seen_titles: set[str] = set()

    for feed in AI_NEWS_FEEDS:
        try:
            r = requests.get(feed["rss"], headers={"User-Agent": BROWSER_UA}, timeout=12)
            if not r.ok:
                continue
            root = ET.fromstring(r.content)

            # Handle both RSS <item> and Atom <entry>
            entries = root.findall(".//item")[:12] or root.findall(".//atom:entry", ns)[:12]
            for el in entries:
                title = _clean_html(
                    el.findtext("title") or el.findtext("atom:title", default="", namespaces=ns)
                )
                title = re.sub(r"\s+-\s+[^-]{2,40}$", "", title).strip()
                norm_k = re.sub(r"[^\u0E00-\u0E7Fa-z0-9]", "", title.lower())[:36]
                if len(title) < 6 or norm_k in seen_titles:
                    continue
                seen_titles.add(norm_k)

                link = (el.findtext("link") or "").strip()
                if not link:
                    link_el = el.find("atom:link", ns)
                    if link_el is not None:
                        link = str(link_el.attrib.get("href", "")).strip()

                raw_desc = (
                    el.findtext("content:encoded", default="", namespaces=ns)
                    or el.findtext("description")
                    or el.findtext("atom:content", default="", namespaces=ns)
                    or el.findtext("atom:summary", default="", namespaces=ns)
                )
                summary = _clean_html(raw_desc)[:520] or title
                pub_date = (
                    el.findtext("pubDate")
                    or el.findtext("atom:updated", default="", namespaces=ns)
                    or el.findtext("atom:published", default="", namespaces=ns)
                    or ""
                ).strip()

                img_url = ""
                for m_el in (el.find("media:content", ns), el.find("media:thumbnail", ns), el.find("enclosure")):
                    if m_el is not None and m_el.attrib.get("url"):
                        img_url = str(m_el.attrib["url"]).strip()
                        break
                if not img_url and raw_desc:
                    im_m = re.search(r'<img[^>]+src=["\'](https?://[^"\']+)["\']', raw_desc, re.I)
                    if im_m:
                        img_url = html.unescape(im_m.group(1).strip())

                obj = RawAINews(
                    title=title,
                    summary=summary,
                    link=link,
                    source_name=feed["name"],
                    published_at=pub_date,
                    category=feed["category"],
                    metadata={
                        "image_url": img_url,
                        "hot_score": score_ai_story(title, summary, pub_date, bool(img_url)),
                    },
                )
                items.append(obj)
        except Exception as exc:
            logger.debug("AI RSS feed skipped (%s): %s", feed["name"], exc)

    items.sort(key=lambda x: float(x.metadata.get("hot_score", 0.0)), reverse=True)
    return items


def download_best_ai_photo(article_url: str, rss_img: str, keyword_text: str, out_path: Path) -> Path | None:
    """Downloads real news og:image or curated Wikipedia AI subject photo, validated with Pillow."""
    candidates: list[str] = []
    if rss_img and rss_img.startswith("http"):
        candidates.append(rss_img)

    if article_url and article_url.startswith("http") and "news.google.com/rss/articles/" not in article_url:
        try:
            r = requests.get(article_url, headers={"User-Agent": BROWSER_UA}, timeout=8, allow_redirects=True)
            if r.ok:
                m = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']', r.text, re.I)
                if m:
                    og = urljoin(r.url, html.unescape(m.group(1).strip()))
                    if og.startswith("http") and "J6_coFbogxhRI9iM864NL_liGXvsQp2AupsKei7z0cNNfDvGUmWUy20n" not in og:
                        candidates.insert(0, og)
        except Exception:
            pass

    for url in candidates:
        try:
            ir = requests.get(url, headers={"User-Agent": BROWSER_UA}, timeout=12)
            if ir.ok and len(ir.content) > 12_000:
                with Image.open(BytesIO(ir.content)) as im:
                    if im.size[0] >= 400 and im.size[1] >= 240:
                        out_path.parent.mkdir(parents=True, exist_ok=True)
                        im.convert("RGB").save(out_path, "JPEG", quality=92, optimize=True)
                        return out_path
        except Exception:
            continue

    # Wikipedia PageImage accurate fallback (prioritize explicit wiki_query token first)
    low = keyword_text.lower()
    wiki_title = next((val for k, val in _WIKIPEDIA_TOPICS.items() if k in low), "Laptop")
    try:
        wr = requests.get(
            WIKIPEDIA_API,
            headers={"User-Agent": "AIDailyLabBot/1.0"},
            params={"action": "query", "titles": f"{wiki_title}|Laptop|Office", "prop": "pageimages", "piprop": "thumbnail|original", "pithumbsize": "1280", "format": "json"},
            timeout=10,
        )
        if wr.ok:
            pages = list(wr.json().get("query", {}).get("pages", {}).values())
            # Prefer matching requested title before fallback Laptop/Office
            pages.sort(key=lambda p: 0 if p.get("title", "").replace(" ", "_").lower() == wiki_title.lower() else 1)
            for p in pages:
                src = str(((p.get("thumbnail") or p.get("original") or {}).get("source")) or "")
                if src.startswith("http") and ".svg" not in src.lower():
                    ir = requests.get(src, headers={"User-Agent": "AIDailyLabBot/1.0"}, timeout=12)
                    if ir.ok and len(ir.content) > 12_000:
                        with Image.open(BytesIO(ir.content)) as im:
                            if im.size[0] >= 400:
                                out_path.parent.mkdir(parents=True, exist_ok=True)
                                im.convert("RGB").save(out_path, "JPEG", quality=92, optimize=True)
                                return out_path
    except Exception:
        pass
    return None
