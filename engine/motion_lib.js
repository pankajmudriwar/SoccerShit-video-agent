/**
 * Viral ReelShort Studio — Continuous Word-Synced GSAP Motion Library (`engine/motion_lib.js`)
 *
 * Rules:
 * - GPU-accelerated properties only: x, y, scale, scaleX, scaleY, rotation, clipPath, strokeDashoffset, autoAlpha.
 * - ZERO blank gap frames between scenes (seamless overlapping cut transitions anchored to exact sentence starts).
 * - Continuous camera push + living SVG loops (`addPulseNodes`, `addDataFlowDash`, `addKineticTicker`, `addBarGrow`) so NO frame freezes.
 * - Strictly monotonic counters locked from `sceneStart` -> spoken `startTime` -> `toVal` (zero backwards snapping).
 */

(function (global) {
  function _resolveEl(target) {
    if (!target || typeof document === "undefined") return null;
    if (typeof target !== "string") return target;
    const cleanId = target.startsWith("#") ? target.slice(1) : target;
    return document.getElementById(cleanId) || document.querySelector(target);
  }

  const HFMotion = {
    /**
     * Continuous subtle ambient background / grid drift
     */
    addAmbientGridDrift(tl, selector, totalDuration, gridPeriod = 96, cycleDuration = 4.6) {
      const reps = Math.max(1, Math.ceil(totalDuration / cycleDuration));
      tl.fromTo(
        selector,
        { x: 0, y: 0 },
        { x: gridPeriod, y: gridPeriod, duration: cycleDuration, ease: "none", repeat: reps },
        0
      );
    },

    /**
     * Deterministic continuous living ambient layer: drifting glow orbs, scanline sweep & bottom equalizer
     */
    addLivingAmbientMotion(tl, totalDuration) {
      if (!tl || typeof tl.fromTo !== "function") return;
      const orbDur = 6.0;
      const orbReps = Math.max(1, Math.ceil(totalDuration / orbDur));
      if (typeof document !== "undefined" && document.querySelector(".ambient-orb-1")) {
        tl.fromTo(
          ".ambient-orb-1",
          { x: -70, y: -40, scale: 0.94 },
          { x: 90, y: 80, scale: 1.12, duration: orbDur, yoyo: true, repeat: orbReps, ease: "sine.inOut" },
          0
        );
      }
      if (typeof document !== "undefined" && document.querySelector(".ambient-orb-2")) {
        tl.fromTo(
          ".ambient-orb-2",
          { x: 80, y: 50, scale: 1.08 },
          { x: -85, y: -70, scale: 0.92, duration: orbDur * 1.15, yoyo: true, repeat: orbReps, ease: "sine.inOut" },
          0
        );
      }
      if (typeof document !== "undefined" && document.querySelector(".ambient-scanline")) {
        const scanDur = 4.2;
        const scanReps = Math.max(1, Math.ceil(totalDuration / scanDur));
        tl.fromTo(
          ".ambient-scanline",
          { y: -120, autoAlpha: 0.0 },
          { y: 1960, autoAlpha: 0.24, duration: scanDur, repeat: scanReps - 1, ease: "none" },
          0
        );
      }
      if (typeof document !== "undefined") {
        const eqBars = document.querySelectorAll(".ambient-eq-bar");
        for (let i = 0; i < eqBars.length; i++) {
          const cycle = 0.28 + ((i * 7) % 5) * 0.06;
          const reps = Math.max(1, Math.ceil(totalDuration / cycle));
          const minS = 0.25 + ((i * 3) % 4) * 0.08;
          const maxS = 0.85 + ((i * 5) % 3) * 0.25;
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
     * Energetic continuous camera push + vertical drift across active scene (1.0 -> 1.075, y: 12 -> -12)
     */
    addCameraPush(tl, selector, startTime, endTime, endScale = 1.075) {
      const span = Math.max(0.8, endTime - startTime);
      tl.fromTo(
        selector,
        { scale: 1.0, y: 12, transformOrigin: "50% 48%" },
        { scale: endScale, y: -12, duration: span, ease: "none", transformOrigin: "50% 48%" },
        startTime
      );
    },

    /**
     * Rhythmic beat kick synced to key spoken numbers (`scale: 1.0 -> 1.045 -> 1.0`)
     */
    addBeatPunch(tl, selector, cueTime, peakScale = 1.045) {
      if (!tl || typeof tl.to !== "function") return;
      const t = Math.max(0, Number(cueTime) || 0);
      tl.to(selector, { scale: peakScale, duration: 0.11, ease: "power2.out", transformOrigin: "center center" }, t);
      tl.to(selector, { scale: 1.0, duration: 0.16, ease: "power2.inOut", transformOrigin: "center center" }, t + 0.11);
    },

    /**
     * Continuous pulsing network / neural / telemetry nodes across `[st, en]`
     */
    addPulseNodes(tl, selector, st, en, cycleDuration = 0.85) {
      if (!tl || typeof tl.fromTo !== "function") return;
      const span = Math.max(cycleDuration, en - st);
      const reps = Math.max(1, Math.floor(span / cycleDuration));
      tl.fromTo(
        selector,
        { scale: 0.86, autoAlpha: 0.55, transformOrigin: "center center" },
        {
          scale: 1.28,
          autoAlpha: 1.0,
          duration: cycleDuration,
          yoyo: true,
          repeat: reps,
          stagger: 0.12,
          ease: "sine.inOut",
          transformOrigin: "center center"
        },
        st
      );
    },

    /**
     * Continuously flowing dashed SVG signal path across `[st, en]`
     */
    addDataFlowDash(tl, selector, st, en, dashCycle = 48) {
      if (!tl || typeof tl.fromTo !== "function") return;
      const span = Math.max(0.8, en - st);
      const flowSpeed = Math.max(2, Math.round(span * 2.2));
      tl.fromTo(
        selector,
        { strokeDashoffset: 0 },
        { strokeDashoffset: -dashCycle * flowSpeed, duration: span, ease: "none" },
        st
      );
    },

    /**
     * Continuously scrolling horizontal ticker / marquee strip across `[st, en]`
     */
    addKineticTicker(tl, selector, st, en, distance = -280) {
      if (!tl || typeof tl.fromTo !== "function") return;
      const span = Math.max(0.8, en - st);
      tl.fromTo(
        selector,
        { x: 0 },
        { x: distance, duration: span, ease: "none" },
        st
      );
    },

    /**
     * GPU `scaleX` bar race: stays retracted before `cueTime` and shoots to `targetScaleX` right on cue
     */
    addBarGrow(tl, selector, targetScaleX, cueTime, duration = 0.45, sceneStart = null) {
      if (!tl || typeof tl.fromTo !== "function") return;
      const t = Math.max(0, Number(cueTime) || 0);
      const initT = sceneStart !== null ? Number(sceneStart) : (typeof tl._hfSceneStart === "number" ? tl._hfSceneStart : Math.max(0, t - 0.05));
      if (t > initT + 0.02) {
        tl.set(selector, { scaleX: 0.02, transformOrigin: "left center", autoAlpha: 0.85 }, initT);
      }
      tl.fromTo(
        selector,
        { scaleX: 0.02, transformOrigin: "left center", autoAlpha: 0.85 },
        { scaleX: Number(targetScaleX) || 1.0, transformOrigin: "left center", autoAlpha: 1.0, duration: Math.max(0.2, duration), ease: "power3.out" },
        t
      );
    },

    /**
     * Subtle organic float for foreground hero visual props
     */
    addHeroFloat(tl, selector, startTime, endTime, amplitude = 10, cycleDuration = 2.0) {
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
     * 6 DISTINCT ZERO-GAP SCENE TRANSITIONS (never flashes blank frame)
     */
    addSceneTransition(tl, outSelector, inSelector, cutTime, type = "whip_slide", options = {}) {
      const durOut = options.durOut || 0.20;
      const durIn = options.durIn || 0.22;
      const overlap = 0.08;

      const outStart = Math.max(0, cutTime - durOut + overlap * 0.5);
      const outEnd = cutTime + overlap * 0.5;
      const inStart = Math.max(0, cutTime - overlap);

      switch (type) {
        case "whip_slide": {
          const dir = options.direction === "left" ? -1 : 1;
          tl.set(inSelector, { display: "flex", zIndex: 25 }, inStart);
          tl.fromTo(
            inSelector,
            { x: 1080 * dir, autoAlpha: 1 },
            { x: 0, autoAlpha: 1, duration: durIn, ease: "power3.out" },
            inStart
          );
          tl.to(outSelector, { x: -340 * dir, autoAlpha: 0.4, duration: durOut, ease: "power2.in" }, outStart);
          tl.set(outSelector, { display: "none", zIndex: 10 }, outEnd);
          break;
        }

        case "clip_wipe": {
          tl.set(inSelector, { display: "flex", zIndex: 25 }, inStart);
          tl.fromTo(
            inSelector,
            { clipPath: "inset(100% 0% 0% 0%)", autoAlpha: 1 },
            { clipPath: "inset(0% 0% 0% 0%)", autoAlpha: 1, duration: durIn, ease: "power3.out" },
            inStart
          );
          tl.to(outSelector, { scale: 0.96, duration: durOut, ease: "power2.in" }, outStart);
          tl.set(outSelector, { display: "none", zIndex: 10 }, outEnd);
          break;
        }

        case "zoom_portal": {
          tl.set(inSelector, { display: "flex", zIndex: 25 }, inStart);
          tl.fromTo(
            inSelector,
            { scale: 0.86, autoAlpha: 0 },
            { scale: 1.0, autoAlpha: 1, duration: durIn, ease: "back.out(1.25)" },
            inStart
          );
          tl.to(outSelector, { scale: 1.12, autoAlpha: 0, duration: durOut, ease: "power2.in" }, outStart);
          tl.set(outSelector, { display: "none", zIndex: 10 }, outEnd);
          break;
        }

        case "card_toss": {
          tl.set(inSelector, { display: "flex", zIndex: 25 }, inStart);
          tl.fromTo(
            inSelector,
            { y: 260, rotation: 3, autoAlpha: 0 },
            { y: 0, rotation: 0, autoAlpha: 1, duration: durIn, ease: "power3.out" },
            inStart
          );
          tl.to(outSelector, { y: -200, rotation: -4, autoAlpha: 0, duration: durOut, ease: "power2.in" }, outStart);
          tl.set(outSelector, { display: "none", zIndex: 10 }, outEnd);
          break;
        }

        case "split_curtain": {
          tl.set(inSelector, { display: "flex", zIndex: 25 }, inStart);
          tl.fromTo(
            inSelector,
            { clipPath: "inset(0% 50% 0% 50%)", autoAlpha: 1 },
            { clipPath: "inset(0% 0% 0% 0%)", autoAlpha: 1, duration: durIn, ease: "power3.out" },
            inStart
          );
          tl.to(outSelector, { scale: 0.95, duration: durOut, ease: "power2.in" }, outStart);
          tl.set(outSelector, { display: "none", zIndex: 10 }, outEnd);
          break;
        }

        case "snap_pop":
        default: {
          tl.set(inSelector, { display: "flex", zIndex: 25 }, inStart);
          tl.fromTo(
            inSelector,
            { scale: 1.08, autoAlpha: 0 },
            { scale: 1.0, autoAlpha: 1, duration: durIn, ease: "back.out(1.4)" },
            inStart
          );
          tl.to(outSelector, { scale: 0.94, autoAlpha: 0, duration: durOut, ease: "power2.in" }, outStart);
          tl.set(outSelector, { display: "none", zIndex: 10 }, outEnd);
          break;
        }
      }
    },

    /**
     * Stagger entrance for grouped nodes, cards, or list items
     */
    addStaggerEntrance(tl, selector, startTime, stagger = 0.08, fromY = 28, dur = 0.32) {
      tl.fromTo(
        selector,
        { y: fromY, autoAlpha: 0, scale: 0.95 },
        { y: 0, autoAlpha: 1, scale: 1.0, duration: dur, stagger: stagger, ease: "power3.out" },
        startTime
      );
    },

    /**
     * Animated SVG line/stroke draw computing exact path length when possible
     */
    addDrawSVGLine(tl, pathSelector, startTime, duration = 0.9, ease = "power2.out", sceneStart = null) {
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
     * Primary signature: addNumericCounter(tl, selector, fromVal, toVal, startTime, duration, opts)
     * Also tolerates legacy signature: addNumericCounter(tl, selector, startTime, duration, fromVal, toVal, formatter, ease)
     */
    addNumericCounter(tl, selector, arg3, arg4, arg5, arg6, arg7, arg8) {
      if (!tl || typeof tl.to !== "function") return;

      let fromVal, toVal, startTime, duration, opts;
      if (typeof arg7 === "function" || (typeof arg7 === "string" && typeof arg5 === "number" && typeof arg6 === "number")) {
        // Legacy arg order: (tl, id, startTime, duration, fromVal, toVal, formatter, ease)
        startTime = Number(arg3) || 0;
        duration = Number(arg4) || 0.8;
        fromVal = Number(arg5) || 0;
        toVal = Number(arg6) || 0;
        opts = typeof arg7 === "function" ? { formatter: arg7, ease: arg8 } : { prefix: arg7, ease: arg8 };
      } else {
        // Canonical arg order: (tl, selector, fromVal, toVal, startTime, duration, opts)
        fromVal = Number(arg3);
        toVal = Number(arg4);
        startTime = Number(arg5);
        duration = Number(arg6);
        opts = arg7;
      }

      const startNum = Number.isFinite(fromVal) ? fromVal : 0;
      const endNum = Number.isFinite(toVal) ? toVal : 0;
      const at = Number.isFinite(startTime) ? Math.max(0, startTime) : 0;
      const dur = Number.isFinite(duration) ? Math.max(0.15, duration) : 0.75;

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
        if (typeof fmtFn === "function") return String(fmtFn(v));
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
        return `${prefix}${numStr}${suffix}`;
      };

      const renderCounter = (rawVal) => {
        const clamped = startNum <= endNum
          ? Math.min(endNum, Math.max(startNum, rawVal))
          : Math.max(endNum, Math.min(startNum, rawVal));
        const el = _resolveEl(selector);
        if (el) el.textContent = formatValue(clamped);
      };

      // Guarantee DOM starts cleanly at `fromVal` and NEVER shows `toVal` early before snapping backwards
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

      // Keep final `toVal` locked cleanly after tween ends
      tl.call(() => renderCounter(endNum), null, at + dur);
    },

    /**
     * Persistent word-by-word spotlight illumination for `cinematic_quote_spotlight`.
     * Phrases turn bright + accent-highlighted right on cue and STAY lit through scene end.
     */
    addWordSpotlight(tl, selectorOrPrefix, wordSchedules, sceneStart = null) {
      if (!Array.isArray(wordSchedules) || !tl) return;
      const initT = sceneStart !== null ? Number(sceneStart) : (typeof tl._hfSceneStart === "number" ? tl._hfSceneStart : 0);
      for (let i = 0; i < wordSchedules.length; i++) {
        const item = wordSchedules[i];
        const target = item.selector || (selectorOrPrefix.includes(" ") ? selectorOrPrefix : `${selectorOrPrefix}-${i}`);
        const at = Number(item.time) || initT;
        if (at > initT + 0.02) {
          tl.set(target, { opacity: 0.35, color: item.mutedColor || "var(--ink-secondary)" }, initT);
        }
        tl.to(
          target,
          {
            opacity: 1,
            autoAlpha: 1,
            color: item.accent ? (item.accentColor || "var(--accent-primary)") : (item.litColor || "var(--ink-primary)"),
            scale: item.accent ? 1.04 : 1.0,
            duration: 0.16,
            ease: "power2.out"
          },
          at
        );
      }
    },

    /**
     * Radar / concentric pulse wave
     */
    addRadarPulse(tl, waveSelector, startTime, repetitions = 3, cycleDuration = 1.2) {
      tl.fromTo(
        waveSelector,
        { scale: 0.6, autoAlpha: 0.8 },
        {
          scale: 2.2,
          autoAlpha: 0,
          duration: cycleDuration,
          repeat: repetitions - 1,
          ease: "power1.out",
          transformOrigin: "center center"
        },
        startTime
      );
    },

    /**
     * Card highlight pulse with optional icon jump
     */
    addCardHighlightPulse(tl, cardSelector, iconSelector, startTime, holdDuration = 1.2, borderColor, glowShadow) {
      tl.to(cardSelector, {
        scale: 1.03,
        borderColor: borderColor || "var(--accent-primary)",
        boxShadow: glowShadow || "var(--theme-glow, 0 20px 50px rgba(0, 0, 0, 0.2))",
        duration: 0.22,
        ease: "power2.out"
      }, startTime);

      if (iconSelector) {
        tl.to(iconSelector, {
          scale: 1.15,
          duration: 0.20,
          yoyo: true,
          repeat: 1,
          ease: "power2.inOut"
        }, startTime + 0.04);
      }

      if (holdDuration > 0) {
        tl.to(cardSelector, {
          scale: 1.0,
          borderColor: "var(--card-border)",
          boxShadow: "0 16px 40px rgba(0, 0, 0, 0.08)",
          duration: 0.24,
          ease: "power2.inOut"
        }, startTime + holdDuration);
      }
    },

    /**
     * Blinking cursor for typing text / terminals
     */
    addBlinkCursor(tl, selector, startTime, endTime, halfCycle = 0.35) {
      const span = Math.max(halfCycle, endTime - startTime);
      const reps = Math.max(1, Math.floor(span / halfCycle));
      tl.fromTo(
        selector,
        { autoAlpha: 1 },
        { autoAlpha: 0, duration: halfCycle, yoyo: true, repeat: reps, ease: "steps(1)" },
        startTime
      );
    }
  };

  global.HFMotion = HFMotion;
})(typeof window !== "undefined" ? window : globalThis);
