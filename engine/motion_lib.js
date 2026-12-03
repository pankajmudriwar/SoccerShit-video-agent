/**
 * Viral ReelShort Studio — Top-1% Retention GSAP Motion Library (`engine/motion_lib.js`)
 *
 * Rules:
 * - GPU-accelerated properties only: x, y, scale, rotation, clipPath, strokeDashoffset, autoAlpha.
 * - ZERO blank gap frames between scenes (seamless 0.18s-0.22s overlapping cut transitions).
 * - Continuous camera drift (`addCameraPush`) so no frame ever looks frozen.
 */

(function (global) {
  const HFMotion = {
    /**
     * Continuous subtle ambient background / grid drift
     */
    addAmbientGridDrift(tl, selector, totalDuration, gridPeriod = 96, cycleDuration = 5.2) {
      const reps = Math.max(1, Math.ceil(totalDuration / cycleDuration));
      tl.fromTo(
        selector,
        { x: 0, y: 0 },
        { x: gridPeriod, y: gridPeriod, duration: cycleDuration, ease: "none", repeat: reps },
        0
      );
    },

    /**
     * Continuous slow camera push across an active scene so no frame looks static
     */
    addCameraPush(tl, selector, startTime, endTime, endScale = 1.045) {
      const span = Math.max(0.8, endTime - startTime);
      tl.fromTo(
        selector,
        { scale: 1.0, transformOrigin: "50% 48%" },
        { scale: endScale, duration: span, ease: "none", transformOrigin: "50% 48%" },
        startTime
      );
    },

    /**
     * Subtle organic float for foreground hero visual props
     */
    addHeroFloat(tl, selector, startTime, endTime, amplitude = 8, cycleDuration = 2.6) {
      const span = Math.max(cycleDuration, endTime - startTime);
      const passes = Math.max(1, Math.floor(span / cycleDuration));
      const reps = Math.max(0, passes - 1);
      tl.fromTo(
        selector,
        { y: 0 },
        { y: amplitude, duration: cycleDuration, yoyo: true, repeat: reps, ease: "sine.inOut" },
        startTime
      );
    },

    /**
     * 6 DISTINCT ZERO-GAP SCENE TRANSITIONS (never flashes blank frame)
     * Incoming scene mounts slightly BEFORE outgoing finishes (higher zIndex), eliminating 00:24/00:32 dead screens.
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
    addDrawSVGLine(tl, pathSelector, startTime, duration = 1.1, ease = "power2.out") {
      let pathLen = 1200;
      try {
        const el = typeof document !== "undefined" ? document.querySelector(pathSelector) : null;
        if (el && typeof el.getTotalLength === "function") {
          pathLen = Math.max(200, Math.ceil(el.getTotalLength()) + 20);
        }
      } catch {
        pathLen = 1200;
      }
      tl.fromTo(
        pathSelector,
        { strokeDashoffset: pathLen, strokeDasharray: pathLen },
        { strokeDashoffset: 0, duration: duration, ease: ease },
        startTime
      );
    },

    /**
     * Smooth animated numeric counter (tolerant of id/selector, prefix strings, or missing timeline)
     */
    addNumericCounter(tl, elementId, startTime, duration, fromVal, toVal, formatter, ease = "power2.out") {
      const resolveEl = (target) => {
        if (!target || typeof document === "undefined") return null;
        if (typeof target !== "string") return target;
        const cleanId = target.startsWith("#") ? target.slice(1) : target;
        return document.getElementById(cleanId) || document.querySelector(target);
      };
      const formatValue = (v, fmt) => {
        if (typeof fmt === "function") return fmt(v);
        if (typeof fmt === "string") {
          const rendered = Number.isInteger(toVal) ? Math.round(v).toLocaleString() : Number(v).toFixed(2);
          return `${fmt}${rendered}`;
        }
        return Number.isInteger(toVal) ? Math.round(v).toString() : Number(v).toFixed(2);
      };

      // Guard: if Gemini invoked addNumericCounter without passing `tl` (e.g. inside `.add(() => ...)`),
      // shift args gracefully and update DOM without throwing TypeError: tl.to is not a function.
      if (!tl || typeof tl.to !== "function") {
        const target = typeof tl === "string" ? tl : elementId;
        const endVal = typeof duration === "number" ? duration : (typeof startTime === "number" ? startTime : null);
        const fmt = typeof toVal === "string" || typeof toVal === "function" ? toVal : formatter;
        const el = resolveEl(target);
        if (el && typeof endVal === "number" && Number.isFinite(endVal)) {
          if (typeof fmt === "function") el.textContent = fmt(endVal);
          else if (typeof fmt === "string") el.textContent = `${fmt}${Number.isInteger(endVal) ? Math.round(endVal).toLocaleString() : Number(endVal).toFixed(2)}`;
        }
        return;
      }

      const startNum = Number.isFinite(Number(fromVal)) ? Number(fromVal) : 0;
      const endNum = Number.isFinite(Number(toVal)) ? Number(toVal) : 0;
      const dur = Number.isFinite(Number(duration)) ? Number(duration) : 0.8;
      const at = Number.isFinite(Number(startTime)) ? Number(startTime) : 0;
      const proxy = { val: startNum };
      tl.to(
        proxy,
        {
          val: endNum,
          duration: dur,
          ease: ease,
          onUpdate: function () {
            const el = resolveEl(elementId);
            if (el) el.textContent = formatValue(proxy.val, formatter);
          }
        },
        at
      );
    },

    /**
     * Word-by-word spotlight illumination for `cinematic_quote_spotlight`
     */
    addWordSpotlight(tl, selectorPrefix, wordSchedules) {
      if (!Array.isArray(wordSchedules)) return;
      for (let i = 0; i < wordSchedules.length; i++) {
        const item = wordSchedules[i];
        tl.to(
          `${selectorPrefix}-${i}`,
          { autoAlpha: 1, color: item.accent ? "var(--accent-primary)" : "var(--ink-primary)", scale: 1.03, duration: 0.14, ease: "power2.out" },
          item.time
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
