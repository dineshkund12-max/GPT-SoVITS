#!/usr/bin/env python3
"""Vertical YouTube Shorts builder (1080x1920) with ASS/libass subtitles.

Why this exists: Pillow (used by make_video.py) has no raqm support in this
environment, so Devanagari conjuncts/matras render incorrectly. ffmpeg's
libass filter with HarfBuzz + FriBidi shapes Hindi perfectly.

Pipeline:
    script.json (segments: narration + on-screen text + image)
      -> per-segment TTS wav (espeak-ng, Hindi voice 'inc/hi')
      -> one ASS subtitle file (headline + word-synced-ish caption)
      -> ffmpeg: concat images + narration + music bed + ass filter -> MP4

Usage:
    python video_pipeline/make_shorts.py video_pipeline/shorts/three_baje/script.json \
        -o output/shorts/three_baje.mp4
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import wave

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from moviepy import AudioFileClip, CompositeAudioClip

from video_pipeline.gpt_sovits import synthesize_gsv
from video_pipeline.tts import synthesize

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS_DIR = os.path.join(HERE, "fonts")
FONT_NAME = "Noto Sans Devanagari"  # name inside Devanagari-Bold.ttf

# ASS colours are &HAABBGGRR (alpha 00 = opaque)
WHITE = "&H00FFFFFF"
RED = "&H002020D0"      # BGR -> red-ish (D0 20 20)
BLACK = "&H00000000"


def _ffmpeg_exe() -> str:
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


def _wav_duration(path: str) -> float:
    """Read wav duration using the stdlib wave module (no ffprobe needed)."""
    with wave.open(path, "rb") as w:
        return w.getnframes() / float(w.getframerate())


def _ass_time(t: float) -> str:
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _ass_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "(").replace("}", ")")


# Measured with Pillow: at 74px Noto Devanagari Bold in 1080px width
# (940px usable after 70px margins) ~29 chars fit per line. Hook is 92px
# -> ~23 chars per line.
CAPTION_MAX_CHARS = 28
HOOK_MAX_CHARS = 23
MAX_CHARS_PER_LINE = CAPTION_MAX_CHARS  # backwards-compatible default


def _wrap_ass(text: str, max_chars: int = MAX_CHARS_PER_LINE, max_lines: int = 3) -> str:
    """Wrap caption text into balanced lines for a 1080px-wide vertical frame."""
    words = text.split()
    if not words:
        return ""

    # Greedy wrap first to learn how many lines we need at this width.
    lines, cur = [], ""
    for w in words:
        cand = f"{cur} {w}".strip()
        if len(cand) <= max_chars:
            cur = cand
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)

    if len(lines) <= max_lines:
        return "\n".join(lines)

    # Re-balance: distribute words evenly across max_lines (avoids
    # "orphan word" lines) — still bounded by max_chars + small slack.
    total = sum(len(w) + 1 for w in words) - 1
    target = min(max_chars, -(-total // max_lines))
    lines, cur = [], ""
    for w in words:
        cand = f"{cur} {w}".strip()
        if not cur or len(cand) <= target + 2:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)

    if len(lines) > max_lines:
        raise ValueError(f"Caption too long for {max_lines} lines: {text!r}")
    return "\n".join(lines)


def _split_caption_blocks(text: str, max_chars: int = MAX_CHARS_PER_LINE, max_lines: int = 3) -> list[str]:
    """Split a long caption into blocks that each fit in max_lines."""
    capacity = max_chars * max_lines - 8  # slack for balance re-wrap
    if len(text) <= capacity:
        return [text]

    # split on sentence/clause boundaries first, then pack greedily
    parts = re.split(r"(?<=[।?!.])|(?<=— )", text)
    parts = [p.strip() for p in parts if p and p.strip()]
    blocks, cur = [], ""
    for p in parts:
        cand = f"{cur} {p}".strip()
        if len(cand) <= capacity:
            cur = cand
        else:
            if cur:
                blocks.append(cur)
            cur = p
    if cur:
        blocks.append(cur)

    # still-too-long blocks (very long sentence): hard-split on words
    final = []
    for b in blocks:
        while len(b) > capacity:
            words = b.split()
            cut, acc = 0, ""
            for i, w in enumerate(words):
                if len((acc + " " + w).strip()) > capacity:
                    break
                acc = (acc + " " + w).strip()
                cut = i + 1
            cut = max(cut, 1)
            final.append(" ".join(words[:cut]))
            b = " ".join(words[cut:])
        if b:
            final.append(b)
    return final


def build_ass(
    segments: list[dict],
    timings: list[tuple[float, float]],
    out_ass: str,
    width: int = 1080,
    height: int = 1920,
    title: str | None = None,
):
    """Write an ASS subtitle file: big red/white hook headline on the first
    segment, white story captions everywhere, optional end card."""
    # vertical layout helpers
    margin_lr = 70
    margin_v = int(height * 0.20)  # subtitles sit above the Shorts UI zone

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 2
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,{FONT_NAME},74,{WHITE},{WHITE},{BLACK},&HA0000000,-1,0,0,0,100,100,0,0,1,7,3,2,{margin_lr},{margin_lr},{margin_v},1
Style: Hook,{FONT_NAME},92,{WHITE},{WHITE},{BLACK},&HA0000000,-1,0,0,0,100,100,0,0,1,8,4,2,{margin_lr},{margin_lr},{margin_v},1
Style: Title,{FONT_NAME},58,{WHITE},{WHITE},{BLACK},&HA0000000,-1,0,0,0,100,100,0,0,1,6,3,8,{margin_lr},{margin_lr},200,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    events = []
    for i, seg in enumerate(segments):
        start, end = timings[i]
        text = seg.get("caption") or seg.get("text") or seg.get("narration", "")
        style = seg.get("style", "Caption")

        max_chars = HOOK_MAX_CHARS if style == "Hook" else CAPTION_MAX_CHARS
        blocks = _split_caption_blocks(text, max_chars=max_chars, max_lines=3)
        if len(blocks) == 1:
            spans = [(start, end, blocks[0])]
        else:
            # divide the segment time proportionally to character count
            total_chars = sum(len(b) for b in blocks)
            spans, t_cur = [], start
            for b in blocks:
                share = (end - start) * len(b) / total_chars
                spans.append((t_cur, t_cur + share, b))
                t_cur += share

        max_chars = HOOK_MAX_CHARS if style == "Hook" else CAPTION_MAX_CHARS
        for b_start, b_end, block in spans:
            wrapped = _wrap_ass(block, max_chars, max_lines=3)
            wrapped = _ass_escape(wrapped).replace("\n", "\\N")
            events.append(
                f"Dialogue: 0,{_ass_time(b_start)},{_ass_time(b_end)},{style},,0,0,0,,{{\\fad(120,80)}}{wrapped}"
            )

    if title:
        # Title card only for the first 2.9 seconds, pinned to the top
        # (covers the Shorts feed header, then gets out of the way).
        t_end = min(2.9, timings[-1][1])
        events.append(
            f"Dialogue: 0,{_ass_time(0)},{_ass_time(t_end)},Title,,0,0,0,,{{\\fad(200,250)}}{_ass_escape(title)}"
        )

    with open(out_ass, "w", encoding="utf-8") as f:
        f.write(header + "\n".join(events) + "\n")
    return out_ass


def build_music(duration: float, out_wav: str, sr: int = 44100) -> str:
    """Dark, low, sparse ambient drone (horror bed)."""
    import numpy as np

    n = int(duration * sr)
    t = np.linspace(0, duration, n, endpoint=False, dtype=np.float64)

    # low drone: A1/A2 with slow beating + a dark minor third
    drone = (
        0.55 * np.sin(2 * np.pi * 55.0 * t)
        + 0.30 * np.sin(2 * np.pi * 55.6 * t)   # slow beat
        + 0.22 * np.sin(2 * np.pi * 110.0 * t) * (0.6 + 0.4 * np.sin(2 * np.pi * 0.07 * t))
        + 0.12 * np.sin(2 * np.pi * 164.8 * t) * (0.5 + 0.5 * np.sin(2 * np.pi * 0.05 * t + 1.0))
        + 0.08 * np.sin(2 * np.pi * 233.0 * t) * (0.5 + 0.5 * np.sin(2 * np.pi * 0.03 * t + 2.0))
    )
    # airy noise shimmer (breath-like)
    rng = np.random.default_rng(7)
    noise = rng.standard_normal(n)
    # cheap lowpass: cumulative smoothing
    k = 400
    kern = np.ones(k) / k
    noise = np.convolve(noise, kern, mode="same")
    noise = noise / (np.max(np.abs(noise)) + 1e-9) * (0.5 + 0.5 * np.sin(2 * np.pi * 0.04 * t)) * 0.18

    mix = drone * 0.5 + noise
    norm = np.max(np.abs(mix)) + 1e-9
    mix = mix / norm * 0.55

    fade = int(sr * 0.6)
    env = np.ones(n)
    env[:fade] = np.linspace(0, 1, fade)
    env[-fade:] = np.linspace(1, 0, fade)
    mix *= env

    pcm = (np.clip(mix, -1, 1) * 32767).astype(np.int16)
    with wave.open(out_wav, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return out_wav


def _fit_image(path: str, size: tuple[int, int], out_path: str) -> str:
    """Center-crop/cover-fit image to exact frame size (JPEG)."""
    from PIL import Image

    w, h = size
    img = Image.open(path).convert("RGB")
    iw, ih = img.size
    scale = max(w / iw, h / ih)
    nw, nh = int(iw * scale + 0.5), int(ih * scale + 0.5)
    img = img.resize((nw, nh), Image.LANCZOS)
    left, top = (nw - w) // 2, (nh - h) // 2
    img = img.crop((left, top, left + w, top + h))
    img.save(out_path, quality=92)
    return out_path


def _darken_image(path: str, out_path: str, factor: float = 0.62) -> str:
    """Slightly darken + vignette so white captions pop."""
    from PIL import Image, ImageDraw, ImageFilter

    img = Image.open(path).convert("RGB")
    img = Image.eval(img, lambda v: int(v * factor))
    w, h = img.size
    overlay = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(overlay)
    d.ellipse([-w * 0.25, -h * 0.15, w * 1.25, h * 1.15], fill=255)
    overlay = overlay.filter(ImageFilter.GaussianBlur(radius=w // 6))
    black = Image.new("RGB", (w, h), (0, 0, 0))
    img = Image.composite(img, black, overlay)
    img.save(out_path, quality=92)
    return out_path


def _kenburns_clip(image_path: str, duration: float, width: int, height: int, fps: int, out_mp4: str, zoom_in: bool = True):
    """Render a zooming (Ken Burns) clip from a still image with ffmpeg."""
    ff = _ffmpeg_exe()
    frames = max(1, int(round(duration * fps)))

    # zoompan works on the input frame; increase resolution first for smoothness
    if zoom_in:
        zexpr = f"min(zoom+0.00055,1.12)"   # slow zoom in
    else:
        zexpr = f"max(zoom-0.00055,1.00)"
    vf = (
        f"scale={width * 2}:{height * 2},"
        f"zoompan=z='{zexpr}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={width}x{height}:fps={fps},"
        f"format=yuv420p"
    )
    cmd = [
        ff, "-hide_banner", "-loglevel", "error", "-y",
        "-loop", "1", "-i", image_path,
        "-t", f"{duration:.3f}",
        "-vf", vf,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
        "-pix_fmt", "yuv420p", "-an",
        out_mp4,
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    return out_mp4


def build_shorts(script: dict, out_path: str, build_dir: str = "video_pipeline/build_shorts") -> str:
    os.makedirs(build_dir, exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)

    width, height = script.get("resolution", [1080, 1920])
    fps = script.get("fps", 24)
    segments = script.get("segments", [])
    if not segments:
        raise SystemExit("script.json has no segments")

    # ---- 1. narration + timings -------------------------------------------
    timings: list[tuple[float, float]] = []
    t = 0.0
    wavs: list[str] = []
    pause = script.get("pause", 0.30)

    for i, seg in enumerate(segments):
        wav = os.path.join(build_dir, f"seg_{i:02d}.wav")
        narration = seg.get("narration") or seg.get("text") or seg.get("caption", "")
        backend = str(script.get("backend", "espeak")).lower()
        if backend in ("gpt_sovits", "gsv", "gpt-sovits"):
            synthesize_gsv(narration, wav, script.get("gsv", {}))
        else:
            synthesize(
                narration,
                wav,
                rate=seg.get("rate", script.get("rate", 175)),
                voice=seg.get("voice", script.get("voice")),
            )
        d = _wav_duration(wav)
        timings.append((t, t + d + pause))
        t += d + pause
        wavs.append(wav)

    total_dur = timings[-1][1]

    # ---- 2. ASS subtitles ---------------------------------------------------
    ass_path = os.path.join(build_dir, "subs.ass")
    build_ass(segments, timings, ass_path, width=width, height=height, title=script.get("title"))

    # ---- 3. per-segment zooming video clips --------------------------------
    seg_clips: list[str] = []
    for i, seg in enumerate(segments):
        start, end = timings[i]
        dur = end - start
        img = seg.get("image")
        if img and os.path.exists(img):
            fitted = _fit_image(img, (width, height), os.path.join(build_dir, f"fit_{i:02d}.jpg"))
            dark = _darken_image(fitted, os.path.join(build_dir, f"dark_{i:02d}.jpg"))
        else:
            # fallback: dark gradient
            from PIL import Image

            dark = os.path.join(build_dir, f"dark_{i:02d}.jpg")
            Image.new("RGB", (width, height), (12, 12, 18)).save(dark, quality=92)
        clip = _kenburns_clip(
            dark, dur, width, height, fps,
            os.path.join(build_dir, f"clip_{i:02d}.mp4"),
            zoom_in=bool(seg.get("zoom_in", True)),
        )
        seg_clips.append(clip)

    # ---- 4. concat list ------------------------------------------------------
    concat_list = os.path.join(build_dir, "concat.txt")
    with open(concat_list, "w") as f:
        for c in seg_clips:
            f.write(f"file '{os.path.abspath(c)}'\n")

    silent_video = os.path.join(build_dir, "video_noaudio.mp4")
    ff = _ffmpeg_exe()
    subprocess.run(
        [ff, "-hide_banner", "-loglevel", "error", "-y",
         "-f", "concat", "-safe", "0", "-i", concat_list,
         "-c", "copy", silent_video],
        check=True,
    )

    # ---- 5. narration track (concat with pauses) ----------------------------
    narration_wav = os.path.join(build_dir, "narration.wav")
    _concat_wavs_with_pauses(wavs, timings, pause, narration_wav)

    # ---- 6. music bed ---------------------------------------------------------
    music_wav = os.path.join(build_dir, "music.wav")
    music_mode = script.get("music", "auto")
    if music_mode == "auto":
        build_music(total_dur + 1.0, music_wav)
    elif isinstance(music_mode, str) and os.path.exists(music_mode):
        shutil.copy(music_mode, music_wav)
    else:
        music_wav = None

    # ---- 7. mix audio + burn subtitles + mux ---------------------------------
    vid_with_subs = os.path.join(build_dir, "video_subs.mp4")
    ass_filter = f"ass={os.path.basename(ass_path)}:fontsdir={FONTS_DIR}"
    subprocess.run(
        [ff, "-hide_banner", "-loglevel", "error", "-y",
         "-i", silent_video, "-vf", ass_filter,
         "-c:v", "libx264", "-preset", "medium", "-crf", "19",
         "-pix_fmt", "yuv420p", "-r", str(fps),
         "-an", vid_with_subs],
        check=True,
        cwd=build_dir,
    )

    music_vol = float(script.get("music_volume", 0.16))
    if music_wav:
        audio_mix = os.path.join(build_dir, "audio_mix.wav")
        fc = (
            f"[1:a]volume={music_vol},afade=t=in:st=0:d=0.8,afade=t=out:st={max(0.0, total_dur - 1.2):.2f}:d=1.2[m];"
            f"[0:a][m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,alimiter=limit=0.95[a]"
        )
        subprocess.run(
            [ff, "-hide_banner", "-loglevel", "error", "-y",
             "-i", narration_wav, "-i", music_wav,
             "-filter_complex", fc, "-map", "[a]", "-c:a", "pcm_s16le", audio_mix],
            check=True,
        )
        audio_final = audio_mix
    else:
        audio_final = narration_wav

    subprocess.run(
        [ff, "-hide_banner", "-loglevel", "error", "-y",
         "-i", vid_with_subs, "-i", audio_final,
         "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest",
         "-movflags", "+faststart", out_path],
        check=True,
    )

    print(f"✅ Short ready: {out_path}  ({total_dur:.1f}s, {width}x{height}@{fps}fps)")
    return out_path


def _concat_wavs_with_pauses(wavs: list[str], timings, pause: float, out_wav: str):
    """Join per-segment wavs at the exact timeline positions (silence between)."""
    import numpy as np

    # read all params from the first wav (all produced by the same TTS)
    with wave.open(wavs[0], "rb") as w0:
        sr = w0.getframerate()
        ch = w0.getnchannels()
        sw = w0.getsampwidth()

    total = int((timings[-1][1] + 0.5) * sr)
    buf = np.zeros(total, dtype=np.int16)

    for wav_path, (start, end) in zip(wavs, timings):
        with wave.open(wav_path, "rb") as w:
            data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
        pos = int(start * sr)
        end_pos = min(pos + len(data), total)
        buf[pos:end_pos] = data[: end_pos - pos]

    with wave.open(out_wav, "wb") as w:
        w.setnchannels(ch)
        w.setsampwidth(sw)
        w.setframerate(sr)
        w.writeframes(buf.tobytes())
    return out_wav


def main():
    ap = argparse.ArgumentParser(description="Build a vertical Short (1080x1920) from a JSON script")
    ap.add_argument("script", help="Path to script.json")
    ap.add_argument("-o", "--output", default="output/shorts/short.mp4")
    ap.add_argument("--build-dir", default=None)
    args = ap.parse_args()

    with open(args.script, "r", encoding="utf-8") as f:
        script = json.load(f)

    default_build = os.path.join(
        os.path.dirname(os.path.abspath(args.script)), "build"
    )
    build_shorts(script, args.output, build_dir=args.build_dir or default_build)


if __name__ == "__main__":
    main()
