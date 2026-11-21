"""Custom eye renderer for Vector's 184x96 face screen.

Every style is drawn with Pillow, so you can add your own by writing one
function and registering it in STYLES.
"""
from __future__ import annotations

import colorsys
import io
import random

from PIL import Image, ImageDraw

SCREEN_W, SCREEN_H = 184, 96


def hsv_to_rgb(hue: float, sat: float, val: float = 1.0) -> tuple[int, int, int]:
    r, g, b = colorsys.hsv_to_rgb(hue % 1.0, max(0.0, min(1.0, sat)), val)
    return int(r * 255), int(g * 255), int(b * 255)


def _canvas():
    img = Image.new("RGB", (SCREEN_W, SCREEN_H), (0, 0, 0))
    return img, ImageDraw.Draw(img)


def _eye_boxes(w=44, h=52, gap=36):
    cx, cy = SCREEN_W // 2, SCREEN_H // 2
    left = (cx - gap // 2 - w, cy - h // 2, cx - gap // 2, cy + h // 2)
    right = (cx + gap // 2, cy - h // 2, cx + gap // 2 + w, cy + h // 2)
    return left, right


def classic(color):
    img, d = _canvas()
    for box in _eye_boxes():
        d.rounded_rectangle(box, radius=12, fill=color)
    return img


def wide(color):
    img, d = _canvas()
    for box in _eye_boxes(w=52, h=68, gap=28):
        d.rounded_rectangle(box, radius=18, fill=color)
    return img


def happy(color):
    img, d = _canvas()
    for x0, y0, x1, y1 in _eye_boxes(h=44):
        d.arc((x0, y0 + 10, x1, y1 + 30), start=200, end=340, fill=color, width=12)
    return img


def angry(color):
    img, d = _canvas()
    (l0, t, l1, b), (r0, _, r1, _) = _eye_boxes(h=44)
    d.polygon([(l0, t + 4), (l1, t + 18), (l1, b), (l0, b)], fill=color)
    d.polygon([(r0, t + 18), (r1, t + 4), (r1, b), (r0, b)], fill=color)
    return img


def sleepy(color):
    img, d = _canvas()
    for x0, y0, x1, y1 in _eye_boxes():
        mid = (y0 + y1) // 2
        d.rounded_rectangle((x0, mid - 4, x1, mid + 8), radius=6, fill=color)
    return img


def scanner(color):
    """One wide visor bar, like a cyclops scanner."""
    img, d = _canvas()
    d.rounded_rectangle((20, 36, SCREEN_W - 20, 60), radius=12, fill=color)
    d.rectangle((84, 30, 100, 66), fill=(255, 255, 255))
    return img


def pixel(color):
    img, d = _canvas()
    cell = 8
    for x0, y0, x1, y1 in _eye_boxes(w=40, h=48):
        for x in range(x0, x1, cell):
            for y in range(y0, y1, cell):
                d.rectangle((x + 1, y + 1, x + cell - 1, y + cell - 1), fill=color)
    return img


def matrix(color, seed=None):
    """Digital-rain eyes: green code falling inside eye shapes."""
    rnd = random.Random(seed)
    img, d = _canvas()
    mask = Image.new("L", (SCREEN_W, SCREEN_H), 0)
    md = ImageDraw.Draw(mask)
    for box in _eye_boxes(w=48, h=60):
        md.rounded_rectangle(box, radius=14, fill=255)
    rain = Image.new("RGB", (SCREEN_W, SCREEN_H), (0, 0, 0))
    rd = ImageDraw.Draw(rain)
    for x in range(0, SCREEN_W, 6):
        head = rnd.randint(0, SCREEN_H)
        for y in range(0, SCREEN_H, 7):
            dist = (head - y) % SCREEN_H
            fade = max(0.15, 1 - dist / 60)
            c = tuple(int(ch * fade) for ch in color)
            rd.text((x, y), rnd.choice("01アイウエオカキク"), fill=c)
    img.paste(rain, (0, 0), mask)
    return img


STYLES = {
    "classic": classic,
    "wide": wide,
    "happy": happy,
    "angry": angry,
    "sleepy": sleepy,
    "scanner": scanner,
    "pixel": pixel,
    "matrix": matrix,
}


def render(style: str, hue: float, saturation: float) -> Image.Image:
    fn = STYLES.get(style, classic)
    return fn(hsv_to_rgb(hue, saturation))


def from_upload(data: bytes) -> Image.Image:
    """Fit any uploaded picture onto the face screen."""
    img = Image.open(io.BytesIO(data)).convert("RGB")
    img.thumbnail((SCREEN_W, SCREEN_H))
    canvas = Image.new("RGB", (SCREEN_W, SCREEN_H), (0, 0, 0))
    canvas.paste(img, ((SCREEN_W - img.width) // 2, (SCREEN_H - img.height) // 2))
    return canvas


def to_png(img: Image.Image, scale: int = 2) -> bytes:
    buf = io.BytesIO()
    img.resize((img.width * scale, img.height * scale), Image.NEAREST).save(buf, "PNG")
    return buf.getvalue()
