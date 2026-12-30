#!/usr/bin/env python3
"""Full video pipeline: script.json -> voiceover (espeak-ng) -> slideshow + subtitles -> MP4.

Usage:
    python video_pipeline/make_video.py video_pipeline/script.json -o output/video.mp4

Dependencies (already installed in /home/user/videoenv):
    moviepy, pillow, pyttsx3, espeakng-loader, imageio-ffmpeg
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
import textwrap

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image, ImageDraw, ImageFilter

from moviepy import (
    AudioFileClip,
    CompositeAudioClip,
    CompositeVideoClip,
    ImageClip,
    TextClip,
    afx,
    concatenate_videoclips,
)

from video_pipeline.gpt_sovits import synthesize_gsv
from video_pipeline.tts import synthesize


def _tts_segment(text: str, out_wav: str, script: dict, rate: int, voice: str | None) -> str:
    """Pick the TTS backend: GPT-SoVITS (voice cloning) or local espeak-ng."""
    backend = str(script.get("backend", "espeak")).lower()
    if backend in ("gpt_sovits", "gsv", "gpt-sovits"):
        return synthesize_gsv(text, out_wav, script.get("gsv", {}))
    return synthesize(text, out_wav, rate=rate, voice=voice)

FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REGULAR = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

# A nice set of gradient palettes (top-left color -> bottom-right color)
PALETTES = [
    ("#0f2027", "#2c5364", "#203a43"),
    ("#1a1a2e", "#16213e", "#0f3460"),
    ("#232526", "#414345", "#2b2b2b"),
    ("#3a1c71", "#d76d77", "#af7ac5"),
    ("#134e4a", "#0f766e", "#14b8a6"),
    ("#42275a", "#734b6d", "#5b3a6b"),
    ("#0b486b", "#f56217", "#1d3557"),
    ("#1e3c72", "#2a5298", "#1b3b6f"),
]


def _hex_to_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))


def make_gradient(path: str, size: tuple[int, int], seed: int | None = None) -> str:
    """Create a pretty diagonal gradient background with subtle bokeh circles."""
    import numpy as np

    w, h = size
    rng = random.Random(seed)
    palette = rng.choice(PALETTES)
    c1, c2, c3 = (_hex_to_rgb(palette[0]), _hex_to_rgb(palette[1]), _hex_to_rgb(palette[2]))

    # Diagonal 3-stop gradient via numpy (fast)
    xs = np.linspace(0, 1, w, dtype=np.float32)[None, :]
    ys = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    t = (xs + ys) / 2.0  # 0..1 across the image

    c1a, c2a, c3a = (np.array(c, dtype=np.float32) for c in (c1, c2, c3))
    first = c1a + (c2a - c1a) * np.clip(t / 0.5, 0, 1)[..., None]
    second = c2a + (c3a - c2a) * np.clip((t - 0.5) / 0.5, 0, 1)[..., None]
    grad = np.where(t[..., None] < 0.5, first, second)
    img = Image.fromarray(grad.astype("uint8"), "RGB")

    # Add soft bokeh circles for depth
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    for _ in range(18):
        r = rng.randint(w // 12, w // 4)
        cx, cy = rng.randint(0, w), rng.randint(0, h)
        alpha = rng.randint(10, 28)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 255, 255, alpha))
    overlay = overlay.filter(ImageFilter.GaussianBlur(radius=40))
    img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    img.save(path, quality=95)
    return path


def prep_image(path: str, size: tuple[int, int]) -> str:
    """Center-crop + resize any image to cover exactly `size` (for AI-generated images)."""
    w, h = size
    img = Image.open(path).convert("RGB")
    iw, ih = img.size
    scale = max(w / iw, h / ih)
    nw, nh = int(iw * scale + 0.5), int(ih * scale + 0.5)
    img = img.resize((nw, nh), Image.LANCZOS)
    left = (nw - w) // 2
    top = (nh - h) // 2
    img = img.crop((left, top, left + w, top + h))
    out = os.path.splitext(path)[0] + f"_{w}x{h}.jpg"
    img.save(out, quality=92)
    return out


def wrap_lines(text: str, max_chars: int = 42) -> str:
    return "\n".join(textwrap.wrap(text, width=max_chars)) or text


def build_video(script: dict, out_path: str, build_dir: str = "video_pipeline/build") -> str:
    os.makedirs(build_dir, exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)

    width, height = script.get("resolution", [1280, 720])
    fps = script.get("fps", 24)
    voice = script.get("voice")
    rate = script.get("rate", 170)
    title = script.get("title", "")
    segments = script.get("segments", [])
    if not segments:
        raise SystemExit("script.json has no segments")

    clips = []
    total_audio = []

    for i, seg in enumerate(segments):
        text = seg["text"].strip()
        narration = seg.get("narration", text)

        # 1. Voiceover
        wav = os.path.join(build_dir, f"seg_{i:02d}.wav")
        _tts_segment(narration, wav, script, rate, voice)
        audio = AudioFileClip(wav)
        dur = audio.duration + 0.35  # small breathing pause

        # 2. Background image (AI image path, gradient, or plain color)
        if seg.get("image") and os.path.exists(seg["image"]):
            bg_path = prep_image(seg["image"], (width, height))
        else:
            bg_path = os.path.join(build_dir, f"bg_{i:02d}.jpg")
            make_gradient(bg_path, (width, height), seed=i if not seg.get("random_bg") else None)

        bg = ImageClip(bg_path).with_duration(dur)
        # Slow zoom-in (Ken Burns) for a living feel
        bg = bg.resized(lambda t: 1.02 + 0.0006 * t)

        layers = [bg.with_position(("center", "center"))]

        # 3. Big heading (optional per-segment `heading`)
        y_cursor = 0.16 * height
        heading = seg.get("heading") or (title if i == 0 and title else None)
        if heading:
            h_txt = TextClip(
                font=FONT_BOLD,
                text=wrap_lines(heading, 30),
                font_size=58,
                color="white",
                stroke_color="black",
                stroke_width=3,
                method="caption",
                text_align="center",
                size=(width - 160, None),
            ).with_duration(dur)
            layers.append(h_txt.with_position(("center", int(y_cursor))))

        # 4. Subtitle at the bottom
        sub = TextClip(
            font=FONT_REGULAR,
            text=wrap_lines(text, 46),
            font_size=42,
            color="white",
            stroke_color="black",
            stroke_width=4,
            method="caption",
            text_align="center",
            size=(width - 120, None),
            bg_color=(0, 0, 0, 0),
        ).with_duration(dur)
        layers.append(sub.with_position(("center", int(height - sub.size[1] - 56))))

        comp = CompositeVideoClip(layers, size=(width, height)).with_duration(dur)
        comp = comp.with_audio(audio)
        clips.append(comp)
        total_audio.append(audio)

    # Concatenate with crossfade
    final = concatenate_videoclips(clips, method="compose", padding=-0.25)
    final = final.with_fps(fps).with_duration(final.duration)

    # Optional background music
    if script.get("music") and os.path.exists(script["music"]):
        music = AudioFileClip(script["music"]).subclipped(0, final.duration)
        music = music.with_volume_scaled(script.get("music_volume", 0.12))
        music = music.with_effects([afx.AudioFadeIn(1.0), afx.AudioFadeOut(1.5)])
        final = final.with_audio(CompositeAudioClip([final.audio, music]))

    final.write_videofile(
        out_path,
        codec="libx264",
        audio_codec="aac",
        fps=fps,
        preset="medium",
        threads=4,
        logger=None,
    )
    print(f"✅ Video ready: {out_path}")
    return out_path


def main():
    ap = argparse.ArgumentParser(description="Build a video from a JSON script")
    ap.add_argument("script", help="Path to script.json")
    ap.add_argument("-o", "--output", default="output/video.mp4", help="Output mp4 path")
    ap.add_argument("--build-dir", default="video_pipeline/build")
    args = ap.parse_args()

    with open(args.script, "r", encoding="utf-8") as f:
        script = json.load(f)

    build_video(script, args.output, build_dir=args.build_dir)


if __name__ == "__main__":
    main()
