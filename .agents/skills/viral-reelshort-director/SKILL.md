---
name: viral-reelshort-director
description: >-
  Direct, script, compile, and QA studio-grade 9:16 vertical short-form videos in the
  verified Viral ReelShort matte architectural aesthetic. Use when generating viral
  short scripts, authoring storyboard.json scenes, compiling HyperFrames HTML compositions,
  or running automated Playwright visual QA checks.
---

# Viral ReelShort Director

## Purpose & Architecture
Never let an LLM author raw HTML or ad-hoc CSS for production reels. Instead:
1. Script punchy, high-retention 9:16 narration (`script_en.md`).
2. Generate studio narration (`edge-tts`) + FFmpeg `loudnorm` + exact word timings (`faster-whisper` -> `timestamps.json`).
3. Map every 4–9s narrative beat cleanly onto a **deterministic scene archetype** in `storyboard.json` (schema in [scene_archetypes.json](./resources/scene_archetypes.json)).
4. Compile `storyboard.json` + `timestamps.json` through [`engine/compile_hyperframes.py`](../../../engine/compile_hyperframes.py) using tokens from [design_tokens.css](./resources/design_tokens.css).
5. Run [`scripts/visual_qa.py`](./scripts/visual_qa.py) to guarantee **zero clipped text, zero overlapping header badges, zero blank frames, and zero crossfade bleed** before MP4 rendering.

---

## 1. Viral Scriptwriting Formula (YouTube Auto-Dub Ready)
- **Target Duration:** `45s – 70s` (`~125 – 175` spoken words, ~`150 WPM` natural cadence, `+2%` max rate boost so multi-language auto-dubbing translates clearly).
- **0–3s Shock Hook:** Open with an immediate pattern interrupt, contrarian claim, or concrete number. **Zero fluff, zero "Hey guys", zero greetings.**
- **Concrete Numbers & Proof:** Anchor claims with hard numbers (`$1.5 trillion`, `44 models`, `40% headcount`, `$23,000 a day`).
- **8th-Grade Spoken Rhythm:** Short declarative sentences (`8–16` words max per sentence). Leave brief punctuation breaks (`—`, `.`) so Whisper captures crisp ~150ms pauses for clean visual scene cuts.
- **Payoff & Retention Loop:** End on a 3-pillar summary + a sharp closing imperative line that loops conceptually back to the hook.

---

## 2. Visual Pacing & Continuity Rules
- **Max 1.5s Static Hold Rule:** Nothing on screen may remain frozen longer than `1.5s`.
  - Global architectural background grid (`96px × 96px`) drifts continuously across all frames (`HFMotion.addAmbientGridDrift`).
  - Foreground cards rest inside `.hero-float-wrap` (`y: "+=6"`, `duration: 2.4`, `yoyo: true`, `sine.inOut`).
  - Every card internal component animates on voiceover cues (chart curves draw, prices roll, log lines type with blinking block cursor, icons cascade, stack deals cards).
- **Archetype Diversity Rule:** Never assign the exact same `archetype` to two consecutive scenes (`scene[i].archetype != scene[i-1].archetype`).
- **Speech-Synced Keyword Anticipation:**
  - `pillar_highlight_grid` triggers highlight sweeps **0.8s ahead of / locked onto** spoken pillar keywords from `timestamps.json`.
  - `numbered_workflow_steps` must reveal Step 3 **no later than `2.4s` before scene end** so all 3 steps stay readable together (`>= 2.2s`).
- **Strict Non-Overlapping Scene Cuts (`0.05s` Separation):**
  - Outgoing scene exits `opacity: 0, scale: 0.96, duration: 0.22s` (`display: none` immediately on completion).
  - Clean `0.05s` architectural grid separation gap.
  - Incoming scene enters `opacity: 0 -> 1, scale: 0.96 -> 1.0, duration: 0.28s`.

---

## 3. Zero-Overlap Layout & Typography Rules
- **Canvas:** `1080 × 1920` (9:16), matte `#EFEFEF`, centered `#D8D8D8` hairline grid.
- **Corner Watermark:** Top-right `#watermark` pinned at `top: 64px; right: 48px; z-index: 9999;`.
- **Flex Card Headers Only:** Never use `position: absolute` on status stamps inside card headers. Use `.card-header-row` (`display: flex; justify-content: space-between; align-items: center; gap: 12px`) with `.card-subtitle-left` (`flex: 1; min-width: 0; text-align: left`) and `.memo-stamp` / `.status-pill` (`white-space: nowrap; flex-shrink: 0;`).
- **No Text Clipping & No Wrapping Badges:**
  - All status pills/badges enforce `white-space: nowrap; flex-shrink: 0;`.
  - Stacked deck containers keep `overflow: visible` and generous card padding (`24px 28px 26px`) + `134px` vertical offset so rear badges (`FAILED CI`) and subtext descenders never clip.
- **No Duplicate List Numbers:** In `numbered_workflow_steps`, `.step-num` badges supply `1`, `2`, `3` — step titles MUST NOT repeat `"1. "` / `"2. "` / `"3. "`.
- **Zero-Overlap Captions:** Bottom pill lane fixed at `bottom: 190px; left: 80px; right: 80px; z-index: 9000;`, max `3–4` words per chunk, `chunk[i].end <= chunk[i+1].start - 0.04`.

---

## 4. Available Scene Archetypes
See full JSON schema in [resources/scene_archetypes.json](./resources/scene_archetypes.json):
1. `kinetic_hook` — Floating chat/prompt shatter or impact hook card + SVG vector graphic + punchline badge.
2. `live_ticker_chart` — Tilted 3D card + live drawing SVG chart + **linked animated price & % counter** + pop-in metric callout + closing pill.
3. `stacked_flip_cards` — Bad-to-good pill swap (`flip_from` -> `flip_to`) + 3 stacked icon cards with speech-synced glow pulses.
4. `icon_ratio_grid` — `.card-header-row` with flex-aligned stamp + 10-icon ratio grid with staggered cascade + numeric percentage delta + priority pulse.
5. `macos_live_terminal` — Dark terminal UI with line-by-line typed logs, blinking block cursor, and rolling metric odometer.
6. `slop_reject_deck` — Active dealing stack of rejected cards/PRs with stamp micro-shake (`x: ±4px`), unclipped spacing, and single-line status pills.
7. `numbered_workflow_steps` — 3-step sequential flow with circular number badges, clean un-duplicated titles, and >= 2.2s final hold readability.
8. `pillar_highlight_grid` — 3 or 4 core pillars with early keyword-synced spotlight sweep + closing CTA pill holding cleanly to final frame.

---

## 5. Compilation & Verification Workflow
```bash
# 1. Compile deterministic HyperFrames composition
python engine/compile_hyperframes.py \
  --storyboard path/to/storyboard.json \
  --timestamps path/to/timestamps.json \
  --audio assets/voiceover_en_clean.mp3 \
  --watermark "SoccerShit" \
  --out hyperframes_project/index.html

# 2. Run automated Playwright DOM + bounding-box QA
python .agents/skills/viral-reelshort-director/scripts/visual_qa.py \
  --html hyperframes_project/index.html \
  --out-dir .temp/qa_frames
```
If `visual_qa.py` returns `"ok": false`, inspect `failures[]` (overlap, clipped text, blank frame) and fix `storyboard.json` or text conciseness before calling `npx hyperframes render`.
