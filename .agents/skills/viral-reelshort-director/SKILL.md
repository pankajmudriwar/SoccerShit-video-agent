---
name: viral-reelshort-director
description: >-
  Direct, script, compile, and QA studio-grade 9:16 vertical short-form videos with bespoke
  art direction, dynamic visual metaphors, and self-healing visual QA. Use when generating
  viral short scripts, selecting visual worlds, compiling HyperFrames HTML compositions,
  or running automated Playwright + Vision Critique QA checks.
---

# Viral ReelShort Director (Bespoke Motion Graphics Edition)

## Purpose & Architecture
Instead of recycling static card templates on a single canvas, every reel receives:
1. **Script Strategy:** Punchy, high-retention 9:16 narration (`~125-175` words) with verifiable numbers.
2. **Audio Sync:** Studio voiceover (`edge-tts` Andrew Multilingual Neural) + FFmpeg `loudnorm` + word timings via `faster-whisper`.
3. **Dynamic Art Direction Engine (`engine/themes.py`):** Director selects from 6 studio-grade visual worlds (`editorial_matte`, `obsidian_kinetic`, `swiss_brutalist`, `broadcast_stadium`, `blueprint_lab`, `warm_documentary`).
4. **Anti-Repetition Memory:** Queries Supabase `video_jobs` for the last 5 completed jobs to ensure no two consecutive videos share themes or opening visual grammars.
5. **Hybrid Architecture (Deterministic Shell + Bespoke Scenes):**
   - **Outer Frame (`engine/stage_shell.html`):** Locks 1080x1920 geometry, YouTube Shorts safe margins (`top: 140px`, `bottom: 340px`, `left/right: 64px`), corner watermark, progress bar, synced zero-overlap captions, and master timeline controller.
   - **Bespoke Scene Generator (`worker/scene_artist.py`):** Senior Motion Designer agent creates custom inline SVGs, split comparisons, gauges, and network graphs with **alternating visual grammar** (no two adjacent scenes share the same layout structure).
6. **GSAP GPU Motion Library (`engine/motion_lib.js`):** 6 distinct scene transitions (`whip_slide`, `clip_wipe`, `zoom_portal`, `card_toss`, `split_curtain`, `snap_pop`), line draws, and numeric counters.
7. **Self-Healing Visual QA Loop (`scripts/visual_qa.py`):** Playwright DOM checks + Vision Critique pass on stitched contact sheets. Automatically regenerates failing scene snippets before final render.

---

## 1. 6 Distinct Studio-Grade Visual Worlds
Defined in `engine/themes.py` and `resources/themes.json`:
1. `editorial_matte`: Off-white `#EFEFEF`, drifting hairline grid, ink-black typography, signal red (`#C2410C`) & emerald accents. Best for business/tech explainers.
2. `obsidian_kinetic`: Deep charcoal `#0B0D12`, radial glow mesh, glassmorphic cards, electric cyan (`#06B6D4`) & amber. Best for AI, future tech, cybersecurity.
3. `swiss_brutalist`: Warm cream `#F7F4EB`, heavy `3px` black borders, hard offset shadows, bold cobalt (`#1D4ED8`) & vermilion blocks. Best for contrarian takes, debates.
4. `broadcast_stadium`: High-contrast slate `#111827`, diagonal speed-lines, turf-green (`#10B981`) & championship gold ticker bars. Best for sports, countdowns.
5. `blueprint_lab`: Deep drafting navy `#0F1E36`, crisp white wireframe grid, technical cyan (`#38BDF8`) measurement ticks. Best for engineering, systems architecture.
6. `warm_documentary`: Soft sand/parchment `#F4EFE6`, serif typography (`Playfair Display`), terracotta (`#C2593F`) & deep forest tones. Best for history, psychology.

---

## 2. Visual Grammar Rhythm Rules
Every 4–7 second audio beat is assigned a unique visual grammar. **No two adjacent scenes may share a visual grammar:**
- `kinetic_typography_punch` (hero typography shock statement)
- `svg_diagram_network` (custom SVG node graph, animated line draws, radar pulse)
- `split_vs_comparison` (side-by-side legacy vs autonomous model)
- `data_gauge_chart` (animated circular gauge with percentage count-up)
- `layered_terminal_mockup` (dark terminal with typed lines and blinking block cursor)
- `flowchart_pipeline` (3-step numbered sequence with staggered entrance)
- `counter_metric_reveal` (rolling odometer counter for big statistics)
- `minimalist_pull_quote` (editorial quote block with oversized quote marks)

---

## 3. GPU-Accelerated GSAP Transitions & Motion
All animations are defined in `engine/motion_lib.js`:
- **GPU-Only Properties:** Only animate `x`, `y`, `scale`, `rotation`, `clipPath`, `strokeDashoffset`, and `autoAlpha`.
- **6 Distinct Scene Transitions:**
  - `whip_slide`: Directional horizontal whip with elastic settle.
  - `clip_wipe`: Sharp editorial `clipPath: inset(...)` wipe.
  - `zoom_portal`: Smooth focal depth zoom-in with `autoAlpha`.
  - `card_toss`: Physical throw-off with rotation tilt and snap-in.
  - `split_curtain`: Center split reveal.
  - `snap_pop`: Vocal impact word punch scale pop.
- **Zero Crossfade Bleed:** Outgoing scene finishes completely before incoming scene enters (`0.04s` separation gap).

---

## 4. Self-Healing Visual QA Loop
Before delivery rendering, `scripts/visual_qa.py`:
1. Navigates Playwright to the compiled HTML and scrubs to every scene midpoint.
2. Checks safe boundaries: `top >= 140px`, `bottom <= 1580px`, `left >= 64px`, `right <= 1016px`.
3. Checks for sibling collisions, text clipping, and blank frames (`autoAlpha == 0`).
4. Generates a stitched contact sheet (`qa_frames/contact_sheet.png`) and sends it to Gemini Vision for art direction critique.
5. If any scene fails, `self_healing_qa_loop` regenerates **only that specific scene snippet** (up to 2 retries) before approving the final render.

---

## 5. Compilation Commands
```bash
# Compile composition with auto-detected or specified theme:
python engine/compile_hyperframes.py \
  --storyboard path/to/storyboard.json \
  --timestamps path/to/timestamps.json \
  --audio assets/voiceover_en_clean.mp3 \
  --theme obsidian_kinetic \
  --out hyperframes_project/index.html

# Run automated visual QA with contact sheet generation:
python scripts/visual_qa.py \
  --html hyperframes_project/index.html \
  --out-dir .temp/qa_frames
```
