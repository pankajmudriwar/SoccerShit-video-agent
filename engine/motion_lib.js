/**
 * Viral ReelShort Studio — Media-First Cinematic GSAP Motion Library (`engine/motion_lib.js`)
 *
 * Rules:
 * - GPU-accelerated properties only: x, y, scale, scaleX, scaleY, rotation, clipPath, strokeDashoffset, autoAlpha.
 * - Full-bleed background imagery MUST be visible immediately at `t = st + 0.00s` (ZERO blank opening frames).
 * - Aggressive per-scene camera presets (`crash_zoom_in`, `ken_burns_pan`, `tilted_pullback`, `split_image_slide`).
 * - Crisp 0.20s editorial cuts (`whip_pan_left`, `whip_pan_up`, `zoom_punch_cut`, `flash_exposure_cut`, `iris_wipe`).
 * - Monotonic numeric counters locked from `sceneStart` with automatic duplicate-suffix deduplication (`100% %` -> `100%`).
 */

(function (global) {
  function _resolveEl(target) {
    if (!target || typeof document === "undefined") return null;
    if (typeof target !== "string") return target;
    const cleanId = target.startsWith("#") ? target.slice(1) : target;
    return document.getElementById(cleanId) || document.querySelector(target);
  }

  function _dedupeUnitSuffix(renderedStr, unitSuffix) {
    let out = String(renderedStr || "").trim();
    if (unitSuffix) {
      const esc = unitSuffix.trim().replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      if (esc) {
        // Collapse e.g. "100% %" or "100%%" or "626 GB GB" -> single clean unit
        out = out.replace(new RegExp(`(${esc})\\s*\\1+$`, "gi"), "$1");
      }
    }
    // General safeguard against common doubled unit glyphs regardless of caller suffix
    out = out.replace(/%\s*%+$/g, "%");
    out = out.replace(/\b(GB|TB|MB|TPS|TOK\/S)\s+\1\b/gi, "$1");
    out = out.replace(/([TBMK¢])\s+\1\b/g, "$1");
    return out;
  }

  function _isMotionV2() {
    return (
      typeof document !== "undefined" &&
      Boolean(document.documentElement) &&
      document.documentElement.dataset.shortsMotion === "v2"
    );
  }

  function _hasBackdropOrBlend(el) {
    if (!el || typeof getComputedStyle !== "function") return false;
    try {
      let cur = el;
      while (cur && cur.nodeType === 1) {
        const cs = getComputedStyle(cur);
        const bf = cs.backdropFilter || cs.webkitBackdropFilter || "none";
        const mb = cs.mixBlendMode || "normal";
        if ((bf && bf !== "none") || (mb && mb !== "normal")) return true;
        if (cur.id === "root" || cur.tagName === "BODY") break;
        cur = cur.parentElement;
      }
      if (typeof el.querySelector === "function") {
        const children = el.querySelectorAll(".studio-card, .film-grain-overlay, #cinematic-light-leak");
        if (children.length > 0) return true;
      }
    } catch {
      return true;
    }
    return false;
  }

  const HFMotion = {
    /**
     * Subtle deterministic ambient film sheen / grain / equalizer motion across totalDuration
     */
    addAmbientGridDrift(tl, selector, totalDuration, gridPeriod = 96, cycleDuration = 4.2) {
      const reps = Math.max(1, Math.ceil(totalDuration / cycleDuration));
      tl.fromTo(
        selector,
        { x: 0, y: 0 },
        { x: gridPeriod, y: gridPeriod, duration: cycleDuration, ease: "none", repeat: reps },
        0
      );
    },

    addLivingAmbientMotion(tl, totalDuration) {
      if (!tl || typeof tl.fromTo !== "function") return;
      if (typeof document !== "undefined" && document.querySelector(".film-grain-overlay")) {
        const grainCycle = 1.6;
        const grainReps = Math.max(1, Math.ceil(totalDuration / grainCycle));
        tl.fromTo(
          ".film-grain-overlay",
          { x: -16, y: -12 },
          { x: 16, y: 12, duration: grainCycle, yoyo: true, repeat: grainReps, ease: "steps(4)" },
          0
        );
      }
      if (typeof document !== "undefined" && document.querySelector("#cinematic-light-leak")) {
        const leakDur = 3.8;
        const leakReps = Math.max(1, Math.ceil(totalDuration / leakDur));
        tl.fromTo(
          "#cinematic-light-leak",
          { autoAlpha: 0.04, scale: 0.96, x: -40 },
          { autoAlpha: 0.16, scale: 1.08, x: 40, duration: leakDur, yoyo: true, repeat: leakReps, ease: "sine.inOut" },
          0
        );
      }
      if (typeof document !== "undefined") {
        const eqBars = document.querySelectorAll(".ambient-eq-bar");
        for (let i = 0; i < eqBars.length; i++) {
          const cycle = 0.26 + ((i * 7) % 5) * 0.05;
          const reps = Math.max(1, Math.ceil(totalDuration / cycle));
          const minS = 0.25 + ((i * 3) % 4) * 0.08;
          const maxS = 0.90 + ((i * 5) % 3) * 0.22;
          tl.fromTo(
            eqBars[i],
            { scaleY: minS, transformOrigin: "bottom center" },
            { scaleY: maxS, transformOrigin: "bottom center", duration: cycle, yoyo: true, repeat: reps, ease: "sine.inOut" },
            0
          );
        }
      }
    },

    /**
     * 4 AGGRESSIVE CINEMATIC CAMERA PRESETS FOR FULL-BLEED SCENE IMAGERY
     */
    addCinematicCamera(tl, imgSelector, startTime, endTime, preset = "crash_zoom_in") {
      if (!tl || typeof tl.fromTo !== "function") return;
      const span = Math.max(0.8, endTime - startTime);

      switch (preset) {
        case "ken_burns_pan": {
          tl.fromTo(
            imgSelector,
            { scale: 1.12, x: -38, transformOrigin: "50% 48%" },
            { scale: 1.24, x: 38, duration: span, ease: "none", transformOrigin: "50% 48%" },
            startTime
          );
          break;
        }

        case "tilted_pullback": {
          tl.fromTo(
            imgSelector,
            { scale: 1.25, rotation: 2.3, transformOrigin: "50% 50%" },
            { scale: 1.06, rotation: 0, duration: span, ease: "power1.out", transformOrigin: "50% 50%" },
            startTime
          );
          break;
        }

        case "split_image_slide": {
          const topPanel = imgSelector.replace("-bg", "-split-top");
          const botPanel = imgSelector.replace("-bg", "-split-bottom");
          const topImg = imgSelector;
          const botImg = `${imgSelector}-b`;
          if (typeof document !== "undefined" && document.querySelector(topPanel)) {
            tl.fromTo(topPanel, { x: -110 }, { x: 0, duration: 0.36, ease: "power3.out" }, startTime);
          }
          if (typeof document !== "undefined" && document.querySelector(botPanel)) {
            tl.fromTo(botPanel, { x: 110 }, { x: 0, duration: 0.36, ease: "power3.out" }, startTime);
          }
          tl.fromTo(
            topImg,
            { scale: 1.06, transformOrigin: "50% 50%" },
            { scale: 1.18, duration: span, ease: "none", transformOrigin: "50% 50%" },
            startTime
          );
          if (typeof document !== "undefined" && document.querySelector(botImg)) {
            tl.fromTo(
              botImg,
              { scale: 1.18, transformOrigin: "50% 50%" },
              { scale: 1.06, duration: span, ease: "none", transformOrigin: "50% 50%" },
              startTime
            );
          }
          break;
        }

        case "crash_zoom_in":
        default: {
          const punchDur = Math.min(0.45, span * 0.35);
          tl.fromTo(
            imgSelector,
            { scale: 1.32, transformOrigin: "50% 46%" },
            { scale: 1.08, duration: punchDur, ease: "power3.out", transformOrigin: "50% 46%" },
            startTime
          );
          const driftSpan = Math.max(0.3, span - punchDur);
          tl.to(
            imgSelector,
            { scale: 1.18, duration: driftSpan, ease: "none", transformOrigin: "50% 46%" },
            startTime + punchDur
          );
          break;
        }
      }
    },

    /**
     * Tactile Before/After Wipe Slider synced cleanly between clipped layer and vertical divider handle
     * Sweeps smoothly 82% -> 14% so both BEFORE (left) and AFTER (right) cards are fully readable.
     */
    addWipeSlider(tl, afterSelector, handleSelector, startTime, endTime) {
      if (!tl || typeof tl.fromTo !== "function") return;
      const st = Math.max(0, Number(startTime) || 0);
      const span = Math.max(0.9, (Number(endTime) || st + 2.0) - st);
      const t1 = st + span * 0.78;
      const d1 = Math.max(0.45, t1 - st);

      const proxy = { pct: 82 };
      const applyPct = (pct) => {
        const clamped = Math.max(10, Math.min(88, Number(pct) || 14));
        const afterEl = _resolveEl(afterSelector);
        if (afterEl) afterEl.style.clipPath = `inset(0 0 0 ${clamped.toFixed(1)}%)`;
        const hEl = _resolveEl(handleSelector);
        if (hEl) hEl.style.left = `${clamped.toFixed(1)}%`;
      };
      applyPct(82);

      tl.fromTo(
        proxy,
        { pct: 82 },
        { pct: 14, duration: d1, ease: "power2.inOut", immediateRender: false, onUpdate: () => applyPct(proxy.pct) },
        st
      );
    },

    /**
     * Gentle foreground overlay HUD camera drift (`1.0 -> 1.055`) without ever hiding frame 1
     */
    addCameraPush(tl, selector, startTime, endTime, endScale = 1.055) {
      const span = Math.max(0.8, endTime - startTime);
      tl.fromTo(
        selector,
        { scale: 1.0, y: 8, transformOrigin: "50% 48%" },
        { scale: endScale, y: -8, duration: span, ease: "none", transformOrigin: "50% 48%" },
        startTime
      );
    },

    /**
     * SHORTS_MOTION_V2: Alternating per-beat Ken-Burns / micro-zoom / drift within strict safe bounds.
     * Pure 2D scale/x/y (no preserve-3d around backdrop-filter layers).
     */
    addBeatCamera(tl, selector, startTime, endTime, beatIndex = 0, intensity = 1.0) {
      if (!tl || typeof tl.fromTo !== "function") return;
      const span = Math.max(0.8, endTime - startTime);
      const k = Math.max(0.25, Math.min(1.0, Number(intensity) || 1.0));
      const mode = Math.abs(Math.floor(Number(beatIndex) || 0)) % 4;
      const sMax = Number((1.0 + 0.026 * k).toFixed(4));
      const sMidLo = Number((1.0 + 0.006 * k).toFixed(4));
      const sMidHi = Number((1.0 + 0.018 * k).toFixed(4));
      const yAmp = Number((5 * k).toFixed(1));
      const xAmp = Number((4 * k).toFixed(1));

      if (mode === 1) {
        tl.fromTo(
          selector,
          { scale: sMax, x: 0, y: -yAmp, transformOrigin: "50% 48%" },
          { scale: 1.0, x: 0, y: yAmp, duration: span, ease: "sine.inOut", transformOrigin: "50% 48%" },
          startTime
        );
      } else if (mode === 2) {
        tl.fromTo(
          selector,
          { scale: sMidLo, x: -xAmp, y: Number((yAmp * 0.6).toFixed(1)), transformOrigin: "50% 48%" },
          { scale: sMidHi, x: xAmp, y: Number((-yAmp * 0.6).toFixed(1)), duration: span, ease: "sine.inOut", transformOrigin: "50% 48%" },
          startTime
        );
      } else if (mode === 3) {
        tl.fromTo(
          selector,
          { scale: sMidHi, x: xAmp, y: Number((-yAmp * 0.6).toFixed(1)), transformOrigin: "50% 48%" },
          { scale: sMidLo, x: -xAmp, y: Number((yAmp * 0.6).toFixed(1)), duration: span, ease: "sine.inOut", transformOrigin: "50% 48%" },
          startTime
        );
      } else {
        tl.fromTo(
          selector,
          { scale: 1.0, x: 0, y: yAmp, transformOrigin: "50% 48%" },
          { scale: sMax, x: 0, y: -yAmp, duration: span, ease: "sine.inOut", transformOrigin: "50% 48%" },
          startTime
        );
      }
    },

    /**
     * SHORTS_MOTION_V2: Subtle CSS 2.5D tilt-in reveal settling strictly to neutral (0deg/0px/1.0).
     * Automatically falls back to clean 2D reveal on backdrop-filter / mix-blend-mode layers.
     */
    addDepthReveal(tl, target, atTime, opts = {}) {
      if (!tl || typeof tl.fromTo !== "function") return;
      const t = Math.max(0, Number(atTime) || 0);
      const dur = Math.max(0.16, Number(opts.duration || 0.28));
      const yFrom = Number(opts.y !== undefined ? opts.y : 18);
      const fromAlpha = opts.fromAlpha !== undefined ? Number(opts.fromAlpha) : 0;
      const ease = opts.ease || "power3.out";
      const stagger = Number(opts.stagger || 0);

      let allow3d = _isMotionV2() && opts.force2d !== true;
      if (allow3d && typeof document !== "undefined") {
        const els = [];
        const items = Array.isArray(target) ? target : [target];
        for (const item of items) {
          if (typeof item === "string") {
            document.querySelectorAll(item).forEach((el) => els.push(el));
          } else if (item && item.nodeType === 1) {
            els.push(item);
          }
        }
        if (els.some(_hasBackdropOrBlend)) allow3d = false;
      }

      const fromProps = { y: yFrom, autoAlpha: fromAlpha, scale: Number(opts.fromScale ?? 0.975) };
      const toProps = { y: 0, autoAlpha: 1, opacity: 1, scale: 1.0, duration: dur, ease, clearProps: "willChange" };
      if (allow3d) {
        const rotX = Math.max(-10, Math.min(10, Number(opts.rotX !== undefined ? opts.rotX : 7)));
        const rotY = Math.max(-8, Math.min(8, Number(opts.rotY !== undefined ? opts.rotY : 0)));
        fromProps.transformPerspective = 1100;
        fromProps.rotationX = rotX;
        fromProps.rotationY = rotY;
        fromProps.transformOrigin = opts.transformOrigin || "50% 60%";
        toProps.transformPerspective = 1100;
        toProps.rotationX = 0;
        toProps.rotationY = 0;
        toProps.transformOrigin = opts.transformOrigin || "50% 60%";
      }
      if (stagger > 0) toProps.stagger = stagger;
      tl.fromTo(target, fromProps, toProps, t);
    },

    /**
     * Optical After Effects Blur-to-Sharp entrance reveal (capped <= 6px, clears filter: none on settle)
     */
    blurReveal(tl, target, atTime, opts = {}) {
      if (!tl || typeof tl.fromTo !== "function") return;
      const t = Math.max(0, Number(atTime) || 0);
      const dur = Number(opts.duration || 0.28);
      const yFrom = Number(opts.y !== undefined ? opts.y : 20);
      const blurPx = Math.min(6, Math.max(0, Number(opts.blur !== undefined ? opts.blur : 6)));
      const ease = opts.ease || "power3.out";
      const stagger = Number(opts.stagger || 0);
      const initT = opts.sceneStart !== undefined ? Number(opts.sceneStart) : (typeof tl._hfSceneStart === "number" ? tl._hfSceneStart : Math.max(0, t - 0.05));
      if (t > initT + 0.04) {
        tl.set(target, { autoAlpha: 0, y: yFrom, filter: `blur(${blurPx}px)`, willChange: "transform, opacity, filter" }, initT);
      }
      const toProps = {
        autoAlpha: 1,
        y: 0,
        filter: "none",
        duration: dur,
        ease,
        clearProps: "willChange",
      };
      if (stagger > 0) toProps.stagger = stagger;
      tl.fromTo(
        target,
        { autoAlpha: 0, y: yFrom, filter: `blur(${blurPx}px)`, willChange: "transform, opacity, filter" },
        toProps,
        t
      );
    },

    /**
     * Continuous After Effects-style living camera micro-drift across the scene
     */
    livingCamera(tl, selector, startSec, endSec, preset = "drift_in") {
      if (!tl || typeof tl.fromTo !== "function") return;
      const st = Math.max(0, Number(startSec) || 0);
      const en = Math.max(st + 0.4, Number(endSec) || st + 3.0);
      const dur = Number((en - st).toFixed(2));
      const p = String(preset || "drift_in");
      if (p === "gentle_pan") {
        tl.fromTo(
          selector,
          { y: 5 },
          { y: -5, duration: dur, ease: "none", transformOrigin: "center center" },
          st
        );
      } else if (p === "drift_out") {
        tl.fromTo(
          selector,
          { scale: 1.032, y: -4 },
          { scale: 1.0, y: 4, duration: dur, ease: "none", transformOrigin: "center center" },
          st
        );
      } else if (p === "drift_pan") {
        tl.fromTo(
          selector,
          { scale: 1.014, y: 6 },
          { scale: 1.028, y: -6, duration: dur, ease: "none", transformOrigin: "center center" },
          st
        );
      } else {
        tl.fromTo(
          selector,
          { scale: 1.0, y: 4 },
          { scale: 1.032, y: -4, duration: dur, ease: "none", transformOrigin: "center center" },
          st
        );
      }
    },

    /**
     * Rhythmic beat kick synced to key spoken numbers (`scale: 1.0 -> 1.06 -> 1.0`)
     */
    addBeatPunch(tl, selector, cueTime, peakScale = 1.06) {
      if (!tl || typeof tl.to !== "function") return;
      const t = Math.max(0, Number(cueTime) || 0);
      tl.to(selector, { scale: peakScale, duration: 0.10, ease: "power2.out", transformOrigin: "center center" }, t);
      tl.to(selector, { scale: 1.0, duration: 0.15, ease: "power2.inOut", transformOrigin: "center center" }, t + 0.10);
    },

    /**
     * GPU `scaleX` comparison bar race synced to spoken cue
     */
    addBarGrow(tl, selector, targetScaleX, cueTime, duration = 0.40, sceneStart = null) {
      if (!tl || typeof tl.fromTo !== "function") return;
      const t = Math.max(0, Number(cueTime) || 0);
      const initT = sceneStart !== null ? Number(sceneStart) : (typeof tl._hfSceneStart === "number" ? tl._hfSceneStart : Math.max(0, t - 0.05));
      if (t > initT + 0.02) {
        tl.set(selector, { scaleX: 0.04, transformOrigin: "left center", autoAlpha: 0.85 }, initT);
      }
      tl.fromTo(
        selector,
        { scaleX: 0.04, transformOrigin: "left center", autoAlpha: 0.85 },
        { scaleX: Number(targetScaleX) || 1.0, transformOrigin: "left center", autoAlpha: 1.0, duration: Math.max(0.2, duration), ease: "power3.out" },
        t
      );
    },

    /**
     * PUNCHY 0.20s EDITORIAL CUT TRANSITIONS (ZERO BLANK FRAMES)
     */
    addSceneTransition(tl, outSelector, inSelector, cutTime, type = "whip_pan_left", options = {}) {
      const dur = 0.20;
      const overlap = 0.08;
      const outStart = Math.max(0, cutTime - dur + overlap * 0.5);
      const outEnd = cutTime + overlap * 0.5;
      const inStart = Math.max(0, cutTime - overlap);
      const v2 = _isMotionV2();

      switch (type) {
        case "whip_pan_up": {
          tl.set(inSelector, { display: "flex", autoAlpha: 1, opacity: 1, zIndex: 25 }, inStart);
          tl.fromTo(
            inSelector,
            v2 ? { y: 1920, scale: 1.03, autoAlpha: 1 } : { y: 1920, autoAlpha: 1 },
            v2 ? { y: 0, scale: 1.0, autoAlpha: 1, duration: dur, ease: "power4.out" } : { y: 0, autoAlpha: 1, duration: dur, ease: "power4.out" },
            inStart
          );
          tl.to(outSelector, v2 ? { y: -420, autoAlpha: 0.35, duration: dur, ease: "power3.in" } : { y: -420, duration: dur, ease: "power3.in" }, outStart);
          tl.set(outSelector, { display: "none", zIndex: 10 }, outEnd);
          break;
        }

        case "fade_zoom":
        case "soft_fade": {
          tl.set(inSelector, { display: "flex", autoAlpha: 1, opacity: 1, zIndex: 25 }, inStart);
          tl.fromTo(
            inSelector,
            { scale: 1.06, autoAlpha: 0.85 },
            { scale: 1.0, autoAlpha: 1, duration: dur, ease: "power2.out" },
            inStart
          );
          tl.to(outSelector, { scale: 0.96, autoAlpha: 0, duration: dur, ease: "power2.in" }, outStart);
          tl.set(outSelector, { display: "none", zIndex: 10 }, outEnd);
          break;
        }

        case "zoom_punch_cut":
        case "zoom_portal":
        case "snap_pop": {
          tl.set(inSelector, { display: "flex", autoAlpha: 1, opacity: 1, zIndex: 25 }, inStart);
          tl.fromTo(
            inSelector,
            { scale: 1.18, autoAlpha: 1 },
            { scale: 1.0, autoAlpha: 1, duration: dur, ease: "power3.out" },
            inStart
          );
          tl.to(outSelector, v2 ? { scale: 0.90, autoAlpha: 0.35, duration: dur, ease: "power2.in" } : { scale: 0.90, duration: dur, ease: "power2.in" }, outStart);
          tl.set(outSelector, { display: "none", zIndex: 10 }, outEnd);
          break;
        }

        case "flash_exposure_cut": {
          tl.set(inSelector, { display: "flex", autoAlpha: 1, opacity: 1, zIndex: 25 }, inStart);
          tl.fromTo(
            inSelector,
            { scale: 1.06, autoAlpha: 1 },
            { scale: 1.0, autoAlpha: 1, duration: dur, ease: "power2.out" },
            inStart
          );
          if (typeof document !== "undefined" && document.querySelector("#editorial-flash-overlay")) {
            tl.fromTo("#editorial-flash-overlay", { autoAlpha: 0 }, { autoAlpha: 0.45, duration: 0.08, ease: "power2.out" }, Math.max(0, cutTime - 0.08));
            tl.to("#editorial-flash-overlay", { autoAlpha: 0, duration: 0.14, ease: "power2.in" }, cutTime);
          }
          tl.set(outSelector, { display: "none", zIndex: 10 }, outEnd);
          break;
        }

        case "iris_wipe":
        case "clip_wipe":
        case "split_curtain": {
          tl.set(inSelector, { display: "flex", autoAlpha: 1, opacity: 1, zIndex: 25 }, inStart);
          tl.fromTo(
            inSelector,
            { clipPath: "circle(14% at 50% 50%)", autoAlpha: 1 },
            { clipPath: "circle(125% at 50% 50%)", autoAlpha: 1, duration: dur, ease: "power3.out" },
            inStart
          );
          tl.to(outSelector, { scale: 0.95, duration: dur, ease: "power2.in" }, outStart);
          tl.set(outSelector, { display: "none", zIndex: 10 }, outEnd);
          break;
        }

        case "whip_pan_left":
        case "whip_slide":
        case "card_toss":
        default: {
          const dir = options.direction === "right" ? -1 : 1;
          tl.set(inSelector, { display: "flex", autoAlpha: 1, opacity: 1, zIndex: 25 }, inStart);
          tl.fromTo(
            inSelector,
            v2 ? { x: 1080 * dir, scale: 1.03, autoAlpha: 1 } : { x: 1080 * dir, autoAlpha: 1 },
            v2 ? { x: 0, scale: 1.0, autoAlpha: 1, duration: dur, ease: "power4.out" } : { x: 0, autoAlpha: 1, duration: dur, ease: "power4.out" },
            inStart
          );
          tl.to(outSelector, v2 ? { x: -420 * dir, autoAlpha: 0.35, duration: dur, ease: "power3.in" } : { x: -420 * dir, duration: dur, ease: "power3.in" }, outStart);
          tl.set(outSelector, { display: "none", zIndex: 10 }, outEnd);
          break;
        }
      }
    },

    /**
     * SHORTS_MOTION_V2: Crisp 0.11s transition for fetchup_motion/context_mode scenes.
     * Finishes strictly before DOM_AUDIT_JS checkpoint (st + 0.15s) to prevent scene_crossfade_bleed.
     */
    addContextTransition(tl, outSelector, inSelector, cutTime, type = "whip_slide", dir = 1) {
      if (!tl || typeof tl.fromTo !== "function") return;
      const st = Math.max(0, Number(cutTime) || 0);
      const dur = 0.11;
      const d = dir >= 0 ? 1 : -1;

      tl.set(inSelector, { display: "block", autoAlpha: 1, opacity: 1 }, st);
      if (type === "slide_up") {
        tl.fromTo(inSelector, { y: 80, autoAlpha: 1 }, { y: 0, autoAlpha: 1, duration: dur, ease: "power3.out" }, st);
        tl.to(outSelector, { y: -48, autoAlpha: 0, duration: dur, ease: "power2.in" }, st);
      } else if (type === "fade_zoom") {
        tl.fromTo(inSelector, { scale: 1.04, autoAlpha: 0.88 }, { scale: 1.0, autoAlpha: 1, duration: dur, ease: "power2.out" }, st);
        tl.to(outSelector, { scale: 0.97, autoAlpha: 0, duration: dur, ease: "power2.in" }, st);
      } else if (type === "iris_soft") {
        tl.fromTo(
          inSelector,
          { clipPath: "circle(22% at 50% 46%)", autoAlpha: 1 },
          { clipPath: "circle(135% at 50% 46%)", autoAlpha: 1, duration: dur, ease: "power2.out" },
          st
        );
        tl.set(inSelector, { clipPath: "none" }, st + dur + 0.01);
        tl.to(outSelector, { autoAlpha: 0, duration: dur, ease: "power2.in" }, st);
      } else {
        tl.fromTo(
          inSelector,
          { x: 96 * d, scale: 1.02, autoAlpha: 1 },
          { x: 0, scale: 1.0, autoAlpha: 1, duration: dur, ease: "power3.out" },
          st
        );
        tl.to(outSelector, { x: -64 * d, autoAlpha: 0, duration: dur, ease: "power2.in" }, st);
      }
      tl.set(outSelector, { display: "none", autoAlpha: 0, x: 0, y: 0, scale: 1 }, st + dur);
    },

    /**
     * Stagger entrance for compact HUD items or headline words
     */
    addStaggerEntrance(tl, selector, startTime, stagger = 0.06, fromY = 22, dur = 0.26) {
      if (_isMotionV2()) {
        HFMotion.addDepthReveal(tl, selector, startTime, {
          duration: dur,
          y: fromY,
          stagger,
          fromScale: 0.96,
          rotX: 6,
          fromAlpha: 0,
        });
        return;
      }
      tl.fromTo(
        selector,
        { y: fromY, autoAlpha: 0, scale: 0.96 },
        { y: 0, autoAlpha: 1, scale: 1.0, duration: dur, stagger: stagger, ease: "power3.out" },
        startTime
      );
    },

    /**
     * Subtle float for glass callout badges
     */
    addHeroFloat(tl, selector, startTime, endTime, amplitude = 8, cycleDuration = 1.8) {
      const span = Math.max(cycleDuration, endTime - startTime);
      const passes = Math.max(1, Math.floor(span / cycleDuration));
      const reps = Math.max(0, passes - 1);
      tl.fromTo(
        selector,
        { y: -amplitude * 0.4 },
        { y: amplitude, duration: cycleDuration, yoyo: true, repeat: reps, ease: "sine.inOut" },
        startTime
      );
    },

    /**
     * Kept for backwards compatibility where charts/underlines draw cleanly
     */
    addDrawSVGLine(tl, pathSelector, startTime, duration = 0.8, ease = "power2.out", sceneStart = null) {
      let pathLen = 1200;
      try {
        const el = typeof document !== "undefined" ? document.querySelector(pathSelector) : null;
        if (el && typeof el.getTotalLength === "function") {
          pathLen = Math.max(200, Math.ceil(el.getTotalLength()) + 20);
        }
      } catch {
        pathLen = 1200;
      }
      const initT = sceneStart !== null ? Number(sceneStart) : (typeof tl._hfSceneStart === "number" ? tl._hfSceneStart : Math.max(0, startTime - 0.05));
      if (startTime > initT + 0.02) {
        tl.set(pathSelector, { strokeDashoffset: pathLen, strokeDasharray: pathLen }, initT);
      }
      tl.fromTo(
        pathSelector,
        { strokeDashoffset: pathLen, strokeDasharray: pathLen },
        { strokeDashoffset: 0, duration: duration, ease: ease, immediateRender: false },
        startTime
      );
    },

    /**
     * Monotonic numeric counter locked from `sceneStart` -> spoken `startTime` -> `toVal`.
     * Strips duplicate trailing unit suffixes automatically (e.g. `100% %` -> `100%`).
     */
    addNumericCounter(tl, selector, arg3, arg4, arg5, arg6, arg7, arg8) {
      if (!tl || typeof tl.to !== "function") return;

      let fromVal, toVal, startTime, duration, opts;
      if (typeof arg7 === "function" || (typeof arg7 === "string" && typeof arg5 === "number" && typeof arg6 === "number")) {
        startTime = Number(arg3) || 0;
        duration = Number(arg4) || 0.75;
        fromVal = Number(arg5) || 0;
        toVal = Number(arg6) || 0;
        opts = typeof arg7 === "function" ? { formatter: arg7, ease: arg8 } : { prefix: arg7, ease: arg8 };
      } else {
        fromVal = Number(arg3);
        toVal = Number(arg4);
        startTime = Number(arg5);
        duration = Number(arg6);
        opts = arg7;
      }

      const startNum = Number.isFinite(fromVal) ? fromVal : 0;
      const endNum = Number.isFinite(toVal) ? toVal : 0;
      const at = Number.isFinite(startTime) ? Math.max(0, startTime) : 0;
      const dur = Number.isFinite(duration) ? Math.max(0.15, duration) : 0.70;

      const optObj = typeof opts === "object" && opts !== null ? opts : {};
      const fmtFn = typeof opts === "function" ? opts : optObj.formatter;
      const prefix = typeof opts === "string" ? opts : (optObj.prefix || "");
      const suffix = optObj.suffix || "";
      const ease = optObj.ease || "power2.out";
      const commas = optObj.commas !== false;
      const decimals = typeof optObj.decimals === "number"
        ? optObj.decimals
        : (Number.isInteger(endNum) && Number.isInteger(startNum) ? 0 : 2);

      const formatValue = (v) => {
        if (typeof fmtFn === "function") {
          return _dedupeUnitSuffix(String(fmtFn(v)), suffix);
        }
        let numStr;
        if (decimals === 0) {
          const rounded = Math.round(v);
          numStr = commas ? rounded.toLocaleString("en-US") : String(rounded);
        } else {
          const fixed = Number(v).toFixed(decimals);
          if (commas) {
            const parts = fixed.split(".");
            parts[0] = Number(parts[0]).toLocaleString("en-US");
            numStr = parts.join(".");
          } else {
            numStr = fixed;
          }
        }
        return _dedupeUnitSuffix(`${prefix}${numStr}${suffix}`, suffix);
      };

      const renderCounter = (rawVal) => {
        const clamped = startNum <= endNum
          ? Math.min(endNum, Math.max(startNum, rawVal))
          : Math.max(endNum, Math.min(startNum, rawVal));
        const el = _resolveEl(selector);
        if (el) el.textContent = formatValue(clamped);
      };

      const elNow = _resolveEl(selector);
      if (elNow) elNow.textContent = formatValue(startNum);

      const initTime = typeof optObj.sceneStart === "number"
        ? optObj.sceneStart
        : (typeof tl._hfSceneStart === "number" ? tl._hfSceneStart : Math.max(0, at - 0.05));

      const preSpan = at - initTime;
      if (preSpan > 0.02) {
        const preProxy = { v: startNum };
        tl.fromTo(
          preProxy,
          { v: startNum },
          {
            v: startNum,
            duration: preSpan,
            ease: "none",
            immediateRender: false,
            onUpdate: () => renderCounter(startNum)
          },
          initTime
        );
      }

      const mainProxy = { v: startNum };
      tl.fromTo(
        mainProxy,
        { v: startNum },
        {
          v: endNum,
          duration: dur,
          ease: ease,
          immediateRender: false,
          onUpdate: () => renderCounter(mainProxy.v),
          onComplete: () => renderCounter(endNum)
        },
        at
      );
      tl.call(() => renderCounter(endNum), null, at + dur);
    },

    /**
     * Persistent word-by-word spotlight illumination (stays lit through scene end)
     */
    addWordSpotlight(tl, selectorOrPrefix, wordSchedules, sceneStart = null) {
      if (!Array.isArray(wordSchedules) || !tl) return;
      const initT = sceneStart !== null ? Number(sceneStart) : (typeof tl._hfSceneStart === "number" ? tl._hfSceneStart : 0);
      for (let i = 0; i < wordSchedules.length; i++) {
        const item = wordSchedules[i];
        const target = item.selector || (selectorOrPrefix.includes(" ") ? selectorOrPrefix : `${selectorOrPrefix}-${i}`);
        const at = Number(item.time) || initT;
        if (at > initT + 0.02) {
          tl.set(target, { opacity: 0.45 }, initT);
        }
        tl.to(
          target,
          {
            opacity: 1,
            autoAlpha: 1,
            color: item.accent ? (item.accentColor || "var(--accent-primary)") : (item.litColor || "#FFFFFF"),
            scale: item.accent ? 1.04 : 1.0,
            duration: 0.16,
            ease: "power2.out"
          },
          at
        );
      }
    }
  };

  global.HFMotion = HFMotion;
})(typeof window !== "undefined" ? window : globalThis);
