"""Modern Dark-Tech Photo Card (1080x1350) and Video Reel (1080x1920) renderer."""
from __future__ import annotations

import asyncio
import math
import subprocess
import wave
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import edge_tts
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

from engine.ai_content_writer import AILabPost

VOICE_NAME = "th-TH-NiwatNeural"


def _wrap_text(text: str, font: ImageFont.FreeTypeFont, max_w: int, max_lines: int = 3) -> list[str]:
    raw = " ".join((text or "").split())
    if not raw:
        return []
    lines: list[str] = []
    cur = ""
    i = 0
    while i < len(raw):
        ch = raw[i]
        if font.getlength(cur + ch) <= max_w:
            cur += ch
            i += 1
            continue
        sp = cur.rfind(" ")
        if sp > len(cur) // 2:
            lines.append(cur[:sp].strip())
            cur = cur[sp + 1 :] + ch
        else:
            lines.append(cur.strip())
            cur = ch
        i += 1
        if len(lines) >= max_lines - 1:
            rem = (cur + raw[i:]).strip()
            while rem and font.getlength(rem + "…") > max_w and len(rem) > 6:
                rem = rem[:-1]
            lines.append((rem + "…") if font.getlength(cur + raw[i:]) > max_w else rem)
            return lines[:max_lines]
    if cur.strip():
        lines.append(cur.strip())
    return lines[:max_lines]


def _draw_tech_grid_bg(w: int, h: int) -> Image.Image:
    bg = Image.new("RGBA", (w, h), (7, 11, 20, 255))
    draw = ImageDraw.Draw(bg)
    for x in range(0, w, 60):
        draw.line([(x, 0), (x, h)], fill=(22, 36, 62, 110), width=1)
    for y in range(0, h, 60):
        draw.line([(0, y), (w, y)], fill=(22, 36, 62, 110), width=1)
    return bg


def render_ai_photo_card(
    *,
    post: AILabPost,
    hero_photo: Path | None,
    fonts_dir: Path,
    output_path: Path,
) -> Path:
    """Renders a sleek Cyber-Slate 1080x1350 Facebook Photo Post card."""
    w, h = 1080, 1350
    canvas = _draw_tech_grid_bg(w, h)

    hero_h = 620
    if hero_photo and hero_photo.is_file():
        src = Image.open(hero_photo).convert("RGB")
        fitted = ImageOps.fit(src, (w, hero_h), method=Image.Resampling.LANCZOS).convert("RGBA")
        canvas.paste(fitted, (0, 0))
    else:
        hd = ImageDraw.Draw(canvas)
        for y in range(hero_h):
            t = y / hero_h
            hd.line([(0, y), (w, y)], fill=(int(18 + 20 * (1 - t)), int(38 + 40 * (1 - t)), 92, 255))

    grad = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    for y in range(hero_h):
        alpha = int(190 * (1 - y / 140)) if y < 140 else (20 if y < 340 else int(20 + 235 * (((y - 340) / max(1, hero_h - 340)) ** 1.35)))
        gd.line([(0, y), (w, y)], fill=(7, 11, 20, min(255, alpha)))
    canvas = Image.alpha_composite(canvas, grad)

    draw = ImageDraw.Draw(canvas)
    f_bold = ImageFont.truetype(str((fonts_dir / "Kanit-Bold.ttf").resolve()), 48)
    f_badge = ImageFont.truetype(str((fonts_dir / "Kanit-Bold.ttf").resolve()), 26)
    f_sum = ImageFont.truetype(str((fonts_dir / "Kanit-Medium.ttf").resolve()), 29)
    f_bul = ImageFont.truetype(str((fonts_dir / "Kanit-Medium.ttf").resolve()), 26)
    f_meta = ImageFont.truetype(str((fonts_dir / "Kanit-Medium.ttf").resolve()), 23)

    # Top electric-cyan category pill + date
    cat = (post.category or "AI DAILY LAB").strip()
    pw = int(f_badge.getlength(cat)) + 44
    draw.rounded_rectangle([54, 44, 54 + pw, 98], radius=12, fill=(14, 165, 233, 240))
    draw.text((76, 54), cat, font=f_badge, fill=(7, 11, 20, 255))

    today = datetime.now(ZoneInfo("Asia/Bangkok")).strftime("%d/%m/%Y")
    top_r = f"AI Daily Lab  •  {today}"
    draw.text((w - 54 - f_meta.getlength(top_r), 56), top_r, font=f_meta, fill=(125, 211, 252, 245))

    y_cur = 520
    for line in _wrap_text(post.title, f_bold, w - 108, max_lines=3):
        draw.text((56, y_cur + 3), line, font=f_bold, fill=(0, 0, 0, 200))
        draw.text((54, y_cur), line, font=f_bold, fill=(248, 250, 252, 255))
        y_cur += 62

    y_cur += 12
    for line in _wrap_text(post.summary, f_sum, w - 108, max_lines=3):
        draw.text((54, y_cur), line, font=f_sum, fill=(186, 230, 253, 245))
        y_cur += 39

    bullets = [b.strip() for b in (post.bullets or []) if b.strip()][:3]
    if bullets:
        ctop = max(y_cur + 22, 875)
        cbot = min(ctop + 340, h - 98)
        draw.rounded_rectangle([54, ctop, w - 54, cbot], radius=18, fill=(15, 23, 42, 245), outline=(56, 189, 248, 120), width=2)
        draw.rectangle([54, ctop + 16, 62, cbot - 16], fill=(56, 189, 248, 255))
        by = ctop + 24
        for b in bullets:
            for bl in _wrap_text(f"• {b}", f_bul, w - 148, max_lines=2):
                if by + 34 < cbot - 10:
                    draw.text((84, by), bl, font=f_bul, fill=(241, 245, 249, 255))
                    by += 35
            by += 10

    draw.line([(54, h - 78), (w - 54, h - 78)], fill=(56, 189, 248, 90), width=2)
    draw.text((54, h - 58), "AI Daily Lab  •  สรุปข่าว & เครื่องมือ AI ใช้งานจริง", font=f_meta, fill=(56, 189, 248, 245))
    src_txt = f"ที่มา: {post.source_name[:34]}"
    draw.text((w - 54 - f_meta.getlength(src_txt), h - 58), src_txt, font=f_meta, fill=(148, 163, 184, 240))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(output_path, "PNG", optimize=True)
    return output_path


def synthesize_thai_voice(text: str, out_wav: Path) -> float:
    """Synthesizes clean Thai narration WAV using Edge TTS."""
    mp3_path = out_wav.with_suffix(".mp3")

    async def _run() -> None:
        comm = edge_tts.Communicate(text, VOICE_NAME, rate="+6%")
        await comm.save(str(mp3_path))

    asyncio.run(_run())
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(mp3_path), "-ar", "44100", "-ac", "2", str(out_wav)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    mp3_path.unlink(missing_ok=True)
    dur = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(out_wav)],
        text=True,
    ).strip()
    return float(dur)


def generate_ambient_synth(duration_sec: float, out_wav: Path) -> None:
    sr = 44100
    n = int(sr * max(1.0, duration_sec))
    t = np.linspace(0.0, duration_sec, n, endpoint=False, dtype=np.float32)
    pad = (
        0.35 * np.sin(2 * math.pi * 110.0 * t)
        + 0.25 * np.sin(2 * math.pi * 164.81 * t)
        + 0.20 * np.sin(2 * math.pi * 220.0 * t)
    ) * (0.65 + 0.35 * np.sin(2 * math.pi * 0.18 * t))
    pcm = np.clip(pad * 2600.0, -32767, 32767).astype(np.int16)
    stereo = np.stack([pcm, pcm], axis=1)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(stereo.tobytes())


def render_ai_reel(
    *,
    post: AILabPost,
    hero_photo: Path | None,
    fonts_dir: Path,
    work_dir: Path,
    output_path: Path,
) -> tuple[Path, float]:
    """Renders a 1080x1920 vertical dark-tech AI Reel with smooth beat transitions."""
    w, h = 1080, 1920
    f_bold = ImageFont.truetype(str((fonts_dir / "Kanit-Bold.ttf").resolve()), 56)
    f_tag = ImageFont.truetype(str((fonts_dir / "Kanit-Bold.ttf").resolve()), 28)
    f_sub = ImageFont.truetype(str((fonts_dir / "Kanit-Medium.ttf").resolve()), 36)
    f_brand = ImageFont.truetype(str((fonts_dir / "Kanit-Bold.ttf").resolve()), 30)

    clip_paths: list[Path] = []
    voice_paths: list[Path] = []
    total_dur = 0.0

    for idx, beat in enumerate(post.beats):
        wav = work_dir / f"beat_{idx:02d}.wav"
        dur = synthesize_thai_voice(beat.spoken_script, wav)
        total_dur += dur
        voice_paths.append(wav)

        # Render beat frame PNG
        canvas = _draw_tech_grid_bg(w, h)
        if hero_photo and hero_photo.is_file():
            hero_box = ImageOps.fit(Image.open(hero_photo).convert("RGB"), (940, 520), method=Image.Resampling.LANCZOS).convert("RGBA")
            canvas.paste(hero_box, (70, 320))
        d = ImageDraw.Draw(canvas)
        d.text((70, 96), "AI DAILY LAB", font=f_brand, fill=(56, 189, 248, 255))

        tw = int(f_tag.getlength(beat.tag)) + 44
        d.rounded_rectangle([70, 175, 70 + tw, 232], radius=12, fill=(14, 165, 233, 255))
        d.text((92, 185), beat.tag, font=f_tag, fill=(7, 11, 20, 255))

        d.rounded_rectangle([68, 880, 1012, 1480], radius=24, fill=(15, 23, 42, 242), outline=(56, 189, 248, 150), width=3)
        hy = 925
        for hl in _wrap_text(beat.headline or post.title, f_bold, 860, max_lines=3):
            d.text((104, hy), hl, font=f_bold, fill=(248, 250, 252, 255))
            hy += 72

        sy = max(hy + 26, 1150)
        for sl in _wrap_text(beat.bullet or beat.spoken_script, f_sub, 860, max_lines=4):
            d.text((104, sy), sl, font=f_sub, fill=(186, 230, 253, 255))
            sy += 50

        d.rounded_rectangle([90, 1545, 990, 1665], radius=20, fill=(2, 132, 199, 230))
        sub_lines = _wrap_text(beat.spoken_script, ImageFont.truetype(str((fonts_dir / "Kanit-Medium.ttf").resolve()), 30), 840, max_lines=2)
        cy = 1565
        for sline in sub_lines:
            d.text((120, cy), sline, font=ImageFont.truetype(str((fonts_dir / "Kanit-Medium.ttf").resolve()), 30), fill=(255, 255, 255, 255))
            cy += 40

        frame_png = work_dir / f"frame_{idx:02d}.png"
        canvas.convert("RGB").save(frame_png, "PNG")
        clip_mp4 = work_dir / f"clip_{idx:02d}.mp4"
        fps = 24
        frames_n = max(24, int((dur + 0.15) * fps))
        vf_motion = (
            f"scale=1160:-1,"
            f"zoompan=z='min(zoom+0.0009,1.07)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            f"d={frames_n}:s=1080x1920:fps={fps},format=yuv420p"
        )
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(frame_png),
                "-i", str(wav), "-vf", vf_motion,
                "-c:v", "libx264", "-preset", "veryfast", "-r", str(fps),
                "-c:a", "aac", "-shortest", str(clip_mp4),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        clip_paths.append(clip_mp4)

    concat_txt = work_dir / "concat.txt"
    concat_txt.write_text("".join(f"file '{p}'\n" for p in clip_paths), encoding="utf-8")
    merged_mp4 = work_dir / "merged.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(merged_mp4)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    bgm_wav = work_dir / "bgm.wav"
    generate_ambient_synth(total_dur + 2.0, bgm_wav)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(merged_mp4), "-i", str(bgm_wav),
            "-filter_complex", "[0:a]volume=1.0[va];[1:a]volume=0.14[ba];[va][ba]amix=inputs=2:duration=first:dropout_transition=2[aout]",
            "-map", "0:v", "-map", "[aout]", "-c:v", "copy", "-c:a", "aac", "-shortest", str(output_path),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return output_path, round(total_dur, 1)
