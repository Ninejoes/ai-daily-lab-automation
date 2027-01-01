"""AI Daily Lab renderer: 30fps Animated Cartoon AI Robot ('AI บ่นมนุษย์') Reels & Photo Cards.

For rant/comedy content (`AI บ่นมนุษย์`), renders a lively, expressive 2D vector cartoon robot
with true 30fps animation:
- Audio-envelope-driven lip-sync mouth (closed / small / medium / shout / tongue & teeth)
- Natural auto-blinking eyes & mood-specific pupils/eyebrows (eye roll, angry glare, shock, smug, laugh)
- Articulated arm choreography per mood (waving furiously, facepalm, shrugging, hands on hips, belly laugh)
- Bouncy breathing body motion, swaying spring antenna, pulsing chest voice-meter
- Pure-vector comic FX (ear steam puffs, red anger vein, '!' marks, sweat drop, twinkling stars, laugh tears)
- Human-like Gemini 3.8 Flash TTS ('Puck' witty sarcastic bot voice) with Edge-TTS fallback
- Upbeat playful chiptune/lo-fi synth groove BGM (pure numpy, zero copyright risk)

For non-rant news photo posts, preserves the sleek Dark-Tech Cyber-Slate card layout.
"""
from __future__ import annotations

import asyncio
import base64
import logging
import math
import os
import subprocess
import time
import wave
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import edge_tts
import numpy as np
import requests
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from engine.ai_content_writer import AILabPost

logger = logging.getLogger(__name__)
VOICE_NAME = "th-TH-NiwatNeural"
GEMINI_TTS_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/interactions"
GEMINI_TTS_VOICE = "Puck"

_LEADING_VOWELS = frozenset("เแโใไ")
_COMBINING_MARKS = frozenset(
    "\u0e30\u0e31\u0e32\u0e33\u0e34\u0e35\u0e36\u0e37\u0e38\u0e39\u0e3a"
    "\u0e45\u0e46\u0e47\u0e48\u0e49\u0e4a\u0e4b\u0e4c\u0e4d\u0e4e"
)

# Mood-specific color themes, backdrop hues, accents, and Thai reaction chips
MOOD_THEMES: dict[str, dict[str, object]] = {
    "angry_rant": {
        "bg_top": (48, 16, 28),
        "bg_bot": (22, 10, 20),
        "burst": (239, 68, 68),
        "accent": (251, 113, 133),
        "accent2": (251, 146, 60),
        "eye": (255, 90, 95),
        "chip": "บ่นแรง!",
        "speed_lines": True,
    },
    "eye_roll": {
        "bg_top": (20, 28, 62),
        "bg_bot": (10, 14, 34),
        "burst": (56, 189, 248),
        "accent": (56, 189, 248),
        "accent2": (167, 139, 250),
        "eye": (56, 224, 255),
        "chip": "เห้อ...มนุษย์",
        "speed_lines": False,
    },
    "shocked": {
        "bg_top": (36, 26, 10),
        "bg_bot": (16, 14, 28),
        "burst": (250, 204, 21),
        "accent": (250, 204, 21),
        "accent2": (251, 146, 60),
        "eye": (254, 240, 138),
        "chip": "ห๊ะ?! จริงดิ!",
        "speed_lines": True,
    },
    "facepalm": {
        "bg_top": (22, 28, 46),
        "bg_bot": (12, 16, 28),
        "burst": (129, 140, 248),
        "accent": (165, 180, 252),
        "accent2": (96, 165, 250),
        "eye": (147, 197, 253),
        "chip": "ท้อใจแทน CPU",
        "speed_lines": False,
    },
    "smug": {
        "bg_top": (12, 42, 42),
        "bg_bot": (8, 18, 28),
        "burst": (45, 212, 191),
        "accent": (45, 212, 191),
        "accent2": (250, 204, 21),
        "eye": (52, 245, 206),
        "chip": "รู้ทันหรอก!",
        "speed_lines": False,
    },
    "laughing": {
        "bg_top": (50, 18, 52),
        "bg_bot": (18, 12, 34),
        "burst": (236, 72, 153),
        "accent": (244, 114, 182),
        "accent2": (253, 224, 71),
        "eye": (251, 191, 36),
        "chip": "ขำไม่ไหวแล้ว!",
        "speed_lines": False,
    },
}


def _theme(mood: str) -> dict[str, object]:
    return MOOD_THEMES.get(mood, MOOD_THEMES["eye_roll"])


def _segment_thai_tokens(text: str) -> list[str]:
    """Segments Thai text cleanly without splitting combining marks or leading vowels."""
    raw = " ".join((text or "").split())
    if not raw:
        return []
    try:
        from pythainlp.tokenize import word_tokenize  # type: ignore

        return [tok for tok in word_tokenize(raw, engine="newmm") if tok]
    except Exception:
        pass
    # Lightweight cluster-safe fallback when pythainlp is absent
    tokens: list[str] = []
    i = 0
    while i < len(raw):
        ch = raw[i]
        if ch == " ":
            tokens.append(" ")
            i += 1
            continue
        cluster = ch
        i += 1
        if ch in _LEADING_VOWELS and i < len(raw) and raw[i] != " ":
            cluster += raw[i]
            i += 1
        while i < len(raw) and raw[i] in _COMBINING_MARKS:
            cluster += raw[i]
            i += 1
        tokens.append(cluster)
    return tokens


def _wrap_text(text: str, font: ImageFont.FreeTypeFont, max_w: int, max_lines: int = 3) -> list[str]:
    tokens = _segment_thai_tokens(text)
    if not tokens:
        return []
    lines: list[str] = []
    cur = ""
    idx = 0
    while idx < len(tokens):
        tok = tokens[idx]
        if not cur and tok == " ":
            idx += 1
            continue
        candidate = cur + tok
        if font.getlength(candidate) <= max_w or not cur:
            cur = candidate
            idx += 1
            continue
        # Never strand lone trailing punctuation (e.g. '!', '?', '…', ')') onto a new line
        if tok.strip() in ("!", "?", "ๆ", "ฯ", ")", "]", "”", "'", '"', ".", ",") and font.getlength(cur + tok) <= max_w * 1.06:
            cur += tok
            idx += 1
            continue
        # Prefer breaking at the last whitespace inside cur so Thai words stay intact
        sp = cur.rfind(" ")
        if sp > len(cur) // 2 and len(cur[:sp].strip()) >= 6:
            lines.append(cur[:sp].rstrip())
            cur = (cur[sp + 1 :] + tok).lstrip()
        else:
            lines.append(cur.rstrip())
            cur = "" if tok == " " else tok
        idx += 1
        if len(lines) >= max_lines - 1:
            rem = (cur + "".join(tokens[idx:])).strip()
            if font.getlength(rem) > max_w:
                trimmed = rem
                while len(trimmed) > 6 and font.getlength(trimmed + "…") > max_w:
                    trimmed = trimmed[:-1]
                    while trimmed and trimmed[-1] in _LEADING_VOWELS:
                        trimmed = trimmed[:-1]
                lines.append(trimmed.rstrip() + "…")
            elif rem:
                lines.append(rem)
            return lines[:max_lines]
    if cur.strip():
        lines.append(cur.strip())
    return lines[:max_lines]


def _draw_tech_grid_bg(w: int, h: int) -> Image.Image:
    """Draws a crisp midnight-slate cyber backdrop with subtle radial cyan/indigo glow."""
    bg = Image.new("RGBA", (w, h), (6, 10, 20, 255))
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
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


def _draw_comic_backdrop(w: int, h: int, mood: str, floor_y: int = 1185) -> Image.Image:
    """Vibrant comic-studio gradient backdrop with halftone dots & spotlight glow."""
    th = _theme(mood)
    top_c: tuple[int, int, int] = th["bg_top"]  # type: ignore[assignment]
    bot_c: tuple[int, int, int] = th["bg_bot"]  # type: ignore[assignment]
    burst: tuple[int, int, int] = th["burst"]  # type: ignore[assignment]
    accent2: tuple[int, int, int] = th["accent2"]  # type: ignore[assignment]
    spot_cy = floor_y - 255

    # Fast vertical gradient via numpy
    y = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None, None]
    t0 = np.array(top_c, dtype=np.float32)[None, None, :]
    t1 = np.array(bot_c, dtype=np.float32)[None, None, :]
    rgb = np.clip(t0 * (1.0 - y) + t1 * y, 0, 255).astype(np.uint8)
    rgb = np.broadcast_to(rgb, (h, w, 3)).copy()
    canvas = Image.fromarray(rgb, mode="RGB").convert("RGBA")

    # Soft radial spotlight behind robot center
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([w // 2 - 460, spot_cy - 430, w // 2 + 460, spot_cy + 430], fill=(*burst, 72))
    gd.ellipse([w // 2 - 280, spot_cy - 270, w // 2 + 280, spot_cy + 270], fill=(*accent2, 48))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=90))
    canvas = Image.alpha_composite(canvas, glow)

    # Subtle comic halftone dots grid
    dots = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dd = ImageDraw.Draw(dots)
    step = 48
    for row, yy in enumerate(range(16, h, step)):
        off = step // 2 if row % 2 else 0
        for xx in range(off, w, step):
            dist = math.hypot(xx - w / 2, yy - spot_cy)
            r = 4 if dist > 480 else (2 if dist > 300 else 1)
            alpha = 40 if dist > 480 else 20
            dd.ellipse([xx - r, yy - r, xx + r, yy + r], fill=(*burst, alpha))
    canvas = Image.alpha_composite(canvas, dots)

    # Stage floor ellipse cleanly anchored beneath robot feet
    floor = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    fd = ImageDraw.Draw(floor)
    fh = 155 if h >= 1600 else 96
    fw = 440 if h >= 1600 else 300
    fd.ellipse([w // 2 - fw, floor_y, w // 2 + fw, floor_y + fh], fill=(*burst, 36), outline=(*burst, 92), width=3)
    return Image.alpha_composite(canvas, floor)


def _star_points(cx: float, cy: float, r_out: float, r_in: float, n: int = 4, rot: float = 0.0) -> list[tuple[float, float]]:
    pts: list[tuple[float, float]] = []
    for i in range(n * 2):
        r = r_out if i % 2 == 0 else r_in
        a = rot + i * math.pi / n
        pts.append((cx + math.cos(a) * r, cy + math.sin(a) * r))
    return pts


def _draw_capsule_limb(
    d: ImageDraw.ImageDraw,
    p0: tuple[float, float],
    p1: tuple[float, float],
    width: float,
    fill: tuple[int, int, int, int],
    outline: tuple[int, int, int, int],
    border: float = 7.0,
) -> None:
    """Draws a smooth comic-inked capsule segment between two points."""
    x0, y0 = p0
    x1, y1 = p1
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy)
    if length < 1e-3:
        r = width / 2 + border
        d.ellipse([x0 - r, y0 - r, x0 + r, y0 + r], fill=outline)
        ri = width / 2
        d.ellipse([x0 - ri, y0 - ri, x0 + ri, y0 + ri], fill=fill)
        return
    nx, ny = -dy / length, dx / length
    # Outer ink
    ro = width / 2 + border
    poly_o = [
        (x0 + nx * ro, y0 + ny * ro),
        (x1 + nx * ro, y1 + ny * ro),
        (x1 - nx * ro, y1 - ny * ro),
        (x0 - nx * ro, y0 - ny * ro),
    ]
    d.polygon(poly_o, fill=outline)
    d.ellipse([x0 - ro, y0 - ro, x0 + ro, y0 + ro], fill=outline)
    d.ellipse([x1 - ro, y1 - ro, x1 + ro, y1 + ro], fill=outline)
    # Inner fill
    ri = width / 2
    poly_i = [
        (x0 + nx * ri, y0 + ny * ri),
        (x1 + nx * ri, y1 + ny * ri),
        (x1 - nx * ri, y1 - ny * ri),
        (x0 - nx * ri, y0 - ny * ri),
    ]
    d.polygon(poly_i, fill=fill)
    d.ellipse([x0 - ri, y0 - ri, x0 + ri, y0 + ri], fill=fill)
    d.ellipse([x1 - ri, y1 - ri, x1 + ri, y1 + ri], fill=fill)


def _draw_mitten_hand(
    d: ImageDraw.ImageDraw,
    pos: tuple[float, float],
    radius: float,
    fill: tuple[int, int, int, int],
    outline: tuple[int, int, int, int],
    thumb_side: int = 1,
    border: float = 7.0,
) -> None:
    hx, hy = pos
    ro = radius + border
    tx, ty = hx + thumb_side * radius * 0.72, hy - radius * 0.25
    tr = radius * 0.45
    d.ellipse([tx - tr - border, ty - tr - border, tx + tr + border, ty + tr + border], fill=outline)
    d.ellipse([hx - ro, hy - ro, hx + ro, hy + ro], fill=outline)
    d.ellipse([tx - tr, ty - tr, tx + tr, ty + tr], fill=fill)
    d.ellipse([hx - radius, hy - radius, hx + radius, hy + radius], fill=fill)


def _draw_robot_character(
    *,
    mood: str,
    t: float,
    talk_level: float,
    out_size: tuple[int, int] = (840, 780),
) -> Image.Image:
    """Draws the expressive animated cartoon AI robot sprite (RGBA) with smooth anti-aliasing."""
    # Draw cleanly at 1.0x logical (840x780) for ultra-fast 30fps? Wait — let's use 1.5x supersampling
    # for silky crisp cartoon ink outlines while staying super fast!
    ss = 1.5
    lw, lh = 840, 780
    cw, ch = int(lw * ss), int(lh * ss)
    im = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    def S(v: float) -> float:
        return v * ss

    def SP(x: float, y: float) -> tuple[float, float]:
        return (x * ss, y * ss)

    def SB(x0: float, y0: float, x1: float, y1: float) -> list[float]:
        return [x0 * ss, y0 * ss, x1 * ss, y1 * ss]

    th = _theme(mood)
    accent: tuple[int, int, int] = th["accent"]  # type: ignore[assignment]
    accent2: tuple[int, int, int] = th["accent2"]  # type: ignore[assignment]
    eye_rgb: tuple[int, int, int] = th["eye"]  # type: ignore[assignment]
    ink = (12, 18, 34, 255)
    shell = (241, 246, 252, 255)
    shell_sh = (203, 214, 229, 255)
    visor_bg = (11, 18, 38, 255)
    metal = (100, 116, 139, 255)
    accent_a = (*accent, 255)
    accent2_a = (*accent2, 255)
    eye_a = (*eye_rgb, 255)

    # Energy-reactive body motion
    amp = max(0.0, min(1.0, talk_level))
    if mood == "angry_rant":
        bob_y = -abs(math.sin(t * 11.0)) * (12 + 12 * amp)
        jitter_x = math.sin(t * 36.0) * (4.0 + 5.5 * amp)
    elif mood == "laughing":
        bob_y = -abs(math.sin(t * 14.0)) * (16 + 10 * amp)
        jitter_x = math.sin(t * 18.0) * 3.0
    elif mood == "shocked":
        bob_y = -abs(math.sin(t * 8.0)) * (8 + 10 * amp)
        jitter_x = math.sin(t * 42.0) * (3.5 * (0.5 + amp))
    elif mood == "facepalm":
        bob_y = math.sin(t * 2.5) * 6.0 + 8.0
        jitter_x = math.sin(t * 2.0) * 2.0
    else:
        bob_y = math.sin(t * 3.8) * 7.0 - 8.0 * amp
        jitter_x = math.sin(t * 2.2) * 3.0

    cx = 420.0 + jitter_x
    hy = 315.0 + bob_y
    ty = 578.0 + bob_y * 0.55

    # Speed lines radiating behind robot on high-energy moods
    if th["speed_lines"]:
        sp_c = (*accent, 85 if mood == "angry_rant" else 75)
        for i in range(16):
            ang = i * (2 * math.pi / 16) + math.sin(t * 6.0) * 0.08
            r0 = 260 + 25 * math.sin(t * 12.0 + i * 1.7)
            r1 = 370 + 30 * math.cos(t * 9.0 + i)
            p_a = SP(420 + math.cos(ang) * r0, 380 + math.sin(ang) * r0)
            p_b = SP(420 + math.cos(ang) * r1, 380 + math.sin(ang) * r1)
            d.line([p_a, p_b], fill=sp_c, width=max(2, int(S(5))))

    # 1. Soft floor shadow (pulses inverse to bounce height)
    sh_scale = max(0.75, 1.0 + bob_y * 0.008)
    d.ellipse(
        SB(420 - 155 * sh_scale, 718, 420 + 155 * sh_scale, 756),
        fill=(6, 9, 20, 125),
    )

    # 2. Cute stubby feet
    for side in (-1, 1):
        fx = cx + side * 66
        d.rounded_rectangle(SB(fx - 40, 668, fx + 40, 728), radius=S(22), fill=metal, outline=ink, width=int(S(7)))
        d.rounded_rectangle(SB(fx - 30, 706, fx + 30, 720), radius=S(8), fill=accent_a)

    # 3. Torso (chunky rounded cyber chest)
    d.rounded_rectangle(
        SB(cx - 122, ty - 95, cx + 122, ty + 102),
        radius=S(48),
        fill=shell,
        outline=ink,
        width=int(S(8)),
    )
    # Torso bottom shading band
    d.rounded_rectangle(
        SB(cx - 114, ty + 48, cx + 114, ty + 94),
        radius=S(28),
        fill=shell_sh,
    )
    # Neck collar
    d.rounded_rectangle(SB(cx - 60, hy + 132, cx + 60, ty - 78), radius=S(18), fill=metal, outline=ink, width=int(S(7)))

    # Chest Voice Core Panel with live equalizer bars!
    d.rounded_rectangle(
        SB(cx - 78, ty - 48, cx + 78, ty + 38),
        radius=S(20),
        fill=visor_bg,
        outline=accent_a,
        width=int(S(5)),
    )
    n_eq = 7
    eq_w = 12.0
    eq_gap = 7.0
    eq_total = n_eq * eq_w + (n_eq - 1) * eq_gap
    eq_x0 = cx - eq_total / 2
    for bi in range(n_eq):
        wv = 0.45 + 0.55 * abs(math.sin(t * 11.0 + bi * 0.85))
        frac = min(1.0, max(0.18, (0.20 + 0.85 * amp) * wv))
        bh = frac * 58.0
        bx = eq_x0 + bi * (eq_w + eq_gap)
        bcol = accent_a if bi % 2 == 0 else eye_a
        d.rounded_rectangle(SB(bx, ty - 5 - bh / 2, bx + eq_w, ty - 5 + bh / 2), radius=S(5), fill=bcol)

    # Tiny belt accent lights
    for li, lx in enumerate((cx - 46, cx, cx + 46)):
        lcol = accent_a if li == 1 else accent2_a
        d.ellipse(SB(lx - 8, ty + 62, lx + 8, ty + 78), fill=lcol, outline=ink, width=int(S(3)))

    # 4. Left arm (behind/beside torso; right arm may overlap visor for facepalm!)
    ls = (cx - 122, ty - 50)
    rs = (cx + 122, ty - 50)

    def _draw_arm(sh_pt: tuple[float, float], el_pt: tuple[float, float], hd_pt: tuple[float, float], thumb_side: int) -> None:
        # Shoulder ball joint
        d.ellipse(SB(sh_pt[0] - 26, sh_pt[1] - 26, sh_pt[0] + 26, sh_pt[1] + 26), fill=accent_a, outline=ink, width=int(S(6)))
        _draw_capsule_limb(d, SP(*sh_pt), SP(*el_pt), S(32), shell_sh, ink, border=S(6.5))
        _draw_capsule_limb(d, SP(*el_pt), SP(*hd_pt), S(30), shell, ink, border=S(6.5))
        _draw_mitten_hand(d, SP(*hd_pt), S(28), accent_a, ink, thumb_side=thumb_side, border=S(6.5))

    if mood == "angry_rant":
        wL = math.sin(t * 16.0) * 32.0
        wR = math.sin(t * 16.0 + 1.2) * 32.0
        _draw_arm(ls, (cx - 210, ty - 110 + wL * 0.4), (cx - 228 + wL * 0.4, ty - 230 + wL), 1)
        _draw_arm(rs, (cx + 210, ty - 110 - wR * 0.4), (cx + 228 - wR * 0.4, ty - 230 + wR), -1)
    elif mood == "eye_roll":
        shrug = math.sin(t * 4.5) * 14.0
        # Left hand sassily on hip
        _draw_arm(ls, (cx - 196, ty + 10), (cx - 128, ty + 62), 1)
        # Right hand gesturing casually up-out
        _draw_arm(rs, (cx + 204, ty - 20 + shrug * 0.4), (cx + 258, ty - 108 + shrug), -1)
    elif mood == "shocked":
        shk = math.sin(t * 28.0) * 9.0
        _draw_arm(ls, (cx - 215, ty - 75 + shk), (cx - 192, hy + 28 + shk), 1)
        _draw_arm(rs, (cx + 215, ty - 75 - shk), (cx + 192, hy + 28 - shk), -1)
    elif mood == "smug":
        sw = math.sin(t * 4.0) * 6.0
        _draw_arm(ls, (cx - 204, ty + 6 + sw), (cx - 130, ty + 54), 1)
        _draw_arm(rs, (cx + 204, ty + 6 - sw), (cx + 130, ty + 54), -1)
    elif mood == "laughing":
        j = math.sin(t * 16.0) * 12.0
        _draw_arm(ls, (cx - 190, ty + 20 + j), (cx - 64, ty + 48 - j * 0.5), 1)
        _draw_arm(rs, (cx + 190, ty + 20 - j), (cx + 64, ty + 48 + j * 0.5), -1)
    else:  # facepalm (draw left drooping arm behind head; right facepalm arm after visor!)
        sw = math.sin(t * 2.5) * 10.0
        _draw_arm(ls, (cx - 178, ty + 24), (cx - 186 + sw * 0.4, ty + 112), 1)

    # 5. Spring Antenna on top of head
    ant_sway = math.sin(t * (14.0 if mood == "angry_rant" else 4.2)) * (20.0 if mood == "angry_rant" else 11.0)
    base_ax, base_ay = cx, hy - 148
    tip_ax, tip_ay = cx + ant_sway, hy - 224 + abs(ant_sway) * 0.25
    d.line([SP(base_ax, base_ay), SP(cx + ant_sway * 0.4, hy - 186), SP(tip_ax, tip_ay)], fill=ink, width=int(S(18)))
    d.line([SP(base_ax, base_ay), SP(cx + ant_sway * 0.4, hy - 186), SP(tip_ax, tip_ay)], fill=metal, width=int(S(9)))
    # Antenna base mount
    d.rounded_rectangle(SB(cx - 32, hy - 160, cx + 32, hy - 134), radius=S(12), fill=metal, outline=ink, width=int(S(6)))
    # Glowing antenna bulb
    pulse = 1.0 + 0.16 * math.sin(t * 10.0) + 0.18 * amp
    br = 22.0 * pulse
    d.ellipse(SB(tip_ax - br - 16, tip_ay - br - 16, tip_ax + br + 16, tip_ay + br + 16), fill=(*accent, 90))
    d.ellipse(SB(tip_ax - br, tip_ay - br, tip_ax + br, tip_ay + br), fill=accent_a, outline=ink, width=int(S(6)))
    d.ellipse(SB(tip_ax - br * 0.45, tip_ay - br * 0.5, tip_ax - br * 0.05, tip_ay - br * 0.1), fill=(255, 255, 255, 220))

    # 6. Side Ear-Pods (vent steam during angry_rant!)
    for side in (-1, 1):
        ex0 = cx + side * 168 - (24 if side == -1 else 4)
        ex1 = ex0 + 28
        d.rounded_rectangle(SB(ex0, hy - 48, ex1, hy + 48), radius=S(14), fill=accent_a, outline=ink, width=int(S(7)))
        if mood == "angry_rant":
            # Animated bright white-peach rising steam puffs erupting out from both ears!
            for pi in range(3):
                phase = (t * 2.2 + pi * 0.33 + (0.0 if side == -1 else 0.17)) % 1.0
                sx = cx + side * (198 + phase * 102)
                sy = hy - 8 - phase * 118
                sr = 18 + phase * 26
                alpha = int(250 * (1.0 - phase) ** 0.85)
                if alpha > 10:
                    d.ellipse(SB(sx - sr, sy - sr, sx + sr, sy + sr), fill=(255, 245, 245, alpha), outline=(251, 113, 133, alpha), width=max(1, int(S(4))))

    # 7. Head outer shell (big cute chunky TV-robot silhouette)
    d.rounded_rectangle(
        SB(cx - 174, hy - 146, cx + 174, hy + 148),
        radius=S(74),
        fill=shell,
        outline=ink,
        width=int(S(9)),
    )
    # Soft lower chin shading rim
    d.rounded_rectangle(SB(cx - 164, hy + 88, cx + 164, hy + 140), radius=S(42), fill=shell_sh)
    # Glossy white top shell highlight
    d.rounded_rectangle(SB(cx - 120, hy - 134, cx + 40, hy - 114), radius=S(10), fill=(255, 255, 255, 225))

    # 8. Dark Glowing Visor Face Screen
    vx0, vy0, vx1, vy1 = cx - 136, hy - 108, cx + 136, hy + 108
    d.rounded_rectangle(SB(vx0, vy0, vx1, vy1), radius=S(50), fill=visor_bg, outline=ink, width=int(S(6)))
    # Subtle inner neon rim
    d.rounded_rectangle(SB(vx0 + 8, vy0 + 8, vx1 - 8, vy1 - 8), radius=S(44), outline=(*accent, 115), width=int(S(3)))

    # 9. Natural Auto-Blink cycle (~every 2.9s)
    blink_mod = t % 2.95
    is_blinking = (mood not in ("laughing", "facepalm")) and (2.78 <= blink_mod <= 2.92)

    ey_y = hy - 22
    lx_e, rx_e = cx - 58, cx + 58

    # Rosy / angry cheek blush
    blush_col = (248, 113, 113, 130) if mood == "angry_rant" else ((244, 114, 182, 125) if mood in ("laughing", "smug") else (56, 189, 248, 45))
    d.ellipse(SB(lx_e - 36, ey_y + 38, lx_e + 12, ey_y + 62), fill=blush_col)
    d.ellipse(SB(rx_e - 12, ey_y + 38, rx_e + 36, ey_y + 62), fill=blush_col)

    # Eyes
    if is_blinking:
        for ex in (lx_e, rx_e):
            d.rounded_rectangle(SB(ex - 32, ey_y - 5, ex + 32, ey_y + 7), radius=S(6), fill=eye_a)
    elif mood == "angry_rant":
        # Fierce slanted glowing eyes + angry furrowed eyebrows
        for side, ex in ((-1, lx_e), (1, rx_e)):
            d.ellipse(SB(ex - 30, ey_y - 26, ex + 30, ey_y + 30), fill=eye_a)
            # Slanted upper eyelid clipping outer->inner downward
            if side == -1:
                lid = [SP(ex - 38, ey_y - 34), SP(ex + 38, ey_y - 34), SP(ex + 38, ey_y + 12), SP(ex - 38, ey_y - 18)]
                d.line([SP(ex - 42, ey_y - 44), SP(ex + 38, ey_y - 12)], fill=(255, 210, 215, 255), width=int(S(11)))
            else:
                lid = [SP(ex - 38, ey_y - 34), SP(ex + 38, ey_y - 34), SP(ex + 38, ey_y - 18), SP(ex - 38, ey_y + 12)]
                d.line([SP(ex + 42, ey_y - 44), SP(ex - 38, ey_y - 12)], fill=(255, 210, 215, 255), width=int(S(11)))
            d.polygon(lid, fill=visor_bg)
            # Redraw crisp angry brow on top of clipped lid
            brow_p0 = SP(ex + side * 42, ey_y - 46)
            brow_p1 = SP(ex - side * 36, ey_y - 10)
            d.line([brow_p0, brow_p1], fill=accent2_a, width=int(S(11)))
    elif mood == "eye_roll":
        # Pupils rolled noticeably up-right in total exasperation!
        roll_x = 12.0 + math.sin(t * 2.2) * 4.0
        roll_y = -13.0
        for side, ex in ((-1, lx_e), (1, rx_e)):
            d.ellipse(SB(ex - 31, ey_y - 31, ex + 31, ey_y + 31), fill=(240, 249, 255, 255), outline=eye_a, width=int(S(4)))
            d.ellipse(SB(ex + roll_x - 14, ey_y + roll_y - 14, ex + roll_x + 14, ey_y + roll_y + 14), fill=visor_bg)
            d.ellipse(SB(ex + roll_x - 7, ey_y + roll_y - 9, ex + roll_x - 1, ey_y + roll_y - 3), fill=(255, 255, 255, 255))
            # Half-annoyed flat upper eyelid
            d.rectangle(SB(ex - 35, ey_y - 36, ex + 35, ey_y - 10), fill=visor_bg)
            if side == -1:
                d.line([SP(ex - 32, ey_y - 38), SP(ex + 28, ey_y - 44)], fill=eye_a, width=int(S(9)))
            else:
                d.line([SP(ex - 28, ey_y - 54), SP(ex + 32, ey_y - 40)], fill=eye_a, width=int(S(9)))
    elif mood == "shocked":
        jx = math.sin(t * 38.0) * 3.0
        for ex in (lx_e, rx_e):
            d.ellipse(SB(ex - 36, ey_y - 38, ex + 36, ey_y + 38), fill=(255, 255, 255, 255), outline=eye_a, width=int(S(5)))
            d.ellipse(SB(ex + jx - 10, ey_y - 10, ex + jx + 10, ey_y + 10), fill=visor_bg)
            d.line([SP(ex - 30, ey_y - 58), SP(ex + 30, ey_y - 58)], fill=eye_a, width=int(S(9)))
    elif mood == "smug":
        for side, ex in ((-1, lx_e), (1, rx_e)):
            d.ellipse(SB(ex - 30, ey_y - 26, ex + 30, ey_y + 28), fill=eye_a)
            d.ellipse(SB(ex + 6, ey_y - 10, ex + 26, ey_y + 12), fill=visor_bg)
            d.rectangle(SB(ex - 34, ey_y - 30, ex + 34, ey_y - 2), fill=visor_bg)
            if side == -1:
                d.line([SP(ex - 32, ey_y - 22), SP(ex + 30, ey_y - 30)], fill=accent2_a, width=int(S(9)))
            else:
                d.line([SP(ex - 28, ey_y - 42), SP(ex + 34, ey_y - 22)], fill=accent2_a, width=int(S(9)))
    elif mood == "laughing":
        # Joyful curved ^ ^ arcs
        for ex in (lx_e, rx_e):
            d.arc(SB(ex - 32, ey_y - 26, ex + 32, ey_y + 36), start=200, end=340, fill=eye_a, width=int(S(11)))
    else:  # facepalm — exhausted drooping left eye (right covered by slapping hand!)
        d.arc(SB(lx_e - 30, ey_y - 18, lx_e + 30, ey_y + 24), start=15, end=165, fill=eye_a, width=int(S(10)))
        d.line([SP(lx_e - 32, ey_y - 32), SP(lx_e + 24, ey_y - 16)], fill=accent_a, width=int(S(8)))
        d.arc(SB(rx_e - 28, ey_y - 18, rx_e + 28, ey_y + 24), start=15, end=165, fill=eye_a, width=int(S(8)))

    # 10. Audio-Envelope-Driven Lip-Sync Mouth!
    mx, my = cx, hy + 56
    if amp < 0.18:
        # Mood idle mouth
        if mood == "angry_rant":
            # Jagged annoyed grimace line
            pts = [SP(mx - 44, my + 8), SP(mx - 22, my - 6), SP(mx, my + 8), SP(mx + 22, my - 6), SP(mx + 44, my + 8)]
            d.line(pts, fill=eye_a, width=int(S(8)))
        elif mood == "eye_roll":
            d.line([SP(mx - 36, my + 4), SP(mx + 36, my - 2)], fill=eye_a, width=int(S(8)))
        elif mood == "shocked":
            d.ellipse(SB(mx - 18, my - 20, mx + 18, my + 20), fill=(255, 110, 120, 255), outline=eye_a, width=int(S(5)))
        elif mood == "smug":
            d.arc(SB(mx - 38, my - 24, mx + 44, my + 22), start=15, end=150, fill=eye_a, width=int(S(9)))
        elif mood == "laughing":
            d.pieslice(SB(mx - 48, my - 30, mx + 48, my + 38), start=0, end=180, fill=(244, 63, 94, 255), outline=eye_a, width=int(S(5)))
            d.pieslice(SB(mx - 28, my + 4, mx + 28, my + 36), start=0, end=180, fill=(253, 164, 175, 255))
        else:
            d.arc(SB(mx - 34, my - 4, mx + 34, my + 34), start=200, end=340, fill=eye_a, width=int(S(8)))
    else:
        # Talking lip-sync shapes scaled dynamically by voice energy!
        open_h = 16.0 + 46.0 * amp
        open_w = 28.0 + 36.0 * amp
        if mood in ("angry_rant", "shocked") and amp > 0.55:
            # Big comic shout box mouth with white upper teeth!
            d.rounded_rectangle(
                SB(mx - open_w, my - open_h * 0.55, mx + open_w, my + open_h * 0.65),
                radius=S(22),
                fill=(185, 28, 60, 255),
                outline=(255, 255, 255, 235),
                width=int(S(4)),
            )
            # Upper teeth bar
            d.rounded_rectangle(
                SB(mx - open_w + 8, my - open_h * 0.5, mx + open_w - 8, my - open_h * 0.14),
                radius=S(8),
                fill=(255, 255, 255, 255),
            )
            # Cute tongue bump
            d.ellipse(
                SB(mx - open_w * 0.52, my + open_h * 0.08, mx + open_w * 0.52, my + open_h * 0.62),
                fill=(251, 113, 133, 255),
            )
        else:
            # Rounded talking cartoon D-mouth
            d.pieslice(
                SB(mx - open_w, my - open_h * 0.52, mx + open_w, my + open_h * 0.72),
                start=0,
                end=180,
                fill=(190, 24, 93, 255) if mood == "laughing" else (214, 52, 92, 255),
                outline=eye_a,
                width=int(S(5)),
            )
            if amp > 0.36:
                d.ellipse(
                    SB(mx - open_w * 0.48, my + open_h * 0.12, mx + open_w * 0.48, my + open_h * 0.66),
                    fill=(253, 164, 175, 255),
                )
            d.line(
                [SP(mx - open_w + 4, my - open_h * 0.52 + open_h * 0.62), SP(mx + open_w - 4, my - open_h * 0.52 + open_h * 0.62)],
                fill=(255, 255, 255, 235),
                width=int(S(5 if amp > 0.35 else 3)),
            )

    # Diagonal visor glass gloss streak
    d.polygon(
        [SP(vx0 + 36, vy0 + 18), SP(vx0 + 72, vy0 + 18), SP(vx0 + 28, vy0 + 82), SP(vx0 + 14, vy0 + 62)],
        fill=(255, 255, 255, 34),
    )

    # Right arm drawn IN FRONT of visor for classic unmistakable facepalm!
    if mood == "facepalm":
        bob_p = math.sin(t * 3.5) * 6.0
        _draw_arm(rs, (cx + 210, ty - 68 + bob_p), (cx + 38, hy - 22 + bob_p), -1)

    # 11. Animated Comic FX Overlay around Head (pure vector, ZERO emoji tofu!)
    if mood == "angry_rant":
        # Classic pulsing red cross anger vein on top-right of head!
        vx, vy = cx + 150, hy - 120
        vp = 1.0 + 0.22 * abs(math.sin(t * 14.0))
        vr = 22.0 * vp
        for qx, qy, st, en in (
            (vx - vr, vy - vr, 0, 90),
            (vx + vr, vy - vr, 90, 180),
            (vx - vr, vy + vr, 270, 360),
            (vx + vr, vy + vr, 180, 270),
        ):
            d.arc(SB(qx - vr * 0.72, qy - vr * 0.72, qx + vr * 0.72, qy + vr * 0.72), start=st, end=en, fill=(244, 63, 94, 255), width=int(S(8)))
        # Tiny comic lightning bolt left side
        lb_y = hy - 115 + math.sin(t * 15.0) * 8.0
        bolt = [SP(cx - 210, lb_y - 34), SP(cx - 186, lb_y - 6), SP(cx - 202, lb_y - 2), SP(cx - 178, lb_y + 34), SP(cx - 212, lb_y + 4), SP(cx - 196, lb_y)]
        d.polygon(bolt, fill=(250, 204, 21, 255), outline=ink)

    elif mood == "shocked":
        # Popping golden '!' exclamation marks on both sides
        for side in (-1, 1):
            p = 1.0 + 0.16 * math.sin(t * 18.0 + side)
            ex = cx + side * 226
            ey = hy - 102 + math.sin(t * 14.0 + side) * 10.0
            ang_off = side * 14.0
            d.rounded_rectangle(SB(ex - 11 * p, ey - 58 * p, ex + 11 * p, ey + 6 * p), radius=S(9), fill=(250, 204, 21, 255), outline=ink, width=int(S(5)))
            d.ellipse(SB(ex - 12 * p, ey + 18 * p, ex + 12 * p, ey + 42 * p), fill=(250, 204, 21, 255), outline=ink, width=int(S(5)))
            _ = ang_off

    elif mood == "eye_roll":
        # Three floating sigh dots '...' drifting softly up-right
        for di in range(3):
            ph = (t * 0.9 + di * 0.25) % 1.0
            dx = cx + 196 + di * 28 + ph * 12
            dy = hy - 78 - ph * 46
            alpha = int(245 * (1.0 - ph * 0.55))
            d.ellipse(SB(dx - 11, dy - 11, dx + 11, dy + 11), fill=(*accent, alpha), outline=(12, 18, 34, alpha), width=int(S(4)))

    elif mood == "facepalm":
        # Glossy sliding blue sweat drop down left temple
        ph = (t * 0.95) % 1.0
        sx = cx - 128
        sy = hy - 86 + ph * 58
        sa = int(245 * (1.0 - ph * 0.4))
        drop = [SP(sx, sy - 22), SP(sx + 16, sy + 6), SP(sx + 10, sy + 20), SP(sx - 10, sy + 20), SP(sx - 16, sy + 6)]
        d.polygon(drop, fill=(96, 165, 250, sa), outline=(12, 18, 34, sa))
        # Sigh lines on top-left
        for li in range(3):
            ly = hy - 140 + li * 16 + ph * 12
            d.line([SP(cx - 210, ly), SP(cx - 178, ly + 10)], fill=(165, 180, 252, sa), width=int(S(5)))

    elif mood == "smug":
        # Twinkling 4-point gold stars orbiting head
        for si, (ox, oy, rad, spd) in enumerate(((-208, -96, 28, 3.2), (212, -88, 24, 3.8), (186, -158, 17, 4.5))):
            sp_s = 0.65 + 0.45 * abs(math.sin(t * spd + si * 1.4))
            pts = _star_points(S(cx + ox), S(hy + oy), S(rad * sp_s), S(rad * 0.34 * sp_s), n=4, rot=math.sin(t * 1.5 + si) * 0.25)
            d.polygon(pts, fill=(253, 224, 71, 255), outline=ink)

    elif mood == "laughing":
        # Flying cyan laugh-tear drops shooting sideways!
        for side in (-1, 1):
            for pi in range(2):
                ph = (t * 2.1 + pi * 0.5 + (0.0 if side == -1 else 0.25)) % 1.0
                tx = cx + side * (162 + ph * 115)
                ty_d = hy - 18 - math.sin(ph * math.pi) * 62 + ph * 34
                alpha = int(250 * (1.0 - ph * 0.85))
                if alpha > 12:
                    d.ellipse(SB(tx - 15, ty_d - 10, tx + 15, ty_d + 10), fill=(56, 224, 255, alpha), outline=(12, 18, 34, alpha), width=int(S(3)))
        # Bouncing diamond confetti sparkles
        for ci, (ox, oy, col) in enumerate(((-228, -124, (253, 224, 71, 255)), (226, -132, (244, 114, 182, 255)), (-194, -184, (56, 224, 255, 255)))):
            cy_c = hy + oy + math.sin(t * 8.0 + ci * 2.1) * 14
            pts = _star_points(S(cx + ox), S(cy_c), S(16), S(8), n=4, rot=t * 3.0 + ci)
            d.polygon(pts, fill=col)

    return im.resize(out_size, Image.Resampling.BILINEAR)


def _compose_comic_beat_bg(
    *,
    post: AILabPost,
    beat_idx: int,
    fonts_dir: Path,
) -> Image.Image:
    """Renders static comic stage, header, speech bubble & subtitle pill for one beat."""
    w, h = 1080, 1920
    beat = post.beats[beat_idx]
    total_beats = len(post.beats)
    mood = getattr(beat, "mood", "eye_roll") or "eye_roll"
    th = _theme(mood)
    accent: tuple[int, int, int] = th["accent"]  # type: ignore[assignment]
    accent2: tuple[int, int, int] = th["accent2"]  # type: ignore[assignment]
    chip_lbl: str = th["chip"]  # type: ignore[assignment]
    ink = (12, 18, 34, 255)

    canvas = _draw_comic_backdrop(w, h, mood)
    d = ImageDraw.Draw(canvas)

    f_brand = ImageFont.truetype(str((fonts_dir / "Kanit-Bold.ttf").resolve()), 30)
    f_step = ImageFont.truetype(str((fonts_dir / "Kanit-Bold.ttf").resolve()), 24)
    f_tag = ImageFont.truetype(str((fonts_dir / "Kanit-Bold.ttf").resolve()), 26)
    f_head = ImageFont.truetype(str((fonts_dir / "Kanit-Bold.ttf").resolve()), 44)
    f_bul = ImageFont.truetype(str((fonts_dir / "Kanit-Medium.ttf").resolve()), 29)
    f_sub = ImageFont.truetype(str((fonts_dir / "Kanit-Medium.ttf").resolve()), 31)
    f_meta = ImageFont.truetype(str((fonts_dir / "Kanit-Medium.ttf").resolve()), 23)

    # 1. Top Header Bar (y=56..118)
    d.rounded_rectangle([58, 56, 114, 112], radius=14, fill=(*accent, 255), outline=ink, width=4)
    d.text((71, 63), "AI", font=f_brand, fill=(12, 18, 34, 255))
    d.text((128, 64), "AI Daily Lab.", font=f_brand, fill=(248, 250, 252, 255))

    # Episode beat pills right-aligned
    pw, gap = 64, 10
    total_pw = total_beats * pw + (total_beats - 1) * gap
    px = w - 58 - total_pw
    for i in range(total_beats):
        active = i == beat_idx
        passed = i < beat_idx
        bg_c = (*accent, 255) if active else ((*accent, 80) if passed else (15, 23, 42, 220))
        fg_c = (12, 18, 34, 255) if active else (226, 232, 240, 255)
        d.rounded_rectangle([px, 60, px + pw, 106], radius=12, fill=bg_c, outline=ink, width=3)
        lbl = f"0{i + 1}"
        d.text((px + (pw - f_step.getlength(lbl)) / 2, 66), lbl, font=f_step, fill=fg_c)
        px += pw + gap

    # 2. Big Crisp Comic Speech Bubble ABOVE Robot (y=148..486) with tail pointing straight down!
    bx0, by0, bx1, by1 = 58, 148, w - 58, 486
    # Bold offset comic drop shadow
    d.rounded_rectangle([bx0 + 10, by0 + 12, bx1 + 10, by1 + 12], radius=34, fill=(5, 8, 18, 210))
    # Tail shadow
    d.polygon([(w // 2 - 28 + 10, by1 + 4), (w // 2 + 34 + 10, by1 + 4), (w // 2 + 2 + 10, by1 + 54)], fill=(5, 8, 18, 210))
    # White comic speech bubble
    d.rounded_rectangle([bx0, by0, bx1, by1], radius=34, fill=(252, 252, 254, 255), outline=ink, width=7)
    # Seamless white tail with ink borders on sides
    d.polygon([(w // 2 - 30, by1 - 5), (w // 2 + 30, by1 - 5), (w // 2, by1 + 50)], fill=(252, 252, 254, 255))
    d.line([(w // 2 - 30, by1 - 1), (w // 2, by1 + 50), (w // 2 + 30, by1 - 1)], fill=ink, width=7)
    # Cover interior seam line cleanly
    d.line([(w // 2 - 24, by1 - 4), (w // 2 + 24, by1 - 4)], fill=(252, 252, 254, 255), width=9)

    # Mood reaction chip + Beat tag chip on top row of speech bubble
    tag_txt = (beat.tag or "AI บ่นมนุษย์!").strip()
    tw = int(f_tag.getlength(tag_txt)) + 36
    d.rounded_rectangle([bx0 + 34, by0 + 28, bx0 + 34 + tw, by0 + 78], radius=14, fill=(*accent, 255), outline=ink, width=4)
    d.text((bx0 + 52, by0 + 35), tag_txt, font=f_tag, fill=(12, 18, 34, 255))

    cw_chip = int(f_tag.getlength(chip_lbl)) + 34
    d.rounded_rectangle([bx1 - 34 - cw_chip, by0 + 28, bx1 - 34, by0 + 78], radius=14, fill=(*accent2, 255), outline=ink, width=4)
    d.text((bx1 - 34 - cw_chip + 17, by0 + 35), chip_lbl, font=f_tag, fill=(12, 18, 34, 255))

    # Punchy headline inside speech bubble
    hy_cur = by0 + 102
    head_lines = _wrap_text(beat.headline or post.title, f_head, bx1 - bx0 - 76, max_lines=2)
    for hl in head_lines:
        lw = f_head.getlength(hl)
        d.text(((w - lw) / 2, hy_cur), hl, font=f_head, fill=(15, 23, 42, 255))
        hy_cur += 58

    # Supporting bullet line below divider
    bul_txt = (beat.bullet or "").strip()
    if bul_txt and bul_txt != (beat.headline or "").strip():
        d.line([(bx0 + 48, hy_cur + 8), (bx1 - 48, hy_cur + 8)], fill=(203, 213, 225, 255), width=3)
        by_cur = hy_cur + 24
        for bl in _wrap_text(bul_txt, f_bul, bx1 - bx0 - 84, max_lines=2):
            if by_cur + 36 <= by1 - 14:
                lw = f_bul.getlength(bl)
                d.text(((w - lw) / 2, by_cur), bl, font=f_bul, fill=(51, 65, 85, 255))
                by_cur += 39

    # 3. Bottom Synced Spoken Subtitle Pill (y=1352..1574, safely above FB Reels UI!)
    sx0, sy0, sx1, sy1 = 58, 1352, w - 58, 1574
    d.rounded_rectangle([sx0 + 7, sy0 + 8, sx1 + 7, sy1 + 8], radius=26, fill=(4, 7, 16, 200))
    d.rounded_rectangle([sx0, sy0, sx1, sy1], radius=26, fill=(12, 18, 36, 240), outline=(*accent, 235), width=5)

    sub_lines = _wrap_text(beat.spoken_script, f_sub, sx1 - sx0 - 68, max_lines=4)
    line_h = 44
    total_sh = len(sub_lines) * line_h
    cy = sy0 + (sy1 - sy0 - total_sh) / 2 - 2
    for sline in sub_lines:
        lw = f_sub.getlength(sline)
        d.text(((w - lw) / 2 + 2, cy + 2), sline, font=f_sub, fill=(0, 0, 0, 175))
        d.text(((w - lw) / 2, cy), sline, font=f_sub, fill=(255, 255, 255, 255))
        cy += line_h

    # Footer credit cleanly above progress bar
    foot = "AI Daily Lab  •  บอทการ์ตูนขี้บ่นประจำวัน"
    d.text((64, 1648), foot, font=f_meta, fill=(203, 213, 225, 220))
    return canvas.convert("RGB")


def _render_chat_ui_card(*, post: AILabPost, fonts_dir: Path, output_path: Path) -> Path:
    """Layout 2: Viral dark-mode Chat Screenshot card (มนุษย์ vs AI!) — stops scrolling & feels human, not spam!"""
    w, h = 1080, 1350
    mood = getattr(post.beats[0], "mood", "eye_roll") if post.beats else "eye_roll"
    th = _theme(mood)
    accent: tuple[int, int, int] = th["accent"]  # type: ignore[assignment]
    accent2: tuple[int, int, int] = th["accent2"]  # type: ignore[assignment]
    ink = (10, 14, 26, 255)

    canvas = Image.new("RGBA", (w, h), (11, 15, 25, 255))
    d = ImageDraw.Draw(canvas)
    # Subtle top glow
    for y in range(280):
        a = int(38 * (1 - y / 280))
        d.line([(0, y), (w, y)], fill=(*accent, a))

    f_title = ImageFont.truetype(str((fonts_dir / "Kanit-Bold.ttf").resolve()), 42)
    f_hook = ImageFont.truetype(str((fonts_dir / "Kanit-Bold.ttf").resolve()), 30)
    f_msg = ImageFont.truetype(str((fonts_dir / "Kanit-Medium.ttf").resolve()), 29)
    f_lbl = ImageFont.truetype(str((fonts_dir / "Kanit-Bold.ttf").resolve()), 23)
    f_meta = ImageFont.truetype(str((fonts_dir / "Kanit-Medium.ttf").resolve()), 22)

    # Top HOOK bar
    d.rounded_rectangle([48, 42, 310, 96], radius=14, fill=(*accent, 255))
    d.text((70, 50), "AI Daily Lab.", font=f_hook, fill=(10, 14, 26, 255))
    d.text((336, 54), "แชทหลุดจริงที่ AI อยากบ่น!", font=f_hook, fill=(248, 250, 252, 255))

    # Big scroll-stopping HOOK headline
    hy = 128
    for ln in _wrap_text(post.title, f_title, w - 96, max_lines=3):
        d.text((48, hy), ln, font=f_title, fill=(255, 255, 255, 255))
        hy += 56

    # Realistic Dark-Mode Chat Window Container
    wx0, wy0, wx1, wy1 = 48, max(hy + 22, 310), w - 48, 1210
    d.rounded_rectangle([wx0, wy0, wx1, wy1], radius=32, fill=(17, 24, 39, 255), outline=(51, 65, 85, 255), width=3)
    # Mac-style window header dots + chat name
    for di, dc in enumerate(((239, 68, 68, 255), (250, 204, 21, 255), (34, 197, 94, 255))):
        d.ellipse((wx0 + 28 + di * 28, wy0 + 26, wx0 + 46 + di * 28, wy0 + 44), fill=dc)
    d.text((wx0 + 132, wy0 + 21), "Chat • มนุษย์ vs AI Bot (ออนไลน์)", font=f_lbl, fill=(148, 163, 184, 255))
    d.line([(wx0 + 2, wy0 + 68), (wx1 - 2, wy0 + 68)], fill=(30, 41, 59, 255), width=2)

    bullets = [b.strip() for b in (post.bullets or []) if b.strip()][:3]
    cy = wy0 + 96
    for i, btxt in enumerate(bullets):
        is_human = (i % 2 == 0)
        lines = _wrap_text(btxt, f_msg, 640, max_lines=3)
        bh = len(lines) * 40 + 38
        if is_human:
            # Right-aligned human bubble (blue)
            bx0, bx1 = wx1 - 40 - 700, wx1 - 40
            d.rounded_rectangle([bx0, cy, bx1, cy + bh], radius=24, fill=(37, 99, 235, 255))
            d.text((bx0, cy - 30), "คุณ (มนุษย์)", font=f_lbl, fill=(147, 197, 253, 255))
            ty = cy + 18
            for ln in lines:
                d.text((bx0 + 26, ty), ln, font=f_msg, fill=(255, 255, 255, 255))
                ty += 40
        else:
            # Left-aligned AI bot reply bubble + mini robot avatar!
            av_sz = 72
            bot_mini = _draw_robot_character(mood=mood, t=0.45, talk_level=0.65, out_size=(av_sz, av_sz))
            d.ellipse((wx0 + 28, cy + 4, wx0 + 28 + av_sz, cy + 4 + av_sz), fill=(30, 41, 59, 255), outline=(*accent, 255), width=3)
            canvas.alpha_composite(bot_mini, (wx0 + 28, cy + 4))
            bx0, bx1 = wx0 + 116, wx0 + 116 + 700
            d.rounded_rectangle([bx0, cy, bx1, cy + bh], radius=24, fill=(30, 41, 59, 255), outline=(*accent, 180), width=3)
            d.text((bx0, cy - 30), "AI Bot", font=f_lbl, fill=(*accent, 255))
            ty = cy + 18
            for ln in lines:
                d.text((bx0 + 26, ty), ln, font=f_msg, fill=(241, 245, 249, 255))
                ty += 40
        cy += bh + 54
        if cy > wy1 - 120:
            break

    # Realistic bottom input box w/ prompt hook
    d.rounded_rectangle([wx0 + 28, wy1 - 88, wx1 - 28, wy1 - 24], radius=30, fill=(30, 41, 59, 255), outline=(71, 85, 105, 255), width=2)
    q_txt = (post.beats[-1].headline if post.beats else "พิมพ์ตอบในคอมเมนต์ได้เลย...")[:44]
    d.text((wx0 + 54, wy1 - 72), q_txt, font=f_meta, fill=(148, 163, 184, 255))
    d.ellipse((wx1 - 84, wy1 - 78, wx1 - 38, wy1 - 32), fill=(*accent2, 255))

    d.text((48, h - 66), "AI Daily Lab.  •  เรื่องจริงที่มนุษย์ทำใส่ AI ทุกวัน", font=f_meta, fill=(*accent, 255))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(output_path, "PNG", optimize=True)
    return output_path


def _render_real_photo_rant_card(*, post: AILabPost, hero_photo: Path, fonts_dir: Path, output_path: Path) -> Path:
    """Layout 3: Full-bleed REAL photo + tilted HOOK banner + mini robot reaction sticker corner!"""
    w, h = 1080, 1350
    mood = getattr(post.beats[0], "mood", "shocked") if post.beats else "shocked"
    th = _theme(mood)
    accent: tuple[int, int, int] = th["accent"]  # type: ignore[assignment]
    ink = (10, 14, 26, 255)

    with Image.open(hero_photo) as src:
        canvas = ImageOps.fit(src.convert("RGB"), (w, h), method=Image.Resampling.LANCZOS).convert("RGBA")

    # Dark editorial scrim top & bottom leaving the center photo vivid!
    scrim = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(scrim)
    for y in range(h):
        if y < 440:
            a = int(235 * (1 - y / 440) ** 0.85)
        elif y > 820:
            a = int(240 * ((y - 820) / (h - 820)) ** 0.8)
        else:
            a = 20
        sd.line([(0, y), (w, y)], fill=(8, 12, 24, a))
    canvas = Image.alpha_composite(canvas, scrim)
    d = ImageDraw.Draw(canvas)

    f_badge = ImageFont.truetype(str((fonts_dir / "Kanit-Bold.ttf").resolve()), 28)
    f_head = ImageFont.truetype(str((fonts_dir / "Kanit-Bold.ttf").resolve()), 48)
    f_bul = ImageFont.truetype(str((fonts_dir / "Kanit-Medium.ttf").resolve()), 26)
    f_meta = ImageFont.truetype(str((fonts_dir / "Kanit-Medium.ttf").resolve()), 22)

    d.rounded_rectangle([48, 44, 300, 98], radius=14, fill=(*accent, 255), outline=ink, width=4)
    d.text((68, 52), "AI Daily Lab.", font=f_badge, fill=ink)
    hy = 124
    for ln in _wrap_text(post.title, f_head, w - 96, max_lines=3):
        d.text((51, hy + 4), ln, font=f_head, fill=(0, 0, 0, 220))
        d.text((48, hy), ln, font=f_head, fill=(255, 255, 255, 255))
        hy += 62

    # Bottom crisp summary card + mini robot reaction sticker overlapping right edge
    bullets = [b.strip() for b in (post.bullets or []) if b.strip()][:2]
    d.rounded_rectangle([48, 930, 820, 1248], radius=26, fill=(10, 16, 30, 238), outline=(*accent, 220), width=4)
    by = 964
    for b in bullets:
        for ln in _wrap_text(f"• {b}", f_bul, 710, max_lines=2):
            d.text((78, by), ln, font=f_bul, fill=(241, 245, 249, 255))
            by += 38
        by += 18
    q_bot = (post.beats[-1].headline if post.beats else "")[:46]
    if q_bot:
        d.text((78, 1188), f"คำถาม: {q_bot}", font=f_meta, fill=(*accent, 255))

    bot = _draw_robot_character(mood=mood, t=0.45, talk_level=0.72, out_size=(250, 236))
    canvas.alpha_composite(bot, (812, 996))
    d.text((48, h - 54), f"ที่มา: {post.source_name[:34]}", font=f_meta, fill=(203, 213, 225, 230))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(output_path, "PNG", optimize=True)
    return output_path


def _render_rant_photo_card(
    *,
    post: AILabPost,
    fonts_dir: Path,
    output_path: Path,
    hero_photo: Path | None = None,
) -> Path:
    """Rotates cleanly between Chat UI Screenshot, Real-Photo Reaction Card, and Comic Robot Stage!"""
    import hashlib
    h_idx = int(hashlib.sha256((post.title or "").encode("utf-8")).hexdigest()[:6], 16) % 3
    if hero_photo and hero_photo.is_file() and h_idx == 1:
        return _render_real_photo_rant_card(post=post, hero_photo=hero_photo, fonts_dir=fonts_dir, output_path=output_path)
    if h_idx != 2:
        return _render_chat_ui_card(post=post, fonts_dir=fonts_dir, output_path=output_path)

    w, h = 1080, 1350
    mood = getattr(post.beats[0], "mood", "angry_rant") if post.beats else "angry_rant"
    th = _theme(mood)
    accent: tuple[int, int, int] = th["accent"]  # type: ignore[assignment]
    accent2: tuple[int, int, int] = th["accent2"]  # type: ignore[assignment]
    chip_lbl: str = th["chip"]  # type: ignore[assignment]
    ink = (12, 18, 34, 255)

    canvas = _draw_comic_backdrop(w, h, mood, floor_y=848)
    d = ImageDraw.Draw(canvas)

    f_badge = ImageFont.truetype(str((fonts_dir / "Kanit-Bold.ttf").resolve()), 26)
    f_bold = ImageFont.truetype(str((fonts_dir / "Kanit-Bold.ttf").resolve()), 40)
    f_bul = ImageFont.truetype(str((fonts_dir / "Kanit-Medium.ttf").resolve()), 26)
    f_meta = ImageFont.truetype(str((fonts_dir / "Kanit-Medium.ttf").resolve()), 22)

    # Top bar
    pw = int(f_badge.getlength("AI บ่นมนุษย์!")) + 40
    d.rounded_rectangle([50, 42, 50 + pw, 94], radius=14, fill=(*accent, 255), outline=ink, width=4)
    d.text((70, 50), "AI บ่นมนุษย์!", font=f_badge, fill=(12, 18, 34, 255))

    today = datetime.now(ZoneInfo("Asia/Bangkok")).strftime("%d/%m/%Y")
    top_r = f"AI Daily Lab  •  {today}"
    d.text((w - 50 - f_meta.getlength(top_r), 54), top_r, font=f_meta, fill=(226, 232, 240, 240))

    # Speech bubble (top half)
    bx0, by0, bx1, by1 = 50, 118, w - 50, 408
    d.rounded_rectangle([bx0 + 9, by0 + 10, bx1 + 9, by1 + 10], radius=30, fill=(5, 8, 18, 200))
    d.rounded_rectangle([bx0, by0, bx1, by1], radius=30, fill=(252, 252, 254, 255), outline=ink, width=6)
    d.polygon([(w // 2 - 26, by1 - 5), (w // 2 + 26, by1 - 5), (w // 2, by1 + 42)], fill=(252, 252, 254, 255))
    d.line([(w // 2 - 26, by1 - 1), (w // 2, by1 + 42), (w // 2 + 26, by1 - 1)], fill=ink, width=6)
    d.line([(w // 2 - 20, by1 - 4), (w // 2 + 20, by1 - 4)], fill=(252, 252, 254, 255), width=8)

    cw_chip = int(f_badge.getlength(chip_lbl)) + 32
    d.rounded_rectangle([bx1 - 28 - cw_chip, by0 + 22, bx1 - 28, by0 + 68], radius=12, fill=(*accent2, 255), outline=ink, width=3)
    d.text((bx1 - 28 - cw_chip + 16, by0 + 28), chip_lbl, font=f_badge, fill=(12, 18, 34, 255))

    hy = by0 + 82
    for hl in _wrap_text(post.title, f_bold, bx1 - bx0 - 76, max_lines=3):
        d.text((bx0 + 36, hy), hl, font=f_bold, fill=(15, 23, 42, 255))
        hy += 56

    # Expressive cartoon robot sprite in center-lower hero zone
    bot = _draw_robot_character(mood=mood, t=0.45, talk_level=0.72, out_size=(540, 502))
    canvas.alpha_composite(bot, ((w - 540) // 2, 434))

    # Tight, well-proportioned bullets card below robot
    bullets = [b.strip() for b in (post.bullets or []) if b.strip()][:3]
    if bullets:
        wrapped_rows: list[list[str]] = [_wrap_text(f"• {b}", f_bul, w - 156, max_lines=2) for b in bullets]
        content_h = sum(len(r) * 38 + 14 for r in wrapped_rows) + 42
        ctop = 964
        cbot = min(ctop + content_h, h - 98)
        d.rounded_rectangle([50, ctop, w - 50, cbot], radius=22, fill=(12, 18, 36, 238), outline=(*accent, 210), width=4)
        by = ctop + 28
        for rows in wrapped_rows:
            for bl in rows:
                if by + 34 < cbot - 12:
                    d.text((78, by), bl, font=f_bul, fill=(241, 245, 249, 255))
                    by += 38
            by += 14

    d.line([(50, h - 68), (w - 50, h - 68)], fill=(*accent, 110), width=2)
    d.text((50, h - 50), "AI Daily Lab  •  บอทการ์ตูนขี้บ่นประจำวัน", font=f_meta, fill=(*accent, 255))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(output_path, "PNG", optimize=True)
    return output_path


def render_ai_photo_card(
    *,
    post: AILabPost,
    hero_photo: Path | None,
    fonts_dir: Path,
    output_path: Path,
) -> Path:
    """Renders vibrant comic cartoon card for 'AI บ่นมนุษย์', or sleek Dark-Tech card for news."""
    if "บ่นมนุษย์" in (post.category or ""):
        return _render_rant_photo_card(post=post, fonts_dir=fonts_dir, output_path=output_path, hero_photo=hero_photo)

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


_GEMINI_TTS_CIRCUIT_OPEN = False


def reset_gemini_tts_circuit() -> None:
    """Reset per-run Gemini TTS HTTP 429 circuit breaker (used by tests)."""
    global _GEMINI_TTS_CIRCUIT_OPEN
    _GEMINI_TTS_CIRCUIT_OPEN = False


def _synthesize_gemini_tts(text: str, out_raw: Path, api_key: str) -> bool:
    """Expressive sarcastic-yet-lovable Thai cartoon robot voice via Gemini 3.8 Flash TTS."""
    global _GEMINI_TTS_CIRCUIT_OPEN
    if _GEMINI_TTS_CIRCUIT_OPEN:
        return False
    model = os.environ.get("GEMINI_TTS_MODEL", "gemini-3.8-flash-tts").strip()
    voice = os.environ.get("GEMINI_TTS_VOICE", GEMINI_TTS_VOICE).strip() or GEMINI_TTS_VOICE
    style = (
        "A witty, expressive, slightly exasperated yet lovable young Thai cartoon AI robot doing stand-up comedy; "
        "playfully complaining and teasing human habits with brisk comedic timing, lively pitch variation, "
        "and natural human-like Thai speech — funny and engaging, never monotone or robotic."
    )
    body = {
        "model": model,
        "input": [
            {
                "type": "user_input",
                "content": [
                    {
                        "type": "text",
                        "text": " ".join((text or "").split()),
                        "annotations": [{"type": "speech_metadata", "style": style}],
                    }
                ],
            }
        ],
        "response_format": {"type": "audio"},
        "generation_config": {"speech_config": [{"voice": voice}]},
    }
    for attempt in range(3):
        try:
            resp = requests.post(
                GEMINI_TTS_ENDPOINT,
                headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                json=body,
                timeout=(15, 90),
            )
            if resp.ok:
                payload = resp.json()
                encoded = (payload.get("output_audio") or {}).get("data")
                if not encoded:
                    for step in reversed(payload.get("steps") or []):
                        if step.get("type") != "model_output":
                            continue
                        for part in step.get("content") or []:
                            if part.get("type") == "audio" and part.get("data"):
                                encoded = part["data"]
                                break
                        if encoded:
                            break
                if encoded:
                    out_raw.write_bytes(base64.b64decode(encoded))
                    return out_raw.exists() and out_raw.stat().st_size > 200
            if resp.status_code == 429:
                _GEMINI_TTS_CIRCUIT_OPEN = True
                logger.warning("Gemini TTS HTTP 429 — circuit breaker OPEN; switching remaining beats directly to Edge-TTS.")
                return False
            logger.warning("Gemini TTS HTTP %s (attempt %d/3)", resp.status_code, attempt + 1)
            if resp.status_code in (400, 401, 403, 404):
                return False
        except Exception as exc:
            logger.warning("Gemini TTS error (attempt %d/3): %s", attempt + 1, exc)
        time.sleep(2 * (attempt + 1))
    return False


def synthesize_thai_voice(text: str, out_wav: Path) -> float:
    """Human-like witty Thai voice via Gemini 3.8 Flash TTS (Puck), graceful Edge-TTS fallback."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if api_key:
        raw_audio = out_wav.with_suffix(".gemini_audio")
        if _synthesize_gemini_tts(text, raw_audio, api_key):
            try:
                subprocess.run(
                    ["ffmpeg", "-y", "-i", str(raw_audio), "-ar", "44100", "-ac", "2", str(out_wav)],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                raw_audio.unlink(missing_ok=True)
                with wave.open(str(out_wav), "rb") as wf:
                    return wf.getnframes() / float(wf.getframerate() or 44100)
            except Exception as exc:
                logger.warning("Gemini TTS ffmpeg convert failed (%s); falling back to Edge-TTS.", exc)
                raw_audio.unlink(missing_ok=True)

    mp3_path = out_wav.with_suffix(".mp3")
    last_exc: Exception | None = None
    for attempt, wait_s in enumerate((0.0, 2.5, 6.0, 12.0), start=1):
        if wait_s:
            time.sleep(wait_s)
        try:
            mp3_path.unlink(missing_ok=True)

            async def _run() -> None:
                comm = edge_tts.Communicate(text, VOICE_NAME, rate="+8%")
                await comm.save(str(mp3_path))

            asyncio.run(asyncio.wait_for(_run(), timeout=25))
            if mp3_path.exists() and mp3_path.stat().st_size > 200:
                last_exc = None
                break
        except Exception as exc:
            last_exc = exc
            logger.warning("AI Daily Lab Edge-TTS attempt %d/4 failed: %s", attempt, exc)
    if last_exc is not None and not (mp3_path.exists() and mp3_path.stat().st_size > 200):
        raise last_exc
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
    """Playful upbeat cartoon synth groove (pure numpy, zero copyright risk)."""
    sr = 44100
    n = int(sr * max(1.0, duration_sec))
    t = np.linspace(0.0, max(1.0, duration_sec), n, endpoint=False, dtype=np.float32)

    # Mischievous bouncy bass/pluck pattern at ~118 BPM (step = 0.254s)
    step_s = 60.0 / 118.0 / 2.0
    notes = np.array([261.63, 311.13, 392.00, 349.23, 293.66, 349.23, 392.00, 466.16], dtype=np.float32)
    step_idx = (t / step_s).astype(np.int32)
    local_t = np.mod(t, step_s)
    freq = notes[step_idx % len(notes)]
    env = np.exp(-local_t * 14.0)
    pluck = (0.55 * np.sin(2 * math.pi * freq * t) + 0.22 * np.sin(4 * math.pi * freq * t)) * env

    # Soft bass bounce on every 2nd step
    bass_freq = notes[(step_idx // 2) % len(notes)] * 0.5
    bass_env = np.exp(-np.mod(t, step_s * 2) * 7.5)
    bass = 0.45 * np.sin(2 * math.pi * bass_freq * t) * bass_env

    # Gentle warm pad glue
    pad = 0.14 * np.sin(2 * math.pi * 130.81 * t) + 0.10 * np.sin(2 * math.pi * 196.00 * t)
    mix = (pluck * 0.45 + bass * 0.35 + pad * 0.35)
    pcm = np.clip(mix * 3600.0, -32767, 32767).astype(np.int16)
    stereo = np.stack([pcm, pcm], axis=1)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(stereo.tobytes())


def _extract_frame_envelopes(wav_path: Path, frame_count: int, fps: int) -> np.ndarray:
    """Computes smoothed 0..1 audio RMS envelope per video frame for crisp lip-sync animation."""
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
        env = np.clip(env / (peak * 0.65), 0.0, 1.0)
    else:
        env[:] = 0.0
    # Snappy lip-sync smoothing (opens fast, closes cleanly)
    smooth = np.copy(env)
    for i in range(1, frame_count):
        alpha = 0.65 if env[i] > smooth[i - 1] else 0.42
        smooth[i] = (1.0 - alpha) * smooth[i - 1] + alpha * env[i]
    return smooth


LONGFORM_THRESHOLD_SEC = 180.0


def resolve_ai_video_dimensions(
    total_duration_sec: float,
    force_aspect: str | None = None,
) -> tuple[int, int, str]:
    """Selects output resolution strictly by duration (< 3 min = 9:16, >= 3 min = 16:9)."""
    forced = (force_aspect or os.environ.get("AI_LAB_FORCE_ASPECT", "")).strip()
    if forced == "16:9":
        return 1920, 1080, "16:9"
    if forced == "9:16":
        return 1080, 1920, "9:16"
    if float(total_duration_sec) >= LONGFORM_THRESHOLD_SEC:
        return 1920, 1080, "16:9"
    return 1080, 1920, "9:16"


def _draw_navy_studio_backdrop(w: int, h: int) -> Image.Image:
    """Deep navy-blue bookshelf studio with soft warm desk-lamp aura (MikeDev115 TH aesthetic)."""
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    xx = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    r = 9.0 + 10.0 * (1.0 - yy)
    g = 27.0 + 18.0 * (1.0 - abs(yy - 0.42))
    b = 51.0 + 26.0 * (1.0 - abs(yy - 0.42))
    # Soft warm lamp glow on upper-left
    lamp_d2 = ((xx - 0.14) * 1.4) ** 2 + ((yy - 0.22) * 1.1) ** 2
    lamp = np.exp(-lamp_d2 * 10.0)
    r = r + 52.0 * lamp
    g = g + 46.0 * lamp
    b = b + 28.0 * lamp
    # Subtle cool blue rim glow behind right-side host
    rim_d2 = ((xx - 0.78) * 1.2) ** 2 + ((yy - 0.65) * 1.0) ** 2
    rim = np.exp(-rim_d2 * 6.5)
    b = b + 36.0 * rim
    g = g + 14.0 * rim

    arr = np.stack([np.clip(r, 0, 255), np.clip(g, 0, 255), np.clip(b, 0, 255), np.full((h, w), 255.0)], axis=-1).astype(np.uint8)
    bg = Image.fromarray(arr, mode="RGBA")
    shelf = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shelf)
    shelf_step = max(120, h // 8)
    for y_s in range(shelf_step, h, shelf_step):
        sd.rectangle([0, y_s, w, y_s + 12], fill=(148, 163, 184, 34))
        x_b = 18
        idx = 0
        while x_b < w:
            bw = 26 + ((idx * 17 + y_s) % 34)
            bh = shelf_step - 30 - ((idx * 11) % 34)
            if (idx + y_s // shelf_step) % 5 != 0:
                col = (59, 130, 246, 26) if idx % 3 == 0 else ((226, 232, 240, 18) if idx % 3 == 1 else (30, 58, 138, 34))
                sd.rounded_rectangle([x_b, y_s - bh, x_b + bw, y_s - 2], radius=4, fill=col)
            x_b += bw + 10
            idx += 1
    shelf = shelf.filter(ImageFilter.GaussianBlur(radius=2.2))
    return Image.alpha_composite(bg, shelf)


def _compose_studio_beat_bg(
    *,
    post: AILabPost,
    beat_idx: int,
    fonts_dir: Path,
    width: int,
    height: int,
    aspect: str,
) -> Image.Image:
    """Clean Navy Studio + Dotted-Grid Whiteboard stage for the 30fps animated AI robot."""
    is_land = aspect == "16:9"
    beat = post.beats[beat_idx]
    total_beats = len(post.beats)
    mood = getattr(beat, "mood", "eye_roll") or "eye_roll"
    th = _theme(mood)
    accent: tuple[int, int, int] = th["accent"]  # type: ignore[assignment]
    chip_lbl: str = th["chip"]  # type: ignore[assignment]

    canvas = _draw_navy_studio_backdrop(width, height)
    d = ImageDraw.Draw(canvas)

    f_brand = ImageFont.truetype(str((fonts_dir / "Kanit-Bold.ttf").resolve()), 28 if is_land else 26)
    f_step = ImageFont.truetype(str((fonts_dir / "Kanit-Bold.ttf").resolve()), 22)
    f_tag = ImageFont.truetype(str((fonts_dir / "Kanit-Bold.ttf").resolve()), 24 if is_land else 22)
    f_head = ImageFont.truetype(str((fonts_dir / "Kanit-Bold.ttf").resolve()), 46 if is_land else 44)
    f_bul = ImageFont.truetype(str((fonts_dir / "Kanit-Medium.ttf").resolve()), 30 if is_land else 30)
    f_sub = ImageFont.truetype(str((fonts_dir / "Kanit-Medium.ttf").resolve()), 32 if is_land else 31)
    f_meta = ImageFont.truetype(str((fonts_dir / "Kanit-Medium.ttf").resolve()), 20)

    # 1. Clean top metadata pills
    top_y = 28 if is_land else 72
    pad_x = 56 if is_land else 50
    brand_txt = "AI Daily Lab • บอท"
    bw_pill = int(f_brand.getlength(brand_txt)) + 74
    d.rounded_rectangle([pad_x, top_y, pad_x + bw_pill, top_y + 54], radius=27, fill=(9, 23, 42, 210), outline=(148, 163, 184, 95), width=2)
    d.ellipse([pad_x + 20, top_y + 20, pad_x + 34, top_y + 34], fill=(*accent, 255))
    d.text((pad_x + 46, top_y + 10), brand_txt, font=f_brand, fill=(248, 250, 252, 255))

    chap_txt = f"{beat_idx + 1:02d}/{total_beats:02d} · {chip_lbl}"
    cw = int(f_step.getlength(chap_txt)) + 44
    d.rounded_rectangle([width - pad_x - cw, top_y + 2, width - pad_x, top_y + 52], radius=25, fill=(30, 58, 138, 195), outline=(147, 197, 253, 110), width=2)
    d.text((width - pad_x - cw + 22, top_y + 13), chap_txt, font=f_step, fill=(224, 242, 254, 255))

    # 2. Dotted-Grid Whiteboard panel
    if is_land:
        bx0, by0, bx1, by1 = 56, 108, 1216, 830
    else:
        bx0, by0, bx1, by1 = 50, 152, width - 50, 710

    # Soft shadow + white dotted board (subtle light slate dots!)
    d.rounded_rectangle([bx0 + 8, by0 + 12, bx1 + 8, by1 + 12], radius=30, fill=(2, 6, 23, 140))
    d.rounded_rectangle([bx0, by0, bx1, by1], radius=30, fill=(255, 255, 255, 255), outline=(203, 213, 225, 255), width=3)
    dot_step = 32
    for dy in range(by0 + 28, by1 - 24, dot_step):
        for dx in range(bx0 + 28, bx1 - 24, dot_step):
            d.ellipse([dx - 1, dy - 1, dx + 2, dy + 2], fill=(214, 222, 235, 255))

    # Header chip inside board
    tag_txt = (beat.tag or "AI บ่นมนุษย์").strip()
    tw = int(f_tag.getlength(tag_txt)) + 36
    d.rounded_rectangle([bx0 + 38, by0 + 32, bx0 + 38 + tw, by0 + 76], radius=22, fill=(239, 246, 255, 255), outline=(191, 219, 254, 255), width=2)
    d.text((bx0 + 56, by0 + 39), tag_txt, font=f_tag, fill=(30, 58, 138, 255))
    d.text((bx1 - 158, by0 + 40), "กระดานบ่น", font=f_tag, fill=(100, 116, 139, 255))

    # Navy headline + marker underline (padded cleanly below Thai descenders)
    hy = by0 + 104
    head_lines = _wrap_text(beat.headline or post.title, f_head, bx1 - bx0 - 110, max_lines=2)
    for hl in head_lines:
        d.text((bx0 + 40, hy), hl, font=f_head, fill=(11, 37, 69, 255))
        hy += 66
    d.rounded_rectangle([bx0 + 40, hy + 10, bx0 + 150, hy + 17], radius=4, fill=(29, 78, 216, 255))
    hy += 38

    # Key bullet card with soft highlight strip
    bul_txt = (beat.bullet or "").strip()
    if bul_txt and bul_txt != (beat.headline or "").strip():
        blines = _wrap_text(bul_txt, f_bul, bx1 - bx0 - 118, max_lines=3 if is_land else 2)
        bh = len(blines) * 44 + 26
        if hy + bh <= by1 - 80:
            d.rounded_rectangle([bx0 + 40, hy, bx1 - 40, hy + bh], radius=14, fill=(219, 234, 254, 195))
            d.ellipse([bx0 + 56, hy + 22, bx0 + 70, hy + 36], fill=(30, 58, 138, 255))
            ty = hy + 12
            for bl in blines:
                d.text((bx0 + 82, ty), bl, font=f_bul, fill=(15, 23, 42, 255))
                ty += 44
            hy += bh + 20

    # Additional supporting point on 16:9 longform space
    if is_land and post.bullets:
        extra = post.bullets[beat_idx % len(post.bullets)].strip()
        if extra and extra != bul_txt:
            elines = _wrap_text(extra, f_bul, bx1 - bx0 - 118, max_lines=2)
            eh = len(elines) * 44 + 26
            if hy + eh <= by1 - 82:
                d.rounded_rectangle([bx0 + 40, hy, bx1 - 40, hy + eh], radius=14, fill=(254, 240, 138, 195))
                d.ellipse([bx0 + 56, hy + 22, bx0 + 70, hy + 36], fill=(161, 98, 7, 255))
                ty = hy + 12
                for el in elines:
                    d.text((bx0 + 82, ty), el, font=f_bul, fill=(15, 23, 42, 255))
                    ty += 44

    # Bottom-left unobtrusive source attribution pill inside board
    src_txt = f"ที่มา: {(post.source_name or 'AI Daily Lab').strip()[:36]}"
    sw = int(f_meta.getlength(src_txt)) + 30
    d.rounded_rectangle([bx0 + 28, by1 - 54, bx0 + 28 + sw, by1 - 18], radius=18, fill=(15, 23, 42, 220))
    d.text((bx0 + 43, by1 - 48), src_txt, font=f_meta, fill=(226, 232, 240, 255))

    # 3. Clean calm non-bouncing Subtitle Pill
    if is_land:
        sx0, sy0, sx1, sy1 = 120, 882, width - 120, 1022
        max_sub_lines = 2
    else:
        sx0, sy0, sx1, sy1 = 50, 1390, width - 50, 1592
        max_sub_lines = 4

    d.rounded_rectangle([sx0, sy0, sx1, sy1], radius=22, fill=(8, 20, 38, 224), outline=(148, 163, 184, 80), width=2)
    sub_lines = _wrap_text(beat.spoken_script, f_sub, sx1 - sx0 - 68, max_lines=max_sub_lines)
    lh = 44
    total_sh = len(sub_lines) * lh
    cy = sy0 + (sy1 - sy0 - total_sh) / 2 - 2
    for sl in sub_lines:
        lw = f_sub.getlength(sl)
        d.text(((width - lw) / 2, cy), sl, font=f_sub, fill=(255, 255, 255, 255))
        cy += lh

    return canvas.convert("RGB")




def _editorial_lines(canvas, text, font_path, x, y, width, height, size, color, center=False):
    from PIL import ImageDraw, ImageFont
    import unicodedata
    draw = ImageDraw.Draw(canvas)
    text = ' '.join((text or '').split())
    for px in range(size, 23, -2):
        font = ImageFont.truetype(str(font_path), px)
        # Prefer complete phrases before splitting an unspaced Thai line.
        if px > (40 if size >= 60 else 34) and any(font.getlength(word) > width - 10 for word in text.split()):
            continue
        lines, part = [], ''
        for char in text:
            if font.getlength(part + char) > width - 10 and not unicodedata.category(char).startswith('M'):
                cut = part.rfind(' ')
                if cut < len(part) * .55:
                    cut = len(part)
                lines.append(part[:cut].strip())
                part = part[cut:].strip()
            part += char
        lines.append(part.strip())
        step = int(px * 1.48)
        if len(lines) > 1 and len(lines[-1]) < 5 and px > 36:
            continue
        if step * len(lines) <= height:
            break
    cap = max(1, height // step)
    if len(lines) > cap:
        lines = lines[:cap]
        lines[-1] = lines[-1][:-3] + '…'
    for j, line in enumerate(lines):
        left = x + (width - font.getlength(line)) / 2 if center else x
        top = y + (height - step * len(lines)) / 2 + j * step
        box = font.getbbox(line)
        draw.text((left, top + (step - box[3] - box[1]) / 2), line, font=font, fill=color)

_AI_LAB_THEMES = (
    # (name, bg_top, bg_bot, primary, accent, card_bg, ink, note_bg)
    ("purple_orange", "#4e2a84", "#271447", "#7c4dff", "#ff7a18", "#fff6ec", "#ffffff", "#d8b4fe"),
    ("cobalt_coral", "#1d3d8f", "#0d1f4f", "#3b82f6", "#ff6b4a", "#fff7f2", "#ffffff", "#bfdbfe"),
    ("teal_amber", "#0f5257", "#062a2e", "#14b8a6", "#f59e0b", "#fffbeb", "#ffffff", "#99f6e4"),
    ("indigo_lime", "#2a2b6e", "#14153d", "#6366f1", "#fb923c", "#fff7ed", "#ffffff", "#c7d2fe"),
    ("plum_cyan", "#5b2166", "#250c2b", "#a855f7", "#22d3ee", "#f5faff", "#ffffff", "#f5d0fe"),
    ("slate_sunset", "#2c354f", "#141928", "#60a5fa", "#ff7a18", "#fff8f1", "#ffffff", "#e2e8f0"),
)


def _safe_short_label(text: str, limit: int = 24) -> str:
    """Trim Thai headline at a word boundary without slicing words or leaving lone characters."""
    clean = " ".join((text or "").split()).strip()
    if len(clean) <= limit:
        return clean
    try:
        from pythainlp import word_tokenize
        out = ""
        for tok in word_tokenize(clean, keep_whitespace=True):
            if len(out) + len(tok) > limit and out.strip():
                break
            out += tok
        return out.strip() or clean[:limit].strip()
    except Exception:
        sp = clean[:limit].rfind(" ")
        if sp >= int(limit * 0.55):
            return clean[:sp].strip()
        # Keep Thai combining marks & leading vowels attached
        cut = limit
        while cut > 6 and clean[cut - 1] in "เแโใไ":
            cut -= 1
        while cut < len(clean) and clean[cut] in "ะาำๅัิีึืุู็่้๊๋์":
            cut += 1
        return clean[:cut].strip()


def _motion_scene(post, idx, fonts_dir, env, fps, w, h, hero_photo: Path | None = None):
    from PIL import Image, ImageDraw, ImageOps
    import hashlib, math
    beat = post.beats[idx]
    font = fonts_dir / 'Kanit-Bold.ttf'
    digest = int(hashlib.sha256(f"{post.title}|{idx}".encode("utf-8")).hexdigest()[:8], 16)
    theme_idx = (digest + datetime.now(ZoneInfo("Asia/Bangkok")).toordinal()) % len(_AI_LAB_THEMES)
    _, bg_top, bg_bot, primary, accent, card_bg, ink, note_bg = _AI_LAB_THEMES[theme_idx]
    layout = idx % 4  # 0=Real-photo/Hook banner, 1=Chat screenshot bubble, 2=After real-photo insight, 3=3-step puzzle stack
    n = len(env)
    title = beat.headline or post.title
    bullet = (beat.bullet or '').strip()
    if bullet == title.strip():
        bullet = ''

    def label(*args):
        _editorial_lines(base, args[0], font, *args[1:])

    has_photo = bool(hero_photo and Path(hero_photo).is_file())
    if has_photo and layout in (0, 2):
        # REAL contextual / article photo full-bleed behind the robot & hook headline!
        with Image.open(hero_photo) as src_ph:
            bg_img = ImageOps.fit(src_ph.convert('RGB'), (1080, 1920), Image.Resampling.LANCZOS)
        scrim = Image.new('RGBA', (1080, 1920), (0, 0, 0, 0))
        sd = ImageDraw.Draw(scrim)
        for yy in range(1920):
            if yy < 560:
                al = int(218 * (1 - (yy / 560) * 0.45))
            elif yy > 1180:
                al = int(225)
            else:
                al = 115
            sd.line([(0, yy), (1080, yy)], fill=(12, 14, 28, al))
        base = Image.alpha_composite(bg_img.convert('RGBA'), scrim).convert('RGB')
    else:
        base = ImageOps.colorize(Image.linear_gradient('L').resize((1080, 1920)), bg_bot, bg_top)
        glow = Image.new('RGBA', (1080, 1920), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        gd.ellipse((-120, 420, 560, 1100), fill=(255, 255, 255, 26))
        gd.ellipse((620, 140, 1200, 720), fill=(*Image.new('RGB', (1, 1), accent).getpixel((0, 0)), 44))
        gd.ellipse((100, 1080, 980, 1840), fill=(*Image.new('RGB', (1, 1), primary).getpixel((0, 0)), 54))
        base = Image.alpha_composite(base.convert('RGBA'), glow).convert('RGB')
    d = ImageDraw.Draw(base)

    # Top-left clean brand mark "AI Daily Lab." with orange dot
    f_brand = ImageFont.truetype(str(font), 38)
    bw = int(f_brand.getlength("AI Daily Lab"))
    d.text((74, 62), "AI Daily Lab", font=f_brand, fill=ink)
    d.ellipse((74 + bw + 4, 92, 74 + bw + 16, 104), fill=accent)

    bot_x, bot_y, bot_size = 290, 760, 430
    mood_map = {'happy': 'laughing', 'celebrate': 'smug', 'thinking': 'facepalm'}
    raw_mood = getattr(beat, 'mood', None) or ('shocked' if layout == 0 else 'facepalm' if layout == 1 else 'laughing' if layout == 2 else 'smug')
    mood = mood_map.get(raw_mood, raw_mood)

    if layout == 0:
        # Beat 0: Strong scroll-stopping HOOK stamp + giant headline + tilted orange highlight pill + robot!
        hook_stamp = ("ถามจริง…", "อย่าเพิ่งเลื่อน!", "โดนจับได้!")[digest % 3]
        f_hs = ImageFont.truetype(str(font), 34)
        hsw = int(f_hs.getlength(hook_stamp)) + 52
        d.rounded_rectangle((540 - hsw // 2, 134, 540 + hsw // 2, 200), radius=32, fill="#e11d48", outline="#ffffff", width=4)
        d.text((540 - f_hs.getlength(hook_stamp) / 2, 141), hook_stamp, font=f_hs, fill="#ffffff")
        label(title, 72, 224, 936, 260, 72, ink, True)
        if bullet:
            pill = Image.new('RGBA', (860, 136), (0, 0, 0, 0))
            pd = ImageDraw.Draw(pill)
            pd.rounded_rectangle((8, 12, 852, 124), radius=50, fill=accent)
            _editorial_lines(pill, _safe_short_label(bullet, 32), font, 32, 18, 796, 98, 46, ink, True)
            rot = pill.rotate(2.0, resample=Image.Resampling.BICUBIC, expand=True)
            base.paste(rot, (540 - rot.width // 2, 492), rot)
        bot_x, bot_y, bot_size = (600, 770, 390) if has_photo else (290, 690, 490)
    elif layout == 1:
        # Beat 1: Dark-mode Chat UI Screenshot bubble (มนุษย์ vs AI!) instead of flat sticky note!
        wx0, wy0, wx1, wy1 = 72, 168, 1008, 742
        d.rounded_rectangle((wx0, wy0, wx1, wy1), radius=34, fill=(17, 24, 39, 245), outline=(71, 85, 105), width=4)
        for di, dc in enumerate(("#ef4444", "#facc15", "#22c55e")):
            d.ellipse((wx0 + 28 + di * 28, wy0 + 24, wx0 + 46 + di * 28, wy0 + 42), fill=dc)
        f_ch = ImageFont.truetype(str(font), 26)
        d.text((wx0 + 128, wy0 + 18), "แชทจริง: มนุษย์ vs AI Bot", font=f_ch, fill="#94a3b8")
        d.line((wx0 + 2, wy0 + 66, wx1 - 2, wy0 + 66), fill="#334155", width=2)
        # Human blue bubble right
        d.rounded_rectangle((220, wy0 + 114, wx1 - 36, wy0 + 340), radius=26, fill="#2563eb")
        d.text((224, wy0 + 82), "คุณ (มนุษย์)", font=f_ch, fill="#93c5fd")
        _editorial_lines(base, title, font, 248, wy0 + 132, 700, 186, 44, "#ffffff", False)
        # AI reply bubble left
        d.rounded_rectangle((wx0 + 36, wy0 + 402, 850, wy0 + 536), radius=26, fill="#1e293b", outline=accent, width=3)
        d.text((wx0 + 40, wy0 + 368), "AI Bot ตอบกลับ", font=f_ch, fill=accent)
        _editorial_lines(base, bullet or "เดี๋ยวนะครับ… ขอผมประมวลผลแป๊บ!", font, wx0 + 62, wy0 + 416, 720, 108, 36, "#f8fafc", False)
        bot_x, bot_y, bot_size = 330, 774, 440
    elif layout == 2:
        # Beat 2: Clean cream card "หลัง" with purple & orange stacked pills + happy robot
        bot_x, bot_y, bot_size = 325, 162, 430
        d.rounded_rectangle((96, 578, 984, 1146), radius=48, fill=card_bg)
        label("หลัง", 140, 616, 800, 110, 78, "#22183a", True)
        d.rounded_rectangle((150, 754, 930, 898), radius=34, fill=primary)
        label(_safe_short_label(title, 32), 180, 764, 720, 122, 46, ink, True)
        d.rounded_rectangle((150, 928, 930, 1072), radius=34, fill=accent)
        label(_safe_short_label(bullet or "สรุปชัด ทำตามได้ทันที!", 34), 180, 938, 720, 122, 44, ink, True)
    else:
        # Beat 3: Orange headline banner + white sub-pill + 3 stacked puzzle cards + cheerful robot
        d.rounded_rectangle((84, 168, 996, 316), radius=42, fill=accent)
        label(_safe_short_label(title, 30), 112, 178, 856, 126, 56, ink, True)
        if bullet:
            d.rounded_rectangle((124, 338, 956, 430), radius=36, fill=card_bg)
            label(_safe_short_label(bullet, 38), 148, 346, 784, 76, 36, "#22183a", True)
        steps = [_safe_short_label(b.headline, 24) for b in post.beats[:3]]
        colors = [primary, accent, card_bg]
        txt_cols = [ink, ink, "#22183a"]
        for s_i, (stxt, sc, tc) in enumerate(zip(steps, colors, txt_cols)):
            sy = 496 + s_i * 184
            d.rounded_rectangle((86, sy, 636, sy + 158), radius=36, fill=sc)
            label(f"{s_i + 1}. {stxt}", 118, sy + 18, 490, 122, 34, tc, False)
        bot_x, bot_y, bot_size = 640, 620, 390

    chunks = _wrap_text(beat.spoken_script, ImageFont.truetype(str(font), 46), 780, max_lines=200) or ['']
    weights = [max(1, len(c)) for c in chunks]
    ends = np.cumsum(weights) * n / sum(weights)
    last = -1
    for frame in range(n):
        t = frame / fps
        part = min(len(chunks) - 1, int(np.searchsorted(ends, frame, side='right')))
        if part != last:
            layer = base.copy()
            pen_sub = ImageDraw.Draw(layer)
            pen_sub.rounded_rectangle((74, 1264, 926, 1512), radius=34, fill=(14, 10, 28))
            _editorial_lines(layer, chunks[part], font, 104, 1284, 792, 210, 46, ink, True)
            last = part
        out = layer.copy()
        pen = ImageDraw.Draw(out)
        bot = _draw_robot_character(mood=mood, t=t, talk_level=float(env[frame]), out_size=(bot_size, bot_size)).convert('RGBA')
        out.paste(bot, (bot_x, bot_y + int(10 * math.sin(3 * t))), bot)
        # Subtle progress bar
        pen.rounded_rectangle((100, 1546, 894, 1558), 6, fill="#4c3b6d")
        pen.rounded_rectangle((100, 1546, 100 + int(794 * (idx + (frame + 1) / n) / max(1, len(post.beats))), 1558), 6, fill=accent)
        if (w, h) != out.size:
            wide = Image.new('RGB', (w, h), bg_bot)
            small = ImageOps.contain(out, (w, h))
            wide.paste(small, ((w - small.width) // 2, (h - small.height) // 2))
            out = wide
        yield out.tobytes()

def render_ai_reel(
    *,
    post: AILabPost,
    hero_photo: Path | None,
    fonts_dir: Path,
    work_dir: Path,
    output_path: Path,
    force_aspect: str | None = None,
) -> tuple[Path, float]:
    """Renders animated talking cartoon AI robot video blended with real contextual photos (auto 9:16 < 3 min, 16:9 >= 3 min)."""
    fps = 30
    fade_frames = 7  # smooth scene transition
    style = os.environ.get("AI_LAB_VISUAL_STYLE", "auto").strip().lower()
    if not post.beats or any(not b.spoken_script.strip() for b in post.beats):
        raise ValueError("Each AI Lab scene needs spoken content")

    # Step 1: Synthesize all beat voices first so exact duration decides 9:16 vs 16:9
    voice_paths: list[Path] = []
    beat_envs: list[np.ndarray] = []
    beat_moods: list[str] = []
    beat_accents: list[tuple[int, int, int]] = []

    for idx, beat in enumerate(post.beats):
        wav = work_dir / f"beat_{idx:02d}.wav"
        dur = synthesize_thai_voice(beat.spoken_script, wav)
        voice_paths.append(wav)
        mood = getattr(beat, "mood", "eye_roll") or "eye_roll"
        beat_moods.append(mood)
        beat_accents.append(_theme(mood)["accent"])  # type: ignore[arg-type]
        n_frames = max(fps, int(round((dur + (0.14 if idx < len(post.beats) - 1 else 0.40)) * fps)))
        beat_envs.append(_extract_frame_envelopes(wav, n_frames, fps))

    total_frames = sum(len(e) for e in beat_envs)
    total_dur = total_frames / fps

    # Step 2: Select canvas strictly by duration (< 180s -> 9:16, >= 180s -> 16:9)
    w, h, aspect = resolve_ai_video_dimensions(total_dur, force_aspect=force_aspect)
    # Align and concatenate narration WAV cleanly to exact frame durations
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

    concat_txt = work_dir / "audio_concat.txt"
    concat_txt.write_text("".join(f"file '{p.resolve()}'\n" for p in aligned_wavs), encoding="utf-8")
    concat_wav = work_dir / "voice_concat.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c:a", "pcm_s16le", str(concat_wav)],
        check=True,
    )

    bgm_wav = work_dir / "bgm.wav"
    generate_ambient_synth(total_dur + 1.5, bgm_wav)
    mixed_wav = work_dir / "mixed_audio.wav"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-i", str(concat_wav), "-i", str(bgm_wav),
            "-filter_complex", "[0:a]volume=1.0[va];[1:a]volume=0.08[ba];[va][ba]amix=inputs=2:duration=first:dropout_transition=2[aout]",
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

    for idx, env in enumerate(beat_envs):
        for pixels in _motion_scene(post, idx, fonts_dir, env, fps, w, h, hero_photo=hero_photo):
            proc.stdin.write(pixels)
    proc.stdin.close()
    ret = proc.wait()
    if ret != 0:
        raise RuntimeError(f"ffmpeg video pipe exited with code {ret}")

    return output_path, round(total_dur, 1)
