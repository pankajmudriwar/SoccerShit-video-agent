# 🎬 Viral ReelShort Studio - Video Engine

High-performance automated video engine for generating vertical **9:16 viral short-form videos** (Instagram Reels, TikTok, YouTube Shorts, and ReelShort micro-dramas).

---

## ⚡ Key Capabilities

- **Automated Vertical 9:16 Canvas (1080x1920)**:
  - **Pillarbox Blur**: Seamlessly converts horizontal (16:9) footage into 9:16 vertical video with an enlarged blurred background and centered crisp foreground.
  - **Center Crop**: Zooms and crops footage to fill the vertical frame.
  - **Synthetic Aesthetic Generator**: Automatically creates dynamic moving ambient backgrounds if no raw footage is provided.
- **Word-Level Animated Karaoke Captions**:
  - Alex Hormozi viral subtitle style with active word-by-word color pop (`Impact` & `Arial Bold` fonts).
  - Thick black outlines & drop shadows ensuring 100% legibility over any background.
  - Advanced SubStation Alpha (`.ass`) and standard `.srt` subtitle outputs.
- **AI-Powered Realistic Voiceover**:
  - Neural text-to-speech with natural pacing (Guy, Christopher, Jenny, Eric, Aria, Madhur, Swara).
  - Automated sentence-to-word timestamp interpolation for precise subtitle synchronization.
- **Audio Mixing & Auto-Ducking**:
  - Dynamically lowers background music during speech and swells ambient music during pauses.
  - Bundled royalty-free suspense drones and transition sound effects.
- **Viral Retention Overlays**:
  - **Top Hook Headline Banner**: High-contrast pill badge with emoji support.
  - **Bottom Animated Progress Bar**: Real-time progress bar to maximize completion rates.
- **Micro-Drama AI Script Writer**:
  - Pre-engineered viral formulas (Billionaire Heir, Dark Psychology, Tech Secrets, Millionaire Mindset).
  - Integrated Gemini API support for bespoke prompt generation.
- **Direct 1-Click Export to `Export/`**:
  - Produces optimized H.264/AAC MP4 files with `+faststart` for instant social playback.
  - Generates vertical cover thumbnails (`.jpg`) and hashtag metadata (`.json`).

---

## 📂 Project Architecture

```
Viral ReelShort Studio/
├── engine/
│   ├── __init__.py           # Package exports
│   ├── config.py             # Global constants, paths, FFmpeg discovery, presets
│   ├── audio_engine.py       # Neural TTS & audio mixing / ducking
│   ├── caption_generator.py  # Word-level ASS & SRT subtitle generator
│   ├── effects.py            # Hook banners, progress bars, framing filters
│   ├── video_processor.py    # Metadata probing, aesthetic backgrounds, thumbnails
│   ├── ai_script_writer.py   # AI & template script generator
│   └── pipeline.py           # Master end-to-end rendering pipeline
├── assets/
│   ├── fonts/                # Impact.ttf & ArialBold.ttf
│   ├── music/                # Royalty-free suspense drones
│   └── sfx/                  # Viral whoosh & impact transitions
├── Raw Footage/              # Drop your raw clips here (.mp4, .mov, etc.)
├── Export/                   # Finished 9:16 reels, thumbnails & metadata
├── Style Reference/          # Visual reference clips and mood boards
├── cli.py                    # Command-line interface
├── web_ui.py                 # Streamlit web studio
├── test_engine.py            # Automated test suite
└── requirements.txt          # Python dependencies
```

---

## 🚀 Quick Start

### 1. Launch the Interactive Web Studio
```bash
.venv\Scripts\streamlit run web_ui.py
```
Open `http://localhost:8501` in your browser to:
- Write or AI-generate scripts.
- Select style presets, voices, and framing modes.
- Preview raw footage and rendered reels directly inside the browser.

### 2. Use the Command-Line Interface (CLI)
```bash
# List all raw footage and exported reels
.venv\Scripts\python cli.py list

# View style presets and available voices
.venv\Scripts\python cli.py presets

# View pre-engineered viral templates
.venv\Scripts\python cli.py templates

# Create a viral reel from a template
.venv\Scripts\python cli.py create --template billionaire_heir

# Create a custom viral reel
.venv\Scripts\python cli.py create \
    --script "If someone is staring at your lips while talking, here is what it means..." \
    --hook "PSYCHOLOGY FACT 🧠" \
    --preset hormozi_viral \
    --voice "en-US-GuyNeural"

# Run the test suite
.venv\Scripts\python cli.py test
```

### 3. Use via Python API
```python
from engine import ViralReelPipeline, StylePreset, FramingMode

pipeline = ViralReelPipeline()
result = pipeline.build_reel(
    script_text="Your high-retention narration script goes here...",
    hook_title="WAIT TILL THE END 😱",
    preset=StylePreset.REELSHORT_SUSPENSE,
    framing=FramingMode.BLUR_PILLARBOX,
    output_filename="my_viral_reel.mp4"
)

print("Exported to:", result["video_path"])
print("Thumbnail:", result["thumbnail_path"])
```

---

## 🎨 Style Presets

| Preset | Font | Caption Highlight | Hook Style | Best For |
|---|---|---|---|---|
| `hormozi_viral` | Impact (76pt) | Bright Yellow (`#FFFF00`) | Bold Yellow Pill | TikTok & IG Reels advice |
| `reelshort_suspense` | Arial Bold (70pt) | Amber Gold (`#FFCC33`) | Cinematic Red Pill | Micro-dramas & plot twists |
| `neon_cyber` | Impact (78pt) | Neon Cyan (`#00FFFF`) | Cyber Blue Pill | Tech, crypto & futuristic facts |
| `minimal_luxury` | Arial Bold (62pt) | Pure White (`#FFFFFF`) | Minimalist White Pill | Business, finance & luxury |

---

## 🛠️ Requirements & Environment

- **Python**: 3.11+
- **FFmpeg**: 7.1+ / 9.1 (Gyan full build with `libx264`, `libass`, `freetype` enabled)
- **Virtual Environment**: `.venv`
- **Dependencies**: `edge-tts`, `srt`, `pydub`, `streamlit`, `pillow`, `opencv-python`, `moviepy`
