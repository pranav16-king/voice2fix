"""Synthetic road and street photographs for the Extension 04 demonstration and tests.

These are DRAWN scenes, clearly labelled as such. They show that the comparison pipeline
works; they are not evidence of any real repair and say nothing about real-photo accuracy.
"""

from __future__ import annotations

import io
from datetime import datetime, timedelta, timezone

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

WIDTH, HEIGHT = 800, 600


def scene(place: int, *, shot: int = 0, pothole: bool = False, patch: bool = False) -> Image.Image:
    """`place` fixes the landmarks; `shot` changes viewpoint, light, shadows and grain."""
    world, camera = np.random.default_rng(place), np.random.default_rng(place * 1000 + shot + 1)
    ground = world.integers(70, 150, (HEIGHT // 6, WIDTH // 6)).astype(np.uint8)
    image = Image.fromarray(ground).resize((WIDTH, HEIGHT), Image.Resampling.BICUBIC).convert("RGB")
    draw = ImageDraw.Draw(image)
    shift = int(camera.integers(-35, 36)) if shot else 0  # the far wall moves differently from the road
    for _ in range(26):  # buildings, signs and poles that identify the place
        x, y = int(world.integers(0, WIDTH - 90)), int(world.integers(0, 170))
        w, h = int(world.integers(20, 90)), int(world.integers(20, 80))
        colour = tuple(int(c) for c in world.integers(20, 235, 3))
        draw.rectangle([x + shift, y, x + w + shift, y + h], fill=colour, outline=(10, 10, 10), width=3)
    for _ in range(90):  # stones and road markings
        x, y = int(world.integers(0, WIDTH)), int(world.integers(230, HEIGHT))
        r = int(world.integers(3, 11))
        shade = int(world.integers(30, 220))
        draw.polygon([(x - r, y), (x, y - r), (x + r, y + 2), (x - 1, y + r)], fill=(shade, shade, shade))
    draw.line([(0, 225), (WIDTH, 232)], fill=(230, 210, 60), width=8)
    if pothole:
        angles = np.linspace(0, 2 * np.pi, 22)
        rim = [(400 + np.cos(a) * (130 + world.integers(-22, 23)), 420 + np.sin(a) * (75 + world.integers(-14, 15)))
               for a in angles]
        draw.polygon(rim, fill=(22, 18, 14), outline=(160, 140, 110), width=6)
    if patch:
        draw.ellipse([262, 340, 538, 500], fill=(58, 58, 62), outline=(95, 95, 98), width=3)
    if shot:
        for _ in range(9):  # things that differ between two visits: litter, shadows, wet patches
            x, y = int(camera.integers(0, WIDTH)), int(camera.integers(240, HEIGHT))
            draw.ellipse([x, y, x + int(camera.integers(30, 120)), y + int(camera.integers(15, 60))],
                         fill=tuple(int(c) for c in camera.integers(40, 200, 3)))
        dx, dy = (float(v) for v in camera.uniform(-30, 30, 2))
        tilt = float(camera.uniform(-4, 4))
        image = image.rotate(tilt, resample=Image.Resampling.BICUBIC, translate=(dx, dy), fillcolor=(90, 90, 90))
    pixels = np.asarray(image, dtype=np.float32)
    if shot:
        light = np.linspace(camera.uniform(0.7, 1.0), camera.uniform(1.0, 1.3), WIDTH)[None, :, None]
        pixels = pixels * light
    pixels += camera.normal(0, 7, pixels.shape)
    image = Image.fromarray(np.clip(pixels, 0, 255).astype(np.uint8))
    draw = ImageDraw.Draw(image)
    draw.rectangle([0, HEIGHT - 26, 250, HEIGHT], fill=(0, 0, 0))
    draw.text((8, HEIGHT - 20), "SYNTHETIC DEMO IMAGE - NOT REAL", fill=(255, 255, 255))
    return image


def jpeg(image: Image.Image, *, quality: int = 90, captured: datetime | None = None,
         gps: tuple[float, float] | None = None) -> bytes:
    exif = Image.Exif()
    if captured:
        local = captured.astimezone(timezone(timedelta(hours=5, minutes=30)))
        exif.get_ifd(0x8769)[36867] = local.strftime("%Y:%m:%d %H:%M:%S")
        exif.get_ifd(0x8769)[36881] = "+05:30"
    if gps:
        def parts(value: float) -> tuple[float, float, float]:
            degrees = int(abs(value))
            minutes = int((abs(value) - degrees) * 60)
            return (float(degrees), float(minutes), round((abs(value) - degrees - minutes / 60) * 3600, 4))

        block = exif.get_ifd(0x8825)
        block[1], block[2] = ("N" if gps[0] >= 0 else "S"), parts(gps[0])
        block[3], block[4] = ("E" if gps[1] >= 0 else "W"), parts(gps[1])
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=quality, exif=exif.tobytes())
    return buffer.getvalue()


def soften(image: Image.Image) -> Image.Image:
    return image.filter(ImageFilter.GaussianBlur(9))
