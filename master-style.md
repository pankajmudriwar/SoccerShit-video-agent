# 🎨 Master Visual Style & Editorial DNA Specification (`master-style.md`)

This master style document defines the reverse-engineered visual, editorial, and motion design signature cloned from the creator's videos in `Style Reference/`. Every vertical 9:16 reel in this workspace must strictly adhere to these design tokens and pacing benchmarks.

---

## 1. Canvas & Technical Specs
- **Aspect Ratio:** 9:16 Vertical (`1080 × 1920` px)
- **Frame Rate:** 30.0 fps
- **Canvas Base:** Matte studio off-white / light-gray (`#EFEFEF` to `#F4F4F4`)
- **Architectural Background:** Subtle 1px dashed architectural grid lines (`#D8D8D8`, `stroke-dasharray: 6 6` or CSS dashed background) centered behind key compositions to establish technical authority.
- **Safe Margins:**
  - **Top Safe Zone:** 140 px (below mobile OS status indicators)
  - **Bottom Safe Zone:** 220 px (above TikTok/Reels caption title and scrub bar)
  - **Right Safe Zone:** 120 px (clear of like, comment, bookmark, and share buttons)
  - **Left Safe Zone:** 80 px
  - **Active Content Box:** `X: 80 to 960 px`, `Y: 140 to 1700 px`
  - **Captions Floating Zone:** `bottom: 180px; width: 100%;` (max 3–4 words at a time, strictly non-overlapping sequential windows)

---

## 2. Watermark Signature
- **Watermark Text:** Optional dynamic `CHANNEL_WATERMARK` (empty string `""` when unset)
- **Position:** Top-Right corner (`position: absolute; top: 64px; right: 48px;`)
- **Typography:** `Inter`, `font-size: 26px`, `font-weight: 600`, `letter-spacing: -0.02em`
- **Color:** Semi-transparent charcoal `rgba(20, 20, 20, 0.42)`
- **Z-Index:** `9999` (stays pinned permanently across all scenes)

---

## 3. Physical Depth & Card Anatomy
Unlike flat card mockups, the creator's signature utilizes hyper-polished studio depth:
- **Layered Studio Shadow:**
  ```css
  box-shadow: 0 20px 50px rgba(0, 0, 0, 0.12), 0 4px 12px rgba(0, 0, 0, 0.06);
  ```
- **Surface Styling:**
  - Card background: `#FFFFFF` or frosted `#FFFFFFEE` with `backdrop-filter: blur(16px)`
  - Border: `1px solid rgba(0, 0, 0, 0.08)` or `1px solid rgba(255, 255, 255, 0.8)`
  - Corner radius: `28px` for primary cards, `16px` for nested badges, `9999px` for pill tracks
- **Recessed Pill Tracks:**
  - Background: Inner shadow `#E8E8E8` or `#E4E4E4` (`box-shadow: inset 0 2px 6px rgba(0,0,0,0.08)`)
  - Border: `1px solid rgba(0,0,0,0.06)`
- **Glossy 3D Logo / Icon Pucks:**
  - Dimensions: `80px × 80px` to `100px × 100px` circular discs
  - Gradient surface: `linear-gradient(135deg, #FFFFFF 0%, #F0F0F0 100%)`
  - Subtle highlight ring: `box-shadow: 0 10px 24px rgba(0,0,0,0.14), inset 0 1px 1px #FFFFFF`

---

## 4. Kinetic Typography System
- **Font Family:** `Inter`, `-apple-system`, `BlinkMacSystemFont`, `sans-serif`
- **Color Hierarchy:**
  - Dark Charcoal: `#1A1A1A` for standard body/sentence headlines
  - Ultra-Bold Black: `#000000` (`font-weight: 800` or `900`) for focal statements
  - Progressive Gray-to-Black Word Reveal: Inactive words `#9A9A9A` / `#B0B0B0` transitioning to `#000000` as spoken
  - Emphasis Italics: *Italic serif or slanted Inter* for secondary contrast
  - **Punchline Highlight Pill:** Solid `#111111` black rectangular bar with `#FFFFFF` crisp text (`padding: 10px 24px; border-radius: 9999px; font-weight: 800; letter-spacing: -0.01em;`)

---

## 5. Visual Asset Catalog (9 Scene Compositions)
1. **Beat 1 (0.0s – 7.5s): Chatbot to Global Economy**
   - Floating chat-prompt input bar with blinking cursor that fractures/shatters outward.
   - Reveals an SVG globe with radiating financial nodes and connecting arcs.
   - Black highlight bar: `[ GLOBAL ECONOMY ]`.
2. **Beat 2 (7.5s – 15.0s): 44 Frontier Models in 2026**
   - Recessed horizontal pill track with 3 glossy circular 3D logo pucks (Google Gemini, OpenAI, Claude).
   - Rolling number counter animating up from `00` to `44 Models`.
3. **Beat 3 (15.0s – 23.5s): Anthropic $1.5T Nasdaq IPO**
   - Tilted 3D floating stock ticker card (`ANT • $83.00 ▲`) with live animated SVG green growth curve.
   - Floating notification banner popping in: `Valuation: $1.5 Trillion`.
4. **Beat 4 (23.5s – 33.5s): Permanent Infrastructure**
   - Crossed-out `"HYPE"` badge fading out.
   - 3 floating glossy circular icon pucks connected by sleek black architectural connector lines: Power Grid ➔ Cloud Servers ➔ AI Core.
   - Black highlight bar: `[ PERMANENT INFRASTRUCTURE ]`.
5. **Beat 5 (33.5s – 43.5s): OpenAI Report — 40% Headcount Trade-off**
   - Angled 3D "Internal Report" document mockup.
   - 10-person silhouette grid where 4 icons fade to red/outline (`-40%`) while a coding agent badge scales up.
6. **Beat 6 (43.5s – 51.5s): $23,000 / Day Agent Spend**
   - Zoomed dark-mode terminal & API billing meter UI mockup (`#0F141C`) angled with studio shadow.
   - Live log lines streaming rapidly into rolling meter counter reaching `$23,000 / day`.
7. **Beat 7 (51.5s – 58.5s): Reality Check — AI Slop**
   - Playful editorial stack of red-flagged GitHub PR cards (`PR #402 Rejected • AI Slop`) with subtle spring shake.
   - Badge: `⚠️ ZERO TASTE`.
8. **Beat 8 (58.5s – 66.5s): The Winning Workflow**
   - Human Architect icon linked to AI Agent icon by stepped black connector line.
   - 3 sparkle bullet steps: `✦ Agent Drafts` ➔ `✦ Human Architects` ➔ `✦ Agent Executes`.
9. **Beat 9 (66.5s – 73.9s): Climax & Retention Loop**
   - Centered kinetic typography on faint dashed grid highlighting core human assets:
     - `✦ Taste`
     - `✦ Judgment`
     - `✦ Architecture`
   - Closes on solid black punchline bar: `[ 24/7 SUPER WORKFORCE ]`.

---

## 6. Zero-Overlap Kinetic Caption Engine
- **Sequential Windows:** Each caption chunk $N$ is active strictly over $[S_N, E_N)$ where $E_N \le S_{N+1}$.
- **Unmounting:** Each chunk is unmounted/hidden before the next chunk appears.
- **Position:** `bottom: 180px; left: 0; width: 100%; text-align: center; pointer-events: none;`
- **Typography:** `font-size: 42px; font-weight: 700; color: #111111;` with individual words highlighting to `#000000` against subtle background or clean shadow.

---

## 7. Non-Negotiable Motion & Layout Engineering Rules (v2+)
Every automated video built with `hyperframes_project/motion_standards.css` and `motion_helpers.js` enforces these hard constraints:
1. **Zero Header Badge Collision:** Never use `position: absolute` on header stamps/badges inside cards. Always use `.card-header-row` (flex space-between, `gap: 12px`) with `.card-subtitle-left` (`flex: 1; min-width: 0; text-align: left;`) and non-wrapping badge (`flex-shrink: 0; white-space: nowrap;`).
2. **Zero Dead Holds (> 1.5s):** Continuous ambient grid drift + `.hero-float-wrap` (`y: "+=6"`, `2.4s`, `sine.inOut`) + beat/speech-synced highlights, streaming terminal logs, blinking cursors, and numeric counters.
3. **Single-Line Pills & Unclipped Stacks:** All badges (`.status-pill`, `.pr-badge-red`, `.memo-stamp`) must specify `white-space: nowrap; flex-shrink: 0;`. Stacked cards maintain generous vertical separation so rear badges are never sliced.
4. **Clean Step List Titles:** Never duplicate circular badge numbers (`1`, `2`, `3`) inside step headings. Reveal steps strictly ahead of or synced to spoken phrases with >= 2.2s collective readability window.
5. **Strict Non-Overlapping Scene Cuts:** Every scene exit (`opacity: 0, scale: 0.96, duration: 0.22`) completes fully with `display: none` BEFORE the next scene enters (`opacity: 1, scale: 1.0, duration: 0.28`), leaving a clean `0.05s` separation gap.
