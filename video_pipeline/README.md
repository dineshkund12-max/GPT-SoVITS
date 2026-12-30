# 🎬 AI Video Pipeline (GPT-SoVITS + MoviePy)

Write a script as JSON → get a finished MP4 with voiceover, subtitles, headings,
animated backgrounds and soft background music.

```
script.json ─► voiceover (GPT-SoVITS / espeak-ng) ─► slideshow + subtitles ─► MP4
```

## One-time setup

```bash
python3 -m venv /home/user/videoenv
/home/user/videoenv/bin/pip install moviepy imageio-ffmpeg pillow pyttsx3 espeakng-loader numpy
```

> `ffmpeg` and `espeak-ng` come bundled with the pip packages (`imageio-ffmpeg`,
> `espeakng-loader`) — no system install / sudo needed.

## Make a video (2 commands)

```bash
# 1. (optional) soft ambient background music
/home/user/videoenv/bin/python video_pipeline/make_music.py -o video_pipeline/assets/music.wav -d 30

# 2. build the video from a script
/home/user/videoenv/bin/python video_pipeline/make_video.py video_pipeline/script.json -o output/demo_video.mp4
```

## script.json format

```jsonc
{
  "title": "Video ka Title",
  "resolution": [1280, 720],        // 1920x1080 for Full HD; [1080,1920] for Shorts
  "fps": 24,
  "rate": 160,                      // espeak speech speed (words/min)
  "voice": "inc/hi",                // espeak voice: inc/hi (Hindi), gmw/en-us, sit/cmn...
  "music": "video_pipeline/assets/music.wav",
  "music_volume": 0.10,

  "backend": "gpt_sovits",          // "espeak" (default) or "gpt_sovits"
  "gsv": {                          // only needed for the gpt_sovits backend
    "api_url": "http://127.0.0.1:9880/tts",
    "ref_audio_path": "refs/my_voice.wav",   // 5–10s reference sample
    "prompt_text": "reference audio ka text",
    "prompt_lang": "zh",
    "text_lang": "zh"
  },

  "segments": [
    {
      "heading": "Bada Heading",
      "text": "Subtitle jo screen par dikhega.",
      "narration": "Voice jo bolegi (optional, default = text).",
      "image": "images/scene1.jpg"   // optional: AI image / photo background
    }
  ]
}
```

- **No `image`?** A pretty animated gradient background is generated automatically
  with a slow Ken Burns zoom.
- **`image` provided?** It is center-cropped to fill the frame (16:9 for YouTube,
  9:16 for Shorts).
- **Segments** are cross-faded together; each segment's duration follows its
  voiceover automatically.

## Two TTS backends

| Backend | Needs | Quality |
|---|---|---|
| `espeak` (default) | nothing (bundled) | robotic, instant, works offline |
| `gpt_sovits` | GPT-SoVITS server on a GPU machine | near-human, voice cloning |

### Running GPT-SoVITS api_v2 (for voice cloning)

This repo is GPT-SoVITS itself. On a **GPU machine** (not this sandbox — it has
no GPU and no downloaded models), with models installed:

```bash
python api_v2.py -a 0.0.0.0 -p 9880 -c GPT_SoVITS/configs/tts_infer.yaml
```

Then point `gsv.api_url` at it (e.g. `http://<gpu-host>:9880/tts`) and set
`"backend": "gpt_sovits"` in `script.json`. A 5–10 second clean reference wav
gives zero-shot cloning; 1 minute of data can be fine-tuned for better quality.

## Using AI-generated images

Generate scene images (e.g. with the image tool) into `images/` and reference
them in `segments[].image`:

```jsonc
{ "heading": "...", "text": "...", "image": "images/scene1.jpg" }
```

Any JPEG/PNG works; it gets auto-cropped + resized to the frame.

## 📱 Vertical YouTube Shorts (1080×1920)

For Shorts use `make_shorts.py` instead — it renders Hindi (Devanagari) via
libass/HarfBuzz (Pillow can't shape Devanagari without raqm), adds Ken Burns
zoom on every scene, a dark drone music bed, and a title card.

```bash
/home/user/videoenv/bin/python video_pipeline/make_shorts.py \
    video_pipeline/shorts/three_baje/script.json \
    -o output/shorts/three_baje.mp4
```

### Shorts script.json format

```jsonc
{
  "title": "रात 3 बजे की दस्तक",     // top title card, first ~3s only
  "resolution": [1080, 1920],
  "fps": 24,
  "rate": 175,                        // espeak speed (wpm)
  "voice": "inc/hi",
  "pause": 0.30,                      // silence between segments
  "music": "auto",                    // "auto" | path to a wav
  "music_volume": 0.16,
  "segments": [
    {
      "caption": "screen par dikhne wala text",
      "narration": "jo voice bolegi",
      "style": "Hook",                // "Hook" (big) or "Caption" (normal)
      "image": "path/to/scene.jpg"
    }
  ]
}
```

**Layout rules baked in (measured):**
- Caption 74px → max 28 chars/line, Hook 92px → max 23 chars/line, 3 lines max
- Long captions auto-split into timed blocks (no word is ever dropped — if it
  can't fit, the builder raises instead of truncating)
- Captions sit at ~20% from bottom (above the Shorts UI zone)

### Episode 01: रात 3 बजे की दस्तक

Story, narration, publishing pack (title/description/hashtags) and the
research notes are in `shorts/three_baje/PRODUCTION.md`.

## Files

| File | What it does |
|---|---|
| `make_video.py` | Horizontal video builder (1280×720; Pillow + moviepy) |
| `make_shorts.py` | **Vertical Shorts builder** (1080×1920; ffmpeg + libass) |
| `tts.py` | espeak-ng voiceover (bundled, offline) |
| `gpt_sovits.py` | GPT-SoVITS api_v2 client (voice cloning) |
| `make_music.py` | Generates ambient background music (long videos) |
| `fonts/` | NotoSansDevanagari Bold/Regular (for libass subtitles) |
| `shorts/` | Shorts projects (scripts, images, story notes) |
| `script.json` | Demo script for the horizontal builder |
| `assets/` | Generated music, etc. |
| `build/` `build_shorts/` | Per-segment wavs + intermediates (regenerated) |
