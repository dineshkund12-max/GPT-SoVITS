# YouTube Short — "रात 3 बजे की दस्तक" (Ep 01)

## ✅ Research Summary (why this script is written this way)

**Format findings (2026 Shorts data):**
- 30–60s Shorts dominate; **30–45s is the sweet spot** → target **~40s**
- **Loopable endings** get 20–40% replay rates → final line loops into the hook
- **Hook must land in first 1–2 seconds** — ordinary situation + one wrong detail
- First-person testimony format ("मैंने देखा...") is the winning format for horror Shorts
- Caption must be on-screen at the same moment as the spoken line (sound-off viewers)
- **Title < 40 characters**, front-load the keyword

**Horror craft findings:**
- 80–130 words for 40–60s
- Short sentences in tense stretches (under ~12 words)
- Don't describe the monster — describe the effect
- The "wrong person" hook: a familiar contact doing something that contact cannot do
- End on the line, not the explanation

## 🎬 The Story (written for this video)

**Title:** रात 3 बजे की दस्तक
**Hook formula:** Ordinary setting + specific disturbance + immediate stakes

```
[Hook 0-3s]
रात ठीक 3 बजे दरवाज़े पर दस्तक हुई।
बाहर से मम्मी की आवाज़ — "बेटा, दरवाज़ा खोल।"
पर मम्मी तो मेरे साथ सो रही थीं।

[Escalation]
आवाज़ फिर आई, रोती हुई — "जल्दी खोल! तेरे पास जो लेटी है, वो मैं नहीं हूँ।"

[Turn / the anomaly confirms]
मैंने धीरे से बगल देखा। मम्मी की आँखें खुली थीं। वो मुस्कुरा रही थीं।
उन्होंने मेरा हाथ पकड़ा और फुसफुसाईं —
"मत खोल। बाहर वाली तुझे ले जाने आई है।"

[Reveal — morning after]
सुबह मम्मी ने चाय दी और पूछा — "रात दरवाज़ा किसने खोला था?"
मैंने कहा — "मैंने नहीं खोला।"
मम्मी का चेहरा उतर गया — "तो अंदर कौन आया?"

[Button — loops into the hook]
उस रात, ठीक तीन बजे, फिर दस्तक हुई।
```

**Why the reveal works:** the mother inside the house was never the mother.
The final knock makes the viewer replay from second 0 — where the hook line
means something different now.

## 📦 Publishing Pack

**Title (YouTube):** `रात 3 बजे मम्मी ने दरवाज़ा खटखटाया 😨 #shorts` (< 40 chars visible)
**Alt title:** `3 Baje Darwaze Par Dastak 😰 #horrorstories`

**Description:**
```
रात ठीक 3 बजे दरवाज़े पर दस्तक — पर मम्मी तो साथ सो रही थीं... 😰

आपके साथ कभी ऐसा हुआ है? कमेंट में बताओ 👇

#shorts #horrorstories #hindikahani #scarystories #darawnikahani
```

**Hashtags:** #shorts #horrorstories #hindikahani #scarystories #darawnikahani

**Pinned comment (drives engagement):**
> अगर आपके घर पर रात 3 बजे दस्तक हो तो दरवाज़ा खोलोगे? 👇

## 🎥 Production checklist (done by pipeline)

| Step | Detail |
|---|---|
| Narration | espeak-ng `inc/hi`, rate 175 wpm (measured **37.7s** raw → ~39.8s with pauses) |
| Voice option | `"backend": "gpt_sovits"` + 5-sec reference wav → near-human clone (needs GPU server) |
| Visuals | 7 AI-generated 1080×1920 scene images, slow Ken Burns zoom |
| Subtitles | ASS/libass (HarfBuzz shaping — Hindi renders correctly), hooked headline on seg 0 & 6 |
| Music | generated dark drone bed, 0.16 volume, fade in/out |
| Output | `output/shorts/three_baje.mp4` — 1080×1920, 24fps, H.264 + AAC |
