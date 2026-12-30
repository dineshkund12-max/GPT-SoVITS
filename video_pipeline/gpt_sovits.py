"""GPT-SoVITS TTS backend — calls a running api_v2.py server (voice cloning).

Run the server on a machine with a GPU (see README):
    python api_v2.py -a 127.0.0.1 -p 9880 -c GPT_SoVITS/configs/tts_infer.yaml

Then in script.json use:
    "backend": "gpt_sovits",
    "gsv": {
        "api_url": "http://127.0.0.1:9880/tts",
        "ref_audio_path": "path/to/5s_reference.wav",
        "prompt_text": "text spoken in the reference audio",
        "prompt_lang": "zh",     # or en / ja / ko / yue / auto
        "text_lang": "zh"        # language of the text to synthesize
    }
"""
from __future__ import annotations

import json
import os
import urllib.request


def synthesize_gsv(
    text: str,
    out_wav: str,
    gsv: dict,
    timeout: float = 300.0,
) -> str:
    """Request voice-cloned speech from a GPT-SoVITS api_v2 server."""
    api_url = gsv.get("api_url", "http://127.0.0.1:9880/tts")
    ref_audio = gsv.get("ref_audio_path", "")
    if not ref_audio:
        raise RuntimeError("gsv.ref_audio_path is required (5-10s reference wav)")
    if not os.path.exists(ref_audio):
        raise RuntimeError(f"Reference audio not found: {ref_audio}")

    payload = {
        "text": text,
        "text_lang": gsv.get("text_lang", "zh"),
        "ref_audio_path": os.path.abspath(ref_audio),
        "prompt_text": gsv.get("prompt_text", ""),
        "prompt_lang": gsv.get("prompt_lang", gsv.get("text_lang", "zh")),
        "text_split_method": gsv.get("text_split_method", "cut5"),
        "batch_size": 1,
        "media_type": "wav",
        "streaming_mode": False,
        "speed_factor": gsv.get("speed_factor", 1.0),
        "temperature": gsv.get("temperature", 1.0),
        "top_k": gsv.get("top_k", 15),
        "top_p": gsv.get("top_p", 1.0),
        "repetition_penalty": gsv.get("repetition_penalty", 1.35),
    }
    if gsv.get("sample_steps"):
        payload["sample_steps"] = gsv["sample_steps"]

    req = urllib.request.Request(
        api_url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read()
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(
            f"GPT-SoVITS request failed ({api_url}). Is api_v2.py running?\n{e}"
        ) from e

    if not data:
        raise RuntimeError("GPT-SoVITS returned empty audio")
    os.makedirs(os.path.dirname(os.path.abspath(out_wav)), exist_ok=True)
    with open(out_wav, "wb") as f:
        f.write(data)
    return out_wav


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Test the GPT-SoVITS backend")
    ap.add_argument("--text", required=True)
    ap.add_argument("--out", default="video_pipeline/build/gsv_test.wav")
    ap.add_argument("--api-url", default="http://127.0.0.1:9880/tts")
    ap.add_argument("--ref", required=True, help="reference audio wav")
    ap.add_argument("--prompt-text", default="")
    ap.add_argument("--prompt-lang", default="zh")
    ap.add_argument("--text-lang", default="zh")
    a = ap.parse_args()
    print(
        synthesize_gsv(
            a.text,
            a.out,
            {
                "api_url": a.api_url,
                "ref_audio_path": a.ref,
                "prompt_text": a.prompt_text,
                "prompt_lang": a.prompt_lang,
                "text_lang": a.text_lang,
            },
        )
    )
