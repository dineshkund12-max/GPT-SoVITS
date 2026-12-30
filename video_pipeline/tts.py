"""TTS helper — espeak-ng via pyttsx3, with bundled libs auto-loaded (no system install needed).

pyttsx3's espeak driver can only be initialised once per process reliably, so
each synthesis runs in a fresh subprocess. Call `synthesize(text, out_wav)`.
"""
from __future__ import annotations

import os
import subprocess
import sys

_THIS_FILE = os.path.abspath(__file__)


def _setup_espeak():
    try:
        import espeakng_loader
    except ImportError as e:
        raise RuntimeError(
            "Missing dependency. Run: pip install pyttsx3 espeakng-loader"
        ) from e
    import ctypes

    lib = espeakng_loader.get_library_path()
    data = espeakng_loader.get_data_path()
    os.environ.setdefault("ESPEAK_DATA_PATH", data)
    ctypes.CDLL(lib, mode=ctypes.RTLD_GLOBAL)


def _speak_in_this_process(text: str, out_wav: str, rate: int, voice: str | None) -> None:
    _setup_espeak()
    import pyttsx3

    engine = pyttsx3.init(driverName="espeak")
    engine.setProperty("rate", rate)
    if voice:
        engine.setProperty("voice", voice)
    engine.save_to_file(text, out_wav)
    engine.runAndWait()

    # pyttsx3's espeak driver can finish writing slightly after runAndWait()
    # returns, so poll briefly instead of failing on the first check.
    import time

    deadline = time.time() + 5.0
    while time.time() < deadline:
        if os.path.exists(out_wav) and os.path.getsize(out_wav) > 0:
            return
        time.sleep(0.1)
    raise RuntimeError(f"TTS failed to write {out_wav}")


def synthesize(text: str, out_wav: str, rate: int = 170, voice: str | None = None) -> str:
    """Speak `text` into `out_wav` (wav) using espeak-ng (subprocess-isolated)."""
    out_dir = os.path.dirname(os.path.abspath(out_wav))
    os.makedirs(out_dir, exist_ok=True)
    if os.path.exists(out_wav):
        os.remove(out_wav)

    cmd = [sys.executable, _THIS_FILE, "--text", text, "--out", out_wav, "--rate", str(rate)]
    if voice:
        cmd += ["--voice", voice]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 or not os.path.exists(out_wav):
        raise RuntimeError(
            f"TTS subprocess failed (rc={res.returncode}):\n{res.stderr[-2000:]}"
        )
    return out_wav


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--text", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--rate", type=int, default=170)
    ap.add_argument("--voice", default=None)
    a = ap.parse_args()
    _speak_in_this_process(a.text, a.out, a.rate, a.voice)
    print(a.out)
