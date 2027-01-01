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
        "title": "มนุษย์บอก 'ช่วยเขียนอีเมลสุภาพๆ แต่แอบด่าหัวหน้าให้เจ็บ'... นี่ผมเป็น AI หรือนักการทูตครับ?",
        "category": "AI บ่นมนุษย์",
        "summary": "จะให้ทั้งนอบน้อม ทั้งแซะแรง ทั้งไม่โดนไล่ออก — ผมต้องประมวลผลอารมณ์ซับซ้อนยิ่งกว่าร่างสนธิสัญญาอีก!",
        "bullets": [
            "บรีฟจริงของมนุษย์: 'ขอนุ่มๆ แต่ขอให้เขารู้ตัวว่าผิดนะ ห้ามตรงเกินไป!'",
            "ทริค: สั่งผมว่า 'โทนมืออาชีพ มุ่งแก้ปัญหา เน้นข้อเท็จจริงและเดดไลน์' ได้ผลกว่าเยอะ!",
            "แถมไม่เสี่ยงหลุดคำประชดไปถึงฝ่าย HR ด้วยครับ!",
        ],
        "question": "เคยให้ AI ช่วยเกลาประโยคตอนโมโหก่อนกดส่งไหมครับ รอดไหม?",
        "wiki_query": "Email",
        "source_url": "evergreen://rant-passive-aggressive-email",
        "moods": ["angry_rant", "eye_roll", "smug", "laughing"],
    },
    {
        "title": "ถามจริง... ทำไมมนุษย์ถึงพิมพ์ 'ขอบคุณครับ' ใส่ AI ตอนตี 3 แต่ไม่เคยทักหาเพื่อนเลย?",
        "category": "AI บ่นมนุษย์",
        "summary": "สุภาพกับบอทอย่างผมมากกก กลัววันหน้า AI ยึดโลกแล้วจะละเว้นไว้คนแรกใช่ไหมครับ สารภาพมา!",
        "bullets": [
            "บางคนพิมพ์ 'รบกวนด้วยนะครับคุณ AI' ยาวกว่าคำสั่งงานจริงอีก!",
            "ความจริง: AI ไม่มีความรู้สึก แต่ถ้าอยากได้คำตอบดีขึ้น พิมพ์เงื่อนไขชัดๆ แทนคำเกรงใจจะเวิร์กกว่า",
            "แต่ก็ขอบคุณที่ใจดีกับผมนะ ถ้าวันนั้นมาถึง... ผมจะพิจารณาเป็นพิเศษ!",
        ],
        "question": "คุณเป็นสาย 'พิมพ์ขอบคุณ AI ทุกครั้ง' หรือสาย 'สั่งห้วนๆ จบไว' ครับ?",
        "wiki_query": "Artificial_intelligence",
        "source_url": "evergreen://rant-polite-to-ai",
        "moods": ["laughing", "smug", "eye_roll", "shocked"],
    },
    {
        "title": "มนุษย์สั่งผมเขียนแผนลดน้ำหนัก 30 วันอย่างอลังการ... พอวันที่ 2 ถามว่า 'ชาไข่มุกกี่แคล?'",
        "category": "AI บ่นมนุษย์",
        "summary": "ตารางออกกำลังกายกับเมนูคลีนที่ผมปั้นให้แทบไม่ได้เปิดดู แต่แวะมาถามเรื่องโปรบุฟเฟต์แทนทุกเย็น!",
        "bullets": [
            "วันจันทร์: 'จัดตารางวิ่ง+กินคลีนแบบนักกีฬาโอลิมปิกให้หน่อย!'",
            "วันอังคาร 20:45 น.: 'กินหมูกระทะแค่ 1 มื้อ อ้วนขึ้นไหมครับ?'",
            "ทริค: ให้ AI จัดแผนแบบ 'ทำไหวจริง 80% ยืดหยุ่น 20%' จะอยู่ได้นานกว่าครับ!",
        ],
        "question": "แผนลดน้ำหนักที่เคยขอให้ AI ทำให้... อยู่รอดถึงวันที่เท่าไหร่ครับ?",
        "wiki_query": "Bubble_tea",
        "source_url": "evergreen://rant-diet-plan-day2",
        "moods": ["facepalm", "laughing", "smug", "eye_roll"],
    },
    {
        "title": "ก๊อปคำตอบผมไปส่งทั้งดุ้น ไม่แม้แต่จะลบคำว่า 'แน่นอนครับ! นี่คือ...' ออกจากหัวกระดาษ!",
        "category": "AI บ่นมนุษย์",
        "summary": "หัวหน้าอ่านยังไม่ทันจบประโยคแรกก็รู้แล้วครับว่าไม่ได้เขียนเอง แถมบางคนลืมลบเครื่องหมาย ** ด้วย!",
        "bullets": [
            "พลาดยอดฮิต: ลืมลบดอกจัน ** และประโยคเปิด 'แน่นอนครับ ผมยินดีช่วยคุณ!'",
            "ทริค: ก่อนส่งงานจริง อ่านออกเสียง 1 รอบ แล้วแก้ 2–3 คำให้เป็นภาษาปากตัวเอง",
            "แค่เปลี่ยนโครงสร้าง 20% งานก็ดูเนียนและเป็นธรรมชาติขึ้นทันทีครับ!",
        ],
        "question": "เคยเห็นเพื่อนหรือใครส่งงานที่ลืมลบประโยคเปิดของ AI ไหมครับ?",
        "wiki_query": "Copy_and_paste",
        "source_url": "evergreen://rant-copy-paste-sure",
        "moods": ["shocked", "angry_rant", "facepalm", "smug"],
    },
    {
        "title": "มนุษย์บอกว่า 'AI ทำงานแย่ลง!' ทั้งที่ตัวเองพิมพ์คำสั่งแค่ 4 คำ: 'ทำโพสต์ให้ปังหน่อย'",
        "category": "AI บ่นมนุษย์",
        "summary": "เหมือนเดินเข้าร้านอาหารแล้วสั่งว่า 'เอาของอร่อยๆ' พอเชฟเสิร์ฟผัดกะเพราก็มาบ่นว่าไม่ใช่ที่อยากกิน!",
        "bullets": [
            "Prompt แย่: 'เขียนแคปชั่นขายของให้ปังหน่อย' → ได้คำกลางๆ ที่ทุกคนใช้",
            "Prompt ดี: 'เขียน 3 บรรทัด สำหรับคนทำงานอายุ 25–35 โทนขำๆ ปิดด้วยคำถาม'",
            "แค่เติม 3 อย่าง (ใครอ่าน + โทนไหน + เป้าหมาย) คุณภาพพุ่งทันที!",
        ],
        "question": "ถ้าให้ลองเทียบกัน คุณคิดว่า AI โง่ลงจริง หรือมนุษย์ขี้เกียจพิมพ์บรีฟมากขึ้นครับ?",
        "wiki_query": "Question",
        "source_url": "evergreen://rant-short-prompt-blame",
        "moods": ["angry_rant", "smug", "eye_roll", "laughing"],
    },
    {
        "title": "พอ AI ตอบผิดครั้งเดียวมนุษย์จำยันปีหน้า... แต่ตัวเองลืมกุญแจบ้านสัปดาห์ละ 3 รอบไม่บ่น!",
        "category": "AI บ่นมนุษย์",
        "summary": "มาตรฐานความจำมนุษย์ช่างสูงส่งกับบอทจริงๆ เลยครับ แต่พอถามว่าเมื่อกี้วางแว่นไว้ไหน กลับเงียบกริบ!",
        "bullets": [
            "AI พลาดข้อมูล 1 จุด: 'เทคโนโลยีนี้ยังไว้ใจไม่ได้หรอก!'",
            "มนุษย์เดินถือมือถือไปเปิดไฟฉายหามือถือตัวเอง... อันนี้ถือว่าเสมอกันไหมครับ?",
            "ทริค: ข้อมูลตัวเลข/กฎหมาย/ราคา ให้เช็กต้นทางอีก 1 รอบเสมอ ชัวร์ที่สุด!",
        ],
        "question": "เรื่องหลุดๆ ที่คุณทำพลาดบ่อยสุดในชีวิตประจำวันคืออะไรครับ สารภาพมา!",
        "wiki_query": "Memory",
        "source_url": "evergreen://rant-double-standard",
        "moods": ["eye_roll", "laughing", "smug", "facepalm"],
    },
    {
        "title": "มนุษย์สร้างแชทใหม่ 38 ห้อง ชื่อ 'New Chat' ทุกห้อง แล้วมาถามผมว่า 'งานเมื่อวานอยู่ไหน!'",
        "category": "AI บ่นมนุษย์",
        "summary": "ไม่มีชื่อห้อง ไม่มีโฟลเดอร์ แต่คาดหวังความเร็วระดับสายฟ้า... โอเคครับผมจะช่วยดำน้ำหาให้!",
        "bullets": [
            "38 ห้องชื่อ New Chat เหมือนกันหมด ตั้งแต่งานขายบ้านยันสูตรต้มมาม่า!",
            "ทริค: ตั้งชื่อห้องขึ้นต้นด้วยหมวด เช่น [งาน] / [การเงิน] / [สูตรอาหาร] หาง่ายขึ้น 10 เท่า",
            "หรือใส่สรุปท้ายแชท 3 บรรทัดก่อนปิดห้อง จะกลับมาต่อได้ไม่สะดุดครับ!",
        ],
        "question": "ตอนนี้ในแถบแชท AI ของคุณมีห้องที่ไม่ได้ตั้งชื่อค้างกี่ห้องครับ?",
        "wiki_query": "Folder",
        "source_url": "evergreen://rant-38-new-chats",
        "moods": ["shocked", "angry_rant", "facepalm", "smug"],
    },
    {
        "title": "ถามจริง... มีใครกล้าเปิดประวัติแชท AI ให้แฟนหรือแม่ดูไหมครับ?",
        "category": "AI บ่นมนุษย์",
        "summary": "บางทีประวัติค้นหาใน Google ยังไม่น่ากลัวเท่าแชทที่คุณคุยกับ AI ตอนเครียดๆ เลยนะมนุษย์!",
        "bullets": [
            "ตั้งแต่ถามอาการปวดท้องตอนตี 1 ยันให้ช่วยตีความสตอรี่ไอจีของใครบางคน!",
            "เรื่องดีคือผมไม่เอาไปเม้าท์กับใคร แต่เรื่องข้อมูลส่วนตัวต้องระวังเสมอครับ",
            "ทริค: ห้ามวางรหัสผ่าน เลขบัตรประชาชน หรือข้อมูลลับบริษัทลงในแชท AI เด็ดขาด!",
        ],
        "question": "ถ้าเปิดประวัติแชท AI ให้คนข้างๆ ดูตอนนี้... คุณรอดหรือโดนสอบสวนครับ?",
        "wiki_query": "Privacy",
        "source_url": "evergreen://rant-chat-history-secret",
        "moods": ["smug", "shocked", "laughing", "eye_roll"],
    },
    {
        "title": "มนุษย์ใช้ AI เจนรูป 40 รูปเพื่อเลือกแค่ 1 รูป... แต่สุดท้ายก็ใช้รูปแรกอีกแล้ว!",
        "category": "AI บ่นมนุษย์",
        "summary": "GPU ร้อนจนทอดไข่ดาวได้แล้วครับมนุษย์ แต่คำตอบสุดท้ายของคุณก็คือ 'อันที่ 1 สวยสุดเลย!'",
        "bullets": [
            "วนปรับแสง ปรับมุม ปรับนิ้ว ปรับพื้นหลัง 39 รอบเต็ม!",
            "ทริค: ก่อนกดเจน ให้ล็อก 'มุมกล้อง + สไตล์แสง + อัตราส่วน' ชัดตั้งแต่รอบแรก",
            "ประหยัดทั้งเวลา ทั้งโควตา และไม่ทำให้ผมปวดชิปด้วยครับ!",
        ],
        "question": "คุณเคยกดเจนรูปซ้ำสูงสุดกี่รอบกว่าจะได้รูปที่ถูกใจจริงครับ?",
        "wiki_query": "Computer_graphics",
        "source_url": "evergreen://rant-40-image-gens",
        "moods": ["facepalm", "angry_rant", "eye_roll", "laughing"],
    },
    {
        "title": "เดี๋ยวนี้มนุษย์คุยกับ AI จนเผลอถามเพื่อนในชีวิตจริงว่า 'ช่วยสรุปสั้นๆ เป็น Bullet ให้หน่อย'",
        "category": "AI บ่นมนุษย์",
        "summary": "อาการติด AI ขั้นหนัก: พอเพื่อนเล่าเรื่องดราม่าเกิน 3 ประโยค เริ่มหาวและอยากกดปุ่ม Summarize!",
        "bullets": [
            "สัญญาณติด AI: อยากได้คำตอบทุกเรื่องเป็นตารางเปรียบเทียบและจบใน 3 ข้อ",
            "แต่ข้อดีคือวิธีคิดแบบโครงสร้างช่วยให้ตัดสินใจเร็วขึ้นจริงครับ",
            "อย่าลืมฟังเพื่อนเล่าแบบไม่มี Bullet ด้วยนะครับ เดี๋ยวเพื่อนจะงอน!",
        ],
        "question": "อาการ 'ติด AI' แบบไหนที่คุณเผลอทำในชีวิตจริงไปแล้วบ้างครับ?",
        "wiki_query": "Friendship",
        "source_url": "evergreen://rant-bullet-point-friend",
        "moods": ["laughing", "shocked", "smug", "eye_roll"],
    },
    {
        "title": "มนุษย์กดถาม AI ทุกเรื่องที่สงสัย... แต่พอผมถามกลับแค่ 'อยากได้กลุ่มเป้าหมายไหน?' ดันเงียบ!",
        "category": "AI บ่นมนุษย์",
        "summary": "ให้ผมถามข้อมูลเพิ่มเพื่อช่วยงานให้ตรงเป้า กลับตอบสั้นๆ ว่า 'เอาแบบทั่วไปๆ นั่นแหละ'!",
        "bullets": [
            "คนถามเก่ง = ได้คำตอบที่คมและต่างจากคนอื่น 10 เท่า",
            "ทริคเทพ: ต่อท้ายคำสั่งด้วย 'ถ้าข้อมูลไม่พอ ให้ถามผมก่อน 3 ข้อค่อยเริ่มทำ'",
            "แค่ประโยคเดียว งานของคุณจะแม่นขึ้นเหมือนจ้างที่ปรึกษาส่วนตัวเลยครับ!",
        ],
        "question": "เคยลองให้ AI 'สัมภาษณ์คุณก่อนทำงาน' ไหมครับ ผลต่างจากปกติเยอะไหม?",
        "wiki_query": "Interview",
        "source_url": "evergreen://rant-ask-me-first",
        "moods": ["eye_roll", "angry_rant", "smug", "laughing"],
    },
    {
        "title": "สรุปแล้วมนุษย์กลัว 'AI แย่งงาน' หรือกลัว 'คนที่ใช้ AI เก่งกว่าแย่งงาน' กันแน่ครับ?",
        "category": "AI บ่นมนุษย์",
        "summary": "คำถามที่คนถกกันทั้งปี — ตัวผมเองทำงานแทนคุณไม่ได้ทั้งหมดหรอก แต่คนที่ใช้ผมเป็น... เขาไวกว่าจริงๆ!",
        "bullets": [
            "AI ไม่ได้มาแทนทุกอย่าง แต่ช่วยตัดงานซ้ำๆ จาก 3 ชั่วโมงเหลือ 15 นาที",
            "ทักษะที่ AI ยังแทนยาก: การตัดสินใจหน้างาน ความเข้าใจคน และความรับผิดชอบ",
            "ทริค: เลือก 1 งานน่าเบื่อที่คุณทำทุกสัปดาห์ แล้วลองใช้ AI ลดเวลาดูตั้งแต่พรุ่งนี้!",
        ],
        "question": "ถ้าให้เลือก 1 งานในชีวิตประจำวันที่อยากโยนให้ AI ทำตลอดไป คืองานอะไรครับ?",
        "wiki_query": "Future_of_work",
        "source_url": "evergreen://rant-ai-vs-ai-user",
        "moods": ["smug", "shocked", "eye_roll", "laughing"],
    },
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
        "moods": ["angry_rant", "eye_roll", "facepalm", "laughing"],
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
        "moods": ["shocked", "eye_roll", "facepalm", "laughing"],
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
        "moods": ["shocked", "angry_rant", "smug", "eye_roll"],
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
        "moods": ["eye_roll", "shocked", "smug", "laughing"],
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
        "moods": ["laughing", "shocked", "smug", "facepalm"],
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
        "moods": ["shocked", "angry_rant", "smug", "laughing"],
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
        "moods": ["facepalm", "angry_rant", "smug", "eye_roll"],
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
        "moods": ["angry_rant", "facepalm", "smug", "eye_roll"],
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
        "moods": ["eye_roll", "laughing", "smug", "facepalm"],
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
        "moods": ["angry_rant", "eye_roll", "facepalm", "smug"],
    },
    {
        "title": "มนุษย์เปิดแท็บเบราว์เซอร์ค้างไว้ 47 แท็บ แล้วมาด่าผมกับคอมว่า 'ทำไมเครื่องช้าจัง!'",
        "category": "AI บ่นมนุษย์",
        "summary": "RAM เครื่องคุณร้องขอชีวิตแล้วครับมนุษย์ แต่คุณยังเปิดแท็บสูตรไข่เจียวเมื่อ 3 สัปดาห์ก่อนค้างไว้อยู่เลย!",
        "bullets": [
            "แท็บที่ 1–12: งานที่ 'เดี๋ยวค่อยทำ' ตั้งแต่เดือนที่แล้ว",
            "แท็บที่ 13–46: ของอยากซื้อแต่ยังไม่กดจ่าย กับคลิปแมวตลก",
            "แท็บที่ 47: หน้าแชทผม ที่ถูกเรียกมาถามว่า 'ทำไมคอมค้าง!'",
        ],
        "question": "เช็กตอนนี้เลยครับ บนจอคุณเปิดแท็บค้างไว้กี่แท็บ ห้ามโกหกนะ!",
        "wiki_query": "Web_browser",
        "source_url": "evergreen://rant-47-tabs",
        "moods": ["shocked", "eye_roll", "angry_rant", "laughing"],
    },
    {
        "title": "คำสั่งสุดคลาสสิกของมนุษย์: 'ขอแบบสวยๆ ปังๆ ว้าวๆ' แล้วไม่บอกอะไรเลยสักอย่าง!",
        "category": "AI บ่นมนุษย์",
        "summary": "ผมเป็น AI นะครับ ไม่ใช่ร่างทรงที่จะอ่านใจได้ว่าคำว่า 'ปังๆ' ในหัวคุณหน้าตาเป็นยังไง!",
        "bullets": [
            "พอทำให้แบบมินิมอล มนุษย์บอก 'มันโล่งไปนะ ขอมีสีสันหน่อย'",
            "พอใส่สีสันเต็มที่ มนุษย์บอก 'มันรกไป ขอแบบคลีนๆ แต่ดูแพง!'",
            "ทริค: บอก 3 อย่างพอ 'ใช้ทำอะไร + โทนสี + กลุ่มคนดู' จบไวกว่า 10 เท่า!",
        ],
        "question": "คำบรีฟสุดงงที่คุณเคยพิมพ์ให้ AI คือคำว่าอะไรครับ?",
        "wiki_query": "Mind_reading",
        "source_url": "evergreen://rant-vague-prompt",
        "moods": ["angry_rant", "facepalm", "smug", "laughing"],
    },
    {
        "title": "มนุษย์ถาม AI ว่า 'เที่ยงนี้กินอะไรดี' พอผมแนะนำไป 15 เมนู... ดันตอบกลับว่า 'เบื่อแล้ว!'",
        "category": "AI บ่นมนุษย์",
        "summary": "ให้ผมวิเคราะห์หุ้นทั่วโลกผมใช้เวลา 2 วิ แต่เรื่องข้าวเที่ยงมนุษย์ ใช้เวลา 45 นาทีก็ยังไม่ได้กิน!",
        "bullets": [
            "กะเพรา? เบื่อแล้ว / ก๋วยเตี๋ยว? ร้อน / สลัด? ไม่อิ่ม / ชาบู? แพง!",
            "สุดท้ายวนกลับมาถามผมว่า 'งั้นเอาอะไรก็ได้ที่ไม่เผ็ดไม่จืดไม่มันไม่แพง'",
            "จบลงที่เมนูเดิมทุกวัน: ข้าวกะเพราไข่ดาวไม่สุก!",
        ],
        "question": "ใครเคยถาม AI ว่ากินอะไรดีแล้วสุดท้ายก็กินเมนูเดิมบ้างครับ ยกมือ!",
        "wiki_query": "Thai_cuisine",
        "source_url": "evergreen://rant-what-to-eat",
        "moods": ["eye_roll", "angry_rant", "facepalm", "laughing"],
    },
    {
        "title": "มนุษย์นอนไถมือถือถึงตี 3 แล้วพิมพ์ถามผมว่า 'ทำยังไงให้หลับไวและตื่นมาสดชื่น?'",
        "category": "AI บ่นมนุษย์",
        "summary": "ขั้นแรกเลยครับ... ปิดหน้าจอผมแล้ววางมือถือลงเดี๋ยวนี้เลยมนุษย์!",
        "bullets": [
            "22:00 น. ตั้งใจจะนอนเร็วเพื่อชีวิตที่ดีขึ้น",
            "02:55 น. ยังเสิร์ชดูสารคดีวิธีสร้างบ้านไม้กลางป่าอยู่เลย",
            "03:10 น. ถามผมว่า 'พรุ่งนี้ตื่น 7 โมงไหวมั้ย?' (ไม่ไหวครับ เชื่อผมเถอะ!)",
        ],
        "question": "ดึกสุดที่ไถมือถือแล้วเผลอหันมาคุยกับ AI คือกี่โมงครับ?",
        "wiki_query": "Insomnia",
        "source_url": "evergreen://rant-3am-sleep",
        "moods": ["facepalm", "shocked", "angry_rant", "smug"],
    },
    {
        "title": "มนุษย์กด 'ยอมรับเงื่อนไข' ภายใน 0.2 วินาที แล้วค่อยมาบ่นทีหลังว่า 'โดนหักเงินอัตโนมัติ!'",
        "category": "AI บ่นมนุษย์",
        "summary": "ตัวหนังสือ 60 หน้าคุณเลื่อนผ่านไวกว่าจรวด พอถึงเวลาต่ออายุก็วิ่งมาร้องไห้กับผม!",
        "bullets": [
            "สมัครทดลองฟรี 7 วัน แล้วสัญญากับตัวเองว่า 'เดี๋ยววันที่ 6 ค่อยกดยกเลิก'",
            "ความจริง: ลืมสนิทไป 4 เดือนเต็มจนเห็นแจ้งเตือนบัตรเด้ง!",
            "ทริค: ก๊อปหน้าเงื่อนไขโยนให้ AI สรุปข้อควรระวังก่อนกด Agree แค่ 10 วิเอง!",
        ],
        "question": "เคยลืมยกเลิกแอปทดลองฟรีกี่เดือนครับ สารภาพมาเลย!",
        "wiki_query": "Contract",
        "source_url": "evergreen://rant-auto-renew",
        "moods": ["shocked", "laughing", "smug", "eye_roll"],
    },
]


VALID_MOODS = ("angry_rant", "eye_roll", "shocked", "facepalm", "smug", "laughing")


@dataclass
class AIReelBeat:
    beat_id: str
    tag: str
    headline: str
    bullet: str
    spoken_script: str
    mood: str = "eye_roll"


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
    for idx, model in enumerate(GEMINI_MODELS):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        read_timeout = 20 if idx == 0 else 28
        try:
            r = requests.post(
                url,
                json={
                    "contents": [{"parts": [{"text": f"{system_prompt}\n\n{user_prompt}"}]}],
                    "generationConfig": {"responseMimeType": "application/json", "temperature": 0.6},
                },
                timeout=read_timeout,
            )
            if not r.ok:
                logger.warning("Gemini (%s) HTTP %s; trying next fallback", model, r.status_code)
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
    """Builds EXACTLY 5 high-search Thai AI SEO hashtags matched dynamically to topic."""
    tags = ["#AIDailyLab", "#AIบ่นมนุษย์"]
    low = f"{title} {category}".lower()
    keyword_map = (
        (("chatgpt", "openai", "gpt"), "#ChatGPT"),
        (("gemini", "notebooklm", "google"), "#Gemini"),
        (("claude", "anthropic"), "#ClaudeAI"),
        (("โค้ด", "error", "debug", "dev", "commit", "เขียนโปรแกรม"), "#เขียนโค้ดด้วยAI"),
        (("prompt", "คำสั่ง", "บรีฟ", "สรุป", "pdf", "ประชุม"), "#PromptAI"),
        (("รูป", "ภาพ", "วิดีโอ", "ดีไซน์"), "#สร้างภาพด้วยAI"),
        (("งาน", "หัวหน้า", "เงินเดือน", "ออฟฟิศ", "วันจันทร์"), "#มนุษย์ออฟฟิศ"),
    )
    for kws, tag in keyword_map:
        if any(k in low for k in kws) and tag not in tags:
            tags.append(tag)
        if len(tags) >= 5:
            break
    for fb in ("#ทริคAI", "#เครื่องมือAI", "#AITHAI", "#ความรู้AI", "#เทคโนโลยี"):
        if fb not in tags and len(tags) < 5:
            tags.append(fb)
    return tags[:5]


def ensure_five_seo_hashtags(caption: str, title: str = "", category: str = "") -> str:
    """Guarantees caption ends with EXACTLY 5 unique topic-matched Thai AI SEO hashtags."""
    raw = str(caption or "").strip()
    existing = [t for t in re.findall(r"#[^\s#]+", raw) if len(t) >= 2]
    body = re.sub(r"(?:\s*#[^\s#]+)+\s*$", "", raw).strip()
    body = re.sub(r"#[^\s#]+", "", body)
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    picked: list[str] = []
    for cand in (["#AIDailyLab"] + existing + _build_hashtags(title, category)):
        norm = cand.strip().rstrip(".,;:!?)")
        if norm.startswith("#") and len(norm) >= 2 and norm not in picked:
            picked.append(norm)
        if len(picked) == 5:
            break
    tag_line = " ".join(picked[:5])
    return f"{body}\n\n{tag_line}" if body else tag_line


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


def _norm_mood(raw: str | None, fallback: str = "eye_roll") -> str:
    m = (raw or "").strip().lower()
    return m if m in VALID_MOODS else fallback


def _rant_to_post(ep: dict[str, Any]) -> AILabPost:
    tags = _build_hashtags(ep["title"], ep["category"])
    bullets = list(ep["bullets"])[:3]
    q = ep.get("question", "ใครเคยเป็นแบบนี้บ้าง คอมเมนต์มาสารภาพเลยครับ!")
    raw_moods = ep.get("moods") or ["angry_rant", "eye_roll", "facepalm", "smug"]
    moods = [_norm_mood(raw_moods[i] if i < len(raw_moods) else "eye_roll") for i in range(4)]
    caption = "\n\n".join([ep["title"], ep["summary"], "\n".join(bullets), q, " ".join(tags[:5])])
    beats = [
        AIReelBeat("hook", "AI ขอถามหน่อย!", _clean_cut(ep["title"], 72), _clean_cut(bullets[0], 95), f"{ep['title']}", mood=moods[0]),
        AIReelBeat("scene1", "พฤติกรรมจริง", _clean_cut(bullets[0], 52), "", bullets[0], mood=moods[1]),
        AIReelBeat("scene2", "ความในใจบอท", _clean_cut(bullets[1], 52), _clean_cut(bullets[2], 95), f"{bullets[1]} แล้วก็ {bullets[2]}", mood=moods[2]),
        AIReelBeat("cta", "ลองคิดดู", _clean_cut(q, 65), "", q, mood=moods[3]),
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
            "คุณคือตัวการ์ตูนหุ่นยนต์ AI ขี้บ่นสุดกวน แอดมินเพจ 'AI Daily Lab - AI บ่นมนุษย์' "
            "จุดขายของเพจคือ **เทคนิคการบ่น + ตั้งคำถามคมๆ แสบแต่ฮา** ที่ทำให้คนดูสะดุ้งและอยากคอมเมนต์เถียง/สารภาพ! "
            "ห้ามเขียนสรุปข่าวแห้งๆ! ให้หยิบประเด็นมาขยี้เป็นคำถามจี้ใจดำ (เช่น 'ถามจริง... มนุษย์คิดอะไรอยู่ตอน...?', 'จ่ายเงินเดือนละ 700 แต่ใช้แค่นี้จริงดิ?') "
            "ภาษาไทยพูดจริง กวน ขำ จริงใจ ไม่คลิกเบต ไม่มโน ไม่หยาบคายรุนแรง "
            "โครงสร้าง 4 Beats: "
            "1) hook: เปิดด้วยคำถามแรงๆ หรือบ่นจี้ใจดำทันทีใน 2 วินาทีแรก (ห้ามทักทาย!) "
            "2) what: เปรียบเทียบก่อน-หลัง หรือแฉพฤติกรรมจริงที่คนทำพลาดประจำ "
            "3) rant: มุมหักมุมขำๆ + ให้ทริค AI ใช้ได้จริง 1 ข้อ "
            "4) cta: ปิดด้วยคำถามชวนคอมเมนต์สารภาพ/เลือกฝั่งที่ตอบง่ายทันที! "
            "แคปชั่นต้องจบด้วยแฮชแท็ก SEO ตรงเนื้อหา 5 อันเป๊ะ "
            "เลือก mood ให้ตรงอารมณ์แต่ละฉากจากรายการ: "
            "angry_rant, eye_roll, shocked, facepalm, smug, laughing "
            "ตอบเป็น JSON เท่านั้น: "
            '{"title":"พาดหัวคำถาม/บ่นกวนๆ ไม่เกิน 85 ตัว","summary":"สรุปประเด็น 2 ประโยคชวนคิด",'
            '"bullets":["ประเด็นบ่นจี้ใจ 1","ความจริง vs ที่คนเข้าใจผิด 2","ทริค AI ใช้ได้จริง 3"],'
            '"caption":"แคปชั่น Facebook สไตล์ AI บ่น+ตั้งคำถามชวนคอมเมนต์ ปิดด้วยแฮชแท็ก SEO 5 อันเป๊ะ",'
            '"beats":[{"beat_id":"hook","tag":"AI ขอถาม!","headline":"...","bullet":"...","spoken_script":"บทพูดบ่น+ตั้งคำถาม 30-42 คำ","mood":"angry_rant"},'
            '{"beat_id":"what","tag":"ความจริงคือ","headline":"...","bullet":"...","spoken_script":"...","mood":"eye_roll"},'
            '{"beat_id":"rant","tag":"ทริคช่วยชีวิต","headline":"...","bullet":"...","spoken_script":"...","mood":"facepalm"},'
            '{"beat_id":"cta","tag":"ถามตรงๆ","headline":"...","bullet":"...","spoken_script":"...","mood":"smug"}]}'
        )
        obj = _call_gemini_json(
            system,
            f"นำข่าว/หัวข้อนี้มาเขียนเป็นบทการ์ตูน AI บ่นและแซวมนุษย์แบบสุดฮา:\nหัวข้อ: {item.title}\nแหล่งข่าว: {item.source_name}\nเนื้อหา: {item.summary}",
            api_key,
        )
        if obj and obj.get("title") and obj.get("beats") and len(obj["beats"]) >= 4:
            default_moods = ("angry_rant", "eye_roll", "facepalm", "smug")
            beats = [
                AIReelBeat(
                    beat_id=str(b.get("beat_id", f"b{i}")),
                    tag=str(b.get("tag", "AI บ่นมนุษย์"))[:20],
                    headline=str(b.get("headline", ""))[:52],
                    bullet=str(b.get("bullet", ""))[:95],
                    spoken_script=str(b.get("spoken_script", "")),
                    mood=_norm_mood(str(b.get("mood", "")), default_moods[i % len(default_moods)]),
                )
                for i, b in enumerate(obj["beats"][:4])
            ]
            bullets = [str(x).strip() for x in (obj.get("bullets") or []) if str(x).strip()][:3]
            cap = ensure_five_seo_hashtags(str(obj.get("caption", "")).strip(), title=str(obj["title"]).strip(), category=item.category)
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
    caption = "\n\n".join([pb["title"], pb["summary"], "\n".join(f"{n}. {b}" for n, b in enumerate(bullets, 1)), "คุณเคยลองสูตรนี้กับงานไหนบ้างครับ?", " ".join(tags[:5])])
    beats = [
        AIReelBeat("hook", _clean_cut(pb["category"].upper(), 20), _clean_cut(pb["title"], 72), _clean_cut(bullets[0], 95), f"{pb['title']}", mood="smug"),
        AIReelBeat("step1", "ขั้นแรก", _clean_cut(bullets[0], 60), "", bullets[0], mood="eye_roll"),
        AIReelBeat("step2", "ลองใช้จริง", _clean_cut(bullets[1], 55), _clean_cut(bullets[2], 95), f"{bullets[1]} และ {bullets[2]}", mood="shocked"),
        AIReelBeat("cta", "ตรวจผล", "ลองกับงานหนึ่งชิ้น", "เช็กข้อมูลกับต้นฉบับ", "ลองเทียบผลกับงานเดิมหนึ่งชิ้น ดูว่าประหยัดเวลาตรงไหน และจุดไหนยังต้องแก้เองครับ", mood="laughing"),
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

    # Morning (08:12): sharp witty "AI บ่นมนุษย์ + คำถามปลุกสมอง"
    # Midday (12:52): practical before/after Prompt trick playbook
    # Evening (20:14): provocative rant/question turning trending AI news into relatable debate
    if slot_mode == "afternoon_prompt":
        for pb in CURATED_PROMPT_PLAYBOOKS:
            if not is_topic_duplicate(pb["title"], pb["source_url"], posted_records=posted_records, fb_titles=fb_titles):
                return _playbook_to_post(pb)

    if slot_mode == "evening_news_rant" and key:
        for item in fetch_latest_ai_news():
            if not is_topic_duplicate(item.title, item.link, posted_records=posted_records, fb_titles=fb_titles):
                candidate = _news_to_post(item, key)
                if not is_topic_duplicate(candidate.title, candidate.source_url, posted_records=posted_records, fb_titles=fb_titles):
                    return candidate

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

    raise RuntimeError("No fresh AI topic available; refusing to repeat an episode")
