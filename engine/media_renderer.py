"""Modern Dark-Tech Photo Card (1080x1350) and Shake-Free 30fps Motion Reel (1080x1920) renderer."""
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
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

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
    """Draws a crisp midnight-slate cyber backdrop with subtle radial cyan/indigo glow."""
    bg = Image.new("RGBA", (w, h), (6, 10, 20, 255))
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    # Soft atmospheric radial glows (top-right cyan, mid-left indigo)
    gd.ellipse([w - 640, -180, w + 260, 720], fill=(14, 165, 233, 46))
    gd.ellipse([-260, int(h * 0.36), 540, int(h * 0.36) + 800], fill=(79, 70, 229, 36))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=95))
    bg = Image.alpha_composite(bg, glow)

    grid = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(grid)
    for x in range(0, w, 64):
        draw.line([(x, 0), (x, h)], fill=(30, 58, 95, 58), width=1)
    for y in range(0, h, 64):
        draw.line([(0, y), (w, y)], fill=(30, 58, 95, 58), width=1)
    return Image.alpha_composite(bg, grid)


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
        gd.line([(0, y), (w, y)], fill=(6, 10, 20, min(255, alpha)))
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


def _rounded_mask(size: tuple[int, int], radius: int) -> Image.Image:
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, size[0], size[1]], radius=radius, fill=255)
    return mask


def _extract_frame_envelopes(wav_path: Path, frame_count: int, fps: int) -> np.ndarray:
    """Computes smoothed 0..1 audio energy envelope per video frame for crisp equalizer motion."""
    if frame_count <= 0:
        return np.zeros(1, dtype=np.float32)
    try:
        with wave.open(str(wav_path), "rb") as wf:
            sr = wf.getframerate()
            ch = wf.getnchannels()
            raw = wf.readframes(wf.getnframes())
        samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        if ch > 1:
            samples = samples.reshape(-1, ch).mean(axis=1)
    except Exception:
        return np.full(frame_count, 0.35, dtype=np.float32)

    spf = max(1, int(sr / fps))
    env = np.zeros(frame_count, dtype=np.float32)
    for i in range(frame_count):
        s0 = i * spf
        s1 = min(len(samples), s0 + spf)
        if s1 > s0:
            env[i] = float(np.sqrt(np.mean(samples[s0:s1] ** 2)))
    peak = float(np.max(env)) if env.size else 1.0
    if peak > 1e-4:
        env = np.clip(env / (peak * 0.72), 0.08, 1.0)
    else:
        env[:] = 0.15
    # Temporal smoothing so equalizer bars glide smoothly without flicker
    smooth = np.copy(env)
    for i in range(1, frame_count):
        smooth[i] = 0.55 * smooth[i - 1] + 0.45 * env[i]
    return smooth


def _build_hero_stage(
    *,
    stage_w: int,
    stage_h: int,
    beat_idx: int,
    total_beats: int,
    post: AILabPost,
    hero_photo: Path | None,
    f_tag: ImageFont.FreeTypeFont,
    f_body: ImageFont.FreeTypeFont,
    f_small: ImageFont.FreeTypeFont,
) -> Image.Image:
    """Builds a steady, crisp rounded media stage: alternating real photography & AI Terminal UI cards."""
    stage = Image.new("RGBA", (stage_w, stage_h), (11, 18, 34, 255))
    beat = post.beats[beat_idx]
    use_photo = bool(hero_photo and hero_photo.is_file()) and (beat_idx % 2 == 0)

    if use_photo and hero_photo is not None:
        src = Image.open(hero_photo).convert("RGB")
        # Gentle focal shift per photo beat (static crop — zero pixel-jitter zoompan)
        centering = (0.5, 0.42) if beat_idx == 0 else (0.5, 0.58)
        fitted = ImageOps.fit(src, (stage_w, stage_h), method=Image.Resampling.LANCZOS, centering=centering).convert("RGBA")
        stage.paste(fitted, (0, 0))
        overlay = Image.new("RGBA", (stage_w, stage_h), (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        for y in range(stage_h):
            top_a = int(115 * (1 - y / 90)) if y < 90 else 0
            bot_a = int(190 * ((y - (stage_h - 170)) / 170)) if y > stage_h - 170 else 0
            od.line([(0, y), (stage_w, y)], fill=(6, 10, 20, max(top_a, bot_a)))
        stage = Image.alpha_composite(stage, overlay)
    else:
        # Sleek AI Terminal / Chat Showcase card inside the media viewport
        sd = ImageDraw.Draw(stage)
        for y in range(stage_h):
            t = y / stage_h
            sd.line([(0, y), (stage_w, y)], fill=(int(12 + 10 * t), int(22 + 14 * t), int(46 + 24 * t), 255))
        # Subtle glow accent
        glow = Image.new("RGBA", (stage_w, stage_h), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse([stage_w - 380, -80, stage_w + 120, 420], fill=(14, 165, 233, 55))
        stage = Image.alpha_composite(stage, glow.filter(ImageFilter.GaussianBlur(radius=50)))
        sd = ImageDraw.Draw(stage)

        # Window chrome top bar
        sd.rectangle([0, 0, stage_w, 56], fill=(15, 23, 42, 235))
        sd.line([(0, 56), (stage_w, 56)], fill=(56, 189, 248, 90), width=2)
        for ci, col in enumerate(((239, 68, 68, 255), (245, 158, 11, 255), (34, 197, 94, 255))):
            cx = 30 + ci * 26
            sd.ellipse([cx - 8, 20, cx + 8, 36], fill=col)
        win_title = f"ai-daily-lab://episode-{beat_idx + 1:02d}"
        sd.text((118, 14), win_title, font=f_small, fill=(148, 163, 184, 240))

        # Prompt/Response mock UI cards inside terminal (distinct from main card to avoid repetition)
        prompt_text = post.title
        alt_bullets = [b.strip() for b in (post.bullets or []) if b.strip() and b.strip() != (beat.bullet or "").strip()]
        reply_text = alt_bullets[beat_idx % len(alt_bullets)] if alt_bullets else post.summary
        sd.rounded_rectangle([36, 76, stage_w - 36, 206], radius=16, fill=(22, 34, 58, 245), outline=(56, 189, 248, 110), width=2)
        sd.text((58, 88), "HUMAN PROMPT", font=f_small, fill=(56, 189, 248, 255))
        py = 120
        for pl in _wrap_text(prompt_text, f_body, stage_w - 116, max_lines=2):
            sd.text((58, py), pl, font=f_body, fill=(241, 245, 249, 255))
            py += 38

        sd.rounded_rectangle([36, 224, stage_w - 36, 408], radius=16, fill=(8, 47, 73, 210), outline=(14, 165, 233, 180), width=2)
        sd.text((58, 236), f"AI INSIGHT • STEP {beat_idx + 1}/{total_beats}", font=f_small, fill=(125, 211, 252, 255))
        ry = 270
        for rl in _wrap_text(reply_text, f_body, stage_w - 116, max_lines=3):
            sd.text((58, ry), rl, font=f_body, fill=(248, 250, 252, 255))
            ry += 40

    # Crisp glass pill badge in bottom-left of stage
    sd = ImageDraw.Draw(stage)
    badge_txt = f"CHAPTER {beat_idx + 1:02d}/{total_beats:02d}  •  {beat.tag}"
    bw = int(f_tag.getlength(badge_txt)) + 36
    sd.rounded_rectangle([24, stage_h - 68, 24 + bw, stage_h - 20], radius=12, fill=(6, 10, 20, 215), outline=(56, 189, 248, 175), width=2)
    sd.text((42, stage_h - 60), badge_txt, font=f_tag, fill=(125, 211, 252, 255))

    # Apply rounded corners + cyan border frame cleanly
    mask = _rounded_mask((stage_w, stage_h), radius=28)
    framed = Image.new("RGBA", (stage_w, stage_h), (0, 0, 0, 0))
    framed.paste(stage, (0, 0), mask)
    ImageDraw.Draw(framed).rounded_rectangle(
        [1, 1, stage_w - 2, stage_h - 2],
        radius=28,
        outline=(56, 189, 248, 165),
        width=3,
    )
    return framed


def _compose_static_beat_frame(
    *,
    post: AILabPost,
    beat_idx: int,
    hero_photo: Path | None,
    fonts_dir: Path,
) -> Image.Image:
    """Renders one razor-sharp 1080x1920 static beat canvas (waveform & progress bar overlaid per frame)."""
    w, h = 1080, 1920
    canvas = _draw_tech_grid_bg(w, h)
    beat = post.beats[beat_idx]
    total_beats = len(post.beats)

    f_brand = ImageFont.truetype(str((fonts_dir / "Kanit-Bold.ttf").resolve()), 30)
    f_step = ImageFont.truetype(str((fonts_dir / "Kanit-Bold.ttf").resolve()), 24)
    f_tag = ImageFont.truetype(str((fonts_dir / "Kanit-Bold.ttf").resolve()), 25)
    f_stage_body = ImageFont.truetype(str((fonts_dir / "Kanit-Medium.ttf").resolve()), 28)
    f_stage_small = ImageFont.truetype(str((fonts_dir / "Kanit-Medium.ttf").resolve()), 21)
    f_bold = ImageFont.truetype(str((fonts_dir / "Kanit-Bold.ttf").resolve()), 52)
    f_sub = ImageFont.truetype(str((fonts_dir / "Kanit-Medium.ttf").resolve()), 34)
    f_cap = ImageFont.truetype(str((fonts_dir / "Kanit-Medium.ttf").resolve()), 29)
    f_meta = ImageFont.truetype(str((fonts_dir / "Kanit-Medium.ttf").resolve()), 23)

    d = ImageDraw.Draw(canvas)

    # 1. Top Header Bar (y=72..140)
    d.rounded_rectangle([68, 72, 120, 124], radius=14, fill=(14, 165, 233, 255))
    d.text((82, 79), "AI", font=f_brand, fill=(6, 10, 20, 255))
    d.text((136, 80), "AI DAILY LAB", font=f_brand, fill=(248, 250, 252, 255))

    # Step indicators (top row right-aligned below header OR crisp pills at y=162)
    pill_x = 68
    for i in range(total_beats):
        active = i == beat_idx
        passed = i < beat_idx
        lbl = f"0{i + 1}"
        pw = 72
        bg_c = (14, 165, 233, 255) if active else ((14, 165, 233, 75) if passed else (15, 23, 42, 220))
        fg_c = (6, 10, 20, 255) if active else ((186, 230, 253, 255) if passed else (100, 116, 139, 255))
        bd_c = (56, 189, 248, 255) if (active or passed) else (51, 65, 85, 200)
        d.rounded_rectangle([pill_x, 160, pill_x + pw, 208], radius=14, fill=bg_c, outline=bd_c, width=2)
        tw = f_step.getlength(lbl)
        d.text((pill_x + (pw - tw) / 2, 168), lbl, font=f_step, fill=fg_c)
        pill_x += pw + 14

    cat_txt = (post.category or "AI DAILY LAB").strip()
    cat_w = int(f_step.getlength(cat_txt)) + 36
    d.rounded_rectangle([w - 68 - cat_w, 160, w - 68, 208], radius=14, fill=(15, 23, 42, 230), outline=(56, 189, 248, 150), width=2)
    d.text((w - 68 - cat_w + 18, 168), cat_txt, font=f_step, fill=(125, 211, 252, 255))

    # 2. Hero Media Stage (y=248..748) — rock steady, zero pixel jitter
    stage = _build_hero_stage(
        stage_w=944,
        stage_h=500,
        beat_idx=beat_idx,
        total_beats=total_beats,
        post=post,
        hero_photo=hero_photo,
        f_tag=f_tag,
        f_body=f_stage_body,
        f_small=f_stage_small,
    )
    canvas.alpha_composite(stage, (68, 248))

    # 3. Main Content Glass Card (y=784..1390)
    d = ImageDraw.Draw(canvas)
    d.rounded_rectangle(
        [68, 784, 1012, 1390],
        radius=28,
        fill=(13, 21, 38, 242),
        outline=(56, 189, 248, 145),
        width=3,
    )
    # Left glowing vertical stripe
    d.rounded_rectangle([68, 824, 78, 1350], radius=5, fill=(14, 165, 233, 255))

    # Beat Tag Pill inside card
    tag_txt = (beat.tag or "AI DAILY LAB").strip()
    tw = int(f_tag.getlength(tag_txt)) + 38
    d.rounded_rectangle([108, 822, 108 + tw, 872], radius=12, fill=(14, 165, 233, 40), outline=(56, 189, 248, 200), width=2)
    d.text((127, 830), tag_txt, font=f_tag, fill=(56, 189, 248, 255))

    hy = 900
    for hl in _wrap_text(beat.headline or post.title, f_bold, 868, max_lines=3):
        d.text((108, hy), hl, font=f_bold, fill=(248, 250, 252, 255))
        hy += 68

    d.line([(108, max(hy + 14, 1110)), (968, max(hy + 14, 1110))], fill=(56, 189, 248, 65), width=2)
    sy = max(hy + 38, 1134)
    for sl in _wrap_text(beat.bullet or beat.spoken_script, f_sub, 868, max_lines=4):
        d.text((108, sy), sl, font=f_sub, fill=(186, 230, 253, 255))
        sy += 48

    # 4. Crisp Spoken Caption Pill (y=1426..1582, safely above Reels bottom controls)
    d.rounded_rectangle(
        [68, 1426, 1012, 1582],
        radius=22,
        fill=(10, 42, 74, 235),
        outline=(56, 189, 248, 175),
        width=2,
    )
    sub_lines = _wrap_text(beat.spoken_script, f_cap, 876, max_lines=3)
    cy = 1448 if len(sub_lines) >= 3 else 1464
    for sline in sub_lines:
        lw = f_cap.getlength(sline)
        d.text(((w - lw) / 2, cy), sline, font=f_cap, fill=(255, 255, 255, 255))
        cy += 40

    # 5. Subtle source credit above bottom progress zone
    foot = "AI Daily Lab  •  ข่าว AI & ทริคใช้งานจริง"
    d.text((68, 1618), foot, font=f_meta, fill=(148, 163, 184, 215))

    return canvas.convert("RGB")


def _render_waveform_strip(level: float, frame_idx: int, width: int = 290, height: int = 44) -> np.ndarray:
    """Renders 18 crisp animated cyan voice-waveform pills smoothly reacting to audio RMS."""
    im = Image.new("RGB", (width, height), (6, 10, 20))
    d = ImageDraw.Draw(im)
    # Match grid lines softly behind top-right strip
    for gx in range(28, width, 64):
        d.line([(gx, 0), (gx, height)], fill=(18, 32, 56), width=1)
    n_bars = 18
    gap = 6
    bar_w = (width - (n_bars - 1) * gap) // n_bars
    cy = height // 2
    for b in range(n_bars):
        wave_mod = 0.55 + 0.45 * math.sin(frame_idx * 0.24 + b * 0.65)
        h_frac = min(1.0, max(0.16, level * wave_mod * 1.15))
        bh = max(6, int(h_frac * (height - 8)))
        x0 = b * (bar_w + gap)
        y0 = cy - bh // 2
        col = (56, 189, 248) if level > 0.22 else (30, 88, 130)
        d.rounded_rectangle([x0, y0, x0 + bar_w, y0 + bh], radius=bar_w // 2, fill=col)
    return np.asarray(im, dtype=np.uint8)


def render_ai_reel(
    *,
    post: AILabPost,
    hero_photo: Path | None,
    fonts_dir: Path,
    work_dir: Path,
    output_path: Path,
) -> tuple[Path, float]:
    """Renders a 1080x1920 @ 30fps shake-free Dark-Tech AI Reel with voice-synced waveform & smooth crossfades."""
    w, h = 1080, 1920
    fps = 30
    fade_frames = 9  # 0.30s silky crossfade between beats

    voice_paths: list[Path] = []
    voice_durs: list[float] = []
    beat_arrays: list[np.ndarray] = []
    beat_envs: list[np.ndarray] = []

    for idx, beat in enumerate(post.beats):
        wav = work_dir / f"beat_{idx:02d}.wav"
        dur = synthesize_thai_voice(beat.spoken_script, wav)
        voice_paths.append(wav)
        voice_durs.append(dur)

        beat_im = _compose_static_beat_frame(
            post=post,
            beat_idx=idx,
            hero_photo=hero_photo,
            fonts_dir=fonts_dir,
        )
        beat_arrays.append(np.asarray(beat_im, dtype=np.uint8))

        n_frames = max(fps, int(round((dur + (0.12 if idx < len(post.beats) - 1 else 0.35)) * fps)))
        beat_envs.append(_extract_frame_envelopes(wav, n_frames, fps))

    # Build unified narration WAV cleanly synced to beat durations
    concat_wav = work_dir / "voice_concat.wav"
    concat_txt = work_dir / "audio_concat.txt"
    # Pad tiny trailing breath matching video frame alignment
    aligned_wavs: list[Path] = []
    for idx, (wav, env) in enumerate(zip(voice_paths, beat_envs)):
        seg_dur = len(env) / fps
        pad_wav = work_dir / f"beat_aligned_{idx:02d}.wav"
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error", "-i", str(wav),
                "-af", f"apad=whole_dur={seg_dur:.4f}",
                "-ar", "44100", "-ac", "2", str(pad_wav),
            ],
            check=True,
        )
        aligned_wavs.append(pad_wav)

    concat_txt.write_text("".join(f"file '{p.resolve()}'\n" for p in aligned_wavs), encoding="utf-8")
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c:a", "pcm_s16le", str(concat_wav)],
        check=True,
    )

    total_frames = sum(len(e) for e in beat_envs)
    total_dur = total_frames / fps

    bgm_wav = work_dir / "bgm.wav"
    generate_ambient_synth(total_dur + 1.5, bgm_wav)
    mixed_wav = work_dir / "mixed_audio.wav"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-i", str(concat_wav), "-i", str(bgm_wav),
            "-filter_complex", "[0:a]volume=1.0[va];[1:a]volume=0.12[ba];[va][ba]amix=inputs=2:duration=first:dropout_transition=2[aout]",
            "-map", "[aout]", "-ar", "44100", "-ac", "2", str(mixed_wav),
        ],
        check=True,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg_cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", f"{w}x{h}", "-framerate", str(fps), "-i", "-",
        "-i", str(mixed_wav),
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.0",
        "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
        "-shortest", "-movflags", "+faststart",
        str(output_path),
    ]
    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None

    # Stream raw RGB24 frames cleanly: zero zoompan jitter, smooth beat crossfades, live waveform & progress bar
    wx0, wy0, ww, wh = w - 68 - 290, 76, 290, 44
    bar_y0, bar_y1 = 1662, 1670
    bar_x0, bar_x1 = 68, w - 68

    global_frame = 0
    for b_idx, (arr, env) in enumerate(zip(beat_arrays, beat_envs)):
        prev_arr = beat_arrays[b_idx - 1] if b_idx > 0 else None
        n_f = len(env)
        for f_i in range(n_f):
            if prev_arr is not None and f_i < fade_frames:
                alpha = (f_i + 1) / (fade_frames + 1)
                frame = ((1.0 - alpha) * prev_arr + alpha * arr).astype(np.uint8)
            else:
                frame = arr.copy()

            # Dynamic voice-synced cyan waveform in top-right header
            wf_strip = _render_waveform_strip(float(env[f_i]), global_frame, width=ww, height=wh)
            frame[wy0 : wy0 + wh, wx0 : wx0 + ww] = wf_strip

            # Smooth timeline progress bar under caption zone
            frame[bar_y0:bar_y1, bar_x0:bar_x1] = (24, 38, 66)
            prog = min(1.0, (global_frame + 1) / max(1, total_frames))
            fill_x = bar_x0 + int((bar_x1 - bar_x0) * prog)
            if fill_x > bar_x0:
                frame[bar_y0:bar_y1, bar_x0:fill_x] = (56, 189, 248)

            proc.stdin.write(frame.tobytes())
            global_frame += 1

    proc.stdin.close()
    ret = proc.wait()
    if ret != 0:
        raise RuntimeError(f"ffmpeg video pipe exited with code {ret}")

    return output_path, round(total_dur, 1)
