"""Generate a soft ambient background music bed (no external files needed)."""
import argparse
import numpy as np
from PIL import Image  # noqa: F401  (ensure numpy/flask-free import order is fine)
import wave


def make_ambient_music(out_wav: str, duration: float = 30.0, sr: int = 44100) -> str:
    n = int(duration * sr)
    t = np.linspace(0, duration, n, endpoint=False, dtype=np.float64)

    # Warm pad: gently detuned sines on a minor-ish chord, slow LFO swells
    notes = [110.0, 164.81, 196.0, 246.94]  # A2, E3, G3, B3
    pad = np.zeros(n)
    for k, f in enumerate(notes):
        detune = 1.0 + 0.002 * (k + 1)
        lfo = 0.5 + 0.5 * np.sin(2 * np.pi * (0.05 + 0.013 * k) * t + k)
        pad += np.sin(2 * np.pi * f * t) * lfo * (0.9 ** k)
        pad += np.sin(2 * np.pi * f * detune * t) * lfo * 0.35 * (0.9 ** k)
    pad /= np.max(np.abs(pad)) + 1e-9

    # Slow airy shimmer layer
    shimmer = np.sin(2 * np.pi * 659.25 * t * 1.0005) * 0.06
    shimmer *= 0.5 + 0.5 * np.sin(2 * np.pi * 0.11 * t)

    mix = 0.55 * pad + shimmer

    # Global fade in/out
    fade = int(sr * 1.5)
    env = np.ones(n)
    env[:fade] = np.linspace(0, 1, fade)
    env[-fade:] = np.linspace(1, 0, fade)
    mix *= env

    # Soft-clip and normalise to a gentle level
    mix = np.tanh(mix * 1.2) * 0.35
    pcm = (mix * 32767).astype(np.int16)

    with wave.open(out_wav, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return out_wav


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("-o", "--output", default="video_pipeline/assets/music.wav")
    ap.add_argument("-d", "--duration", type=float, default=30.0)
    a = ap.parse_args()
    import os
    os.makedirs(os.path.dirname(a.output), exist_ok=True)
    print(make_ambient_music(a.output, a.duration))
