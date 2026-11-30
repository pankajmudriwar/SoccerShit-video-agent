/**
 * Viral ReelShort Studio — Bespoke GSAP Motion Graphics Library (`engine/motion_lib.js`)
 * 
 * Rules:
 * - GPU-accelerated properties only: x, y, scale, rotation, clipPath, strokeDashoffset, autoAlpha.
 * - ZERO CSS layout thrashing (no animating top, left, width, height, blur).
 * - 6 distinct scene transitions with zero frame-bleed and clean separation gaps.
 */

(function (global) {
  const HFMotion = {
    /**
     * Continuous ambient grid / mesh drift across the full video duration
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
     * Subtle organic float for foreground hero cards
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
     * 6 DISTINCT SCENE TRANSITIONS (zero crossfade bleed)
     */
    addSceneTransition(tl, outSelector, inSelector, cutTime, type = "whip_slide", options = {}) {
      const gap = options.gap !== undefined ? options.gap : 0.04;
      const durOut = options.durOut || 0.24;
      const durIn = options.durIn || 0.28;

      const outEnd = cutTime - gap / 2;
      const outStart = outEnd - durOut;
      const inStart = outEnd + gap;

      switch (type) {
        case "whip_slide": {
          // Fast horizontal whip slide with elastic settle
          const dir = options.direction === "left" ? -1 : 1;
          tl.to(outSelector, {
            x: -280 * dir,
            autoAlpha: 0,
            duration: durOut,
            ease: "power3.in"
          }, outStart);

          tl.set(outSelector, { display: "none", zIndex: 10 }, outEnd);
          tl.set(inSelector, { display: "flex", zIndex: 20 }, inStart);

          tl.fromTo(inSelector,
            { x: 340 * dir, autoAlpha: 0 },
            { x: 0, autoAlpha: 1, duration: durIn, ease: "power3.out" },
            inStart
          );
          break;
        }

        case "clip_wipe": {
          // Sharp editorial clip-path reveal (inset box wipe)
          tl.to(outSelector, {
            clipPath: "inset(0% 0% 100% 0%)",
            autoAlpha: 0.2,
            duration: durOut,
            ease: "power2.in"
          }, outStart);

          tl.set(outSelector, { display: "none", zIndex: 10 }, outEnd);
          tl.set(inSelector, { display: "flex", zIndex: 20 }, inStart);

          tl.fromTo(inSelector,
            { clipPath: "inset(100% 0% 0% 0%)", autoAlpha: 1 },
            { clipPath: "inset(0% 0% 0% 0%)", autoAlpha: 1, duration: durIn, ease: "power2.out" },
            inStart
          );
          break;
        }

        case "zoom_portal": {
          // Smooth focal depth zoom-in with autoAlpha
          tl.to(outSelector, {
            scale: 1.15,
            autoAlpha: 0,
            duration: durOut,
            ease: "power2.in"
          }, outStart);

          tl.set(outSelector, { display: "none", zIndex: 10 }, outEnd);
          tl.set(inSelector, { display: "flex", zIndex: 20 }, inStart);

          tl.fromTo(inSelector,
            { scale: 0.88, autoAlpha: 0 },
            { scale: 1.0, autoAlpha: 1, duration: durIn, ease: "back.out(1.3)" },
            inStart
          );
          break;
        }

        case "card_toss": {
          // Physical card throw-off with rotation tilt and snap-in
          tl.to(outSelector, {
            y: -180,
            rotation: -5,
            autoAlpha: 0,
            duration: durOut,
            ease: "power2.in"
          }, outStart);

          tl.set(outSelector, { display: "none", zIndex: 10 }, outEnd);
          tl.set(inSelector, { display: "flex", zIndex: 20 }, inStart);

          tl.fromTo(inSelector,
            { y: 220, rotation: 4, autoAlpha: 0 },
            { y: 0, rotation: 0, autoAlpha: 1, duration: durIn, ease: "power3.out" },
            inStart
          );
          break;
        }

        case "split_curtain": {
          // Center split reveal
          tl.to(outSelector, {
            scaleY: 0.82,
            autoAlpha: 0,
            duration: durOut,
            ease: "power2.in"
          }, outStart);

          tl.set(outSelector, { display: "none", zIndex: 10 }, outEnd);
          tl.set(inSelector, { display: "flex", zIndex: 20 }, inStart);

          tl.fromTo(inSelector,
            { scaleY: 0.70, autoAlpha: 0 },
            { scaleY: 1.0, autoAlpha: 1, duration: durIn, ease: "power2.out" },
            inStart
          );
          break;
        }

        case "snap_pop":
        default: {
          // Direct punch scale pop synced to vocal word impact
          tl.to(outSelector, {
            scale: 0.94,
            autoAlpha: 0,
            duration: durOut,
            ease: "power3.in"
          }, outStart);

          tl.set(outSelector, { display: "none", zIndex: 10 }, outEnd);
          tl.set(inSelector, { display: "flex", zIndex: 20 }, inStart);

          tl.fromTo(inSelector,
            { scale: 1.08, autoAlpha: 0 },
            { scale: 1.0, autoAlpha: 1, duration: durIn, ease: "back.out(1.5)" },
            inStart
          );
          break;
        }
      }
    },

    /**
     * Stagger entrance for grouped nodes, cards, or list items
     */
    addStaggerEntrance(tl, selector, startTime, stagger = 0.10, fromY = 32, dur = 0.36) {
      tl.fromTo(
        selector,
        { y: fromY, autoAlpha: 0, scale: 0.94 },
        { y: 0, autoAlpha: 1, scale: 1.0, duration: dur, stagger: stagger, ease: "power3.out" },
        startTime
      );
    },

    /**
     * Animated SVG line/stroke draw
     */
    addDrawSVGLine(tl, pathSelector, startTime, duration = 1.2, ease = "power2.out") {
      tl.fromTo(
        pathSelector,
        { strokeDashoffset: 1000, strokeDasharray: 1000 },
        { strokeDashoffset: 0, duration: duration, ease: ease },
        startTime
      );
    },

    /**
     * Smooth animated numeric counter
     */
    addNumericCounter(tl, elementId, startTime, duration, fromVal, toVal, formatter, ease = "power2.out") {
      const proxy = { val: fromVal };
      tl.to(
        proxy,
        {
          val: toVal,
          duration: duration,
          ease: ease,
          onUpdate: function () {
            const el = document.getElementById(elementId);
            if (el) el.textContent = formatter ? formatter(proxy.val) : Math.round(proxy.val).toString();
          }
        },
        startTime
      );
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
