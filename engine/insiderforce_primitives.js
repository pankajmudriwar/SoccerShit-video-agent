/**
 * Atomic InsiderForce Motion Primitives (`engine/insiderforce_primitives.js`).
 * 100% deterministic GSAP timeline (`tl`) primitives for frame-by-frame Playwright seeking.
 * Exposed on `window.IFPrimitives`.
 */
(function (global) {
  "use strict";

  function _resolveEls(sel) {
    if (!sel) return [];
    if (typeof sel === "string") return Array.from(document.querySelectorAll(sel));
    if (sel instanceof Element) return [sel];
    if (Array.isArray(sel)) return sel.flatMap(_resolveEls);
    return [];
  }

  function _resolveOne(sel) {
    if (!sel) return null;
    if (typeof sel === "string") return document.querySelector(sel);
    if (sel instanceof Element) return sel;
    return null;
  }

  const IFPrimitives = {
    /**
     * 1. CSS 3D Isometric Layer Stack (3-6 plates with extruded bevel & active plate lift).
     */
    isoStack(tl, containerSel, layers, startSec, opts = {}) {
      const container = _resolveOne(containerSel);
      if (!container || !tl) return;
      const st = Math.max(0, Number(startSec) || 0);
      const list = Array.isArray(layers) && layers.length ? layers.slice(0, 6) : ["Layer 1", "Layer 2", "Layer 3"];
      const activeIdx = typeof opts.activeIndex === "number" ? opts.activeIndex : list.length - 1;
      const accent = opts.accent || "#4F46E5";

      container.innerHTML = "";
      container.style.position = container.style.position || "relative";
      container.style.display = "flex";
      container.style.alignItems = "center";
      container.style.justifyContent = "center";
      container.style.minHeight = opts.minHeight || "420px";

      const stackWrap = document.createElement("div");
      stackWrap.style.cssText = "position:relative;width:420px;height:360px;transform-style:preserve-3d;";
      container.appendChild(stackWrap);

      const plateEls = [];
      const calloutEls = [];
      const spacing = Math.min(58, Math.floor(240 / Math.max(1, list.length - 1)));

      list.forEach((item, i) => {
        const obj = typeof item === "string" ? { label: item } : (item || { label: `Layer ${i + 1}` });
        const isActive = i === activeIdx;
        const baseY = (list.length - 1 - i) * spacing;
        const plateColor = isActive ? accent : "#FFFFFF";
        const borderColor = isActive ? accent : "rgba(15, 23, 42, 0.14)";
        const bevelColor = isActive ? "#4338CA" : "#CBD5E1";

        const plate = document.createElement("div");
        plate.className = "if-iso-plate";
        plate.style.cssText = (
          `position:absolute;left:50%;top:${baseY}px;width:240px;height:240px;margin-left:-120px;` +
          `border-radius:28px;background:${plateColor};border:2px solid ${borderColor};` +
          `transform:perspective(1200px) rotateX(56deg) rotateZ(-45deg);` +
          `box-shadow:-6px 6px 0 ${bevelColor},-12px 12px 0 rgba(15,23,42,0.08),0 22px 44px rgba(15,23,42,0.12);` +
          `z-index:${i + 2};opacity:0;`
        );
        stackWrap.appendChild(plate);
        plateEls.push({ plate, baseY, isActive });

        const callout = document.createElement("div");
        callout.className = "if-iso-callout";
        callout.style.cssText = (
          `position:absolute;left:${i % 2 === 0 ? "460px" : "-150px"};top:${baseY + 70}px;` +
          `padding:10px 18px;border-radius:14px;background:${isActive ? accent : "#FFFFFF"};` +
          `color:${isActive ? "#FFFFFF" : "#0F172A"};font-weight:800;font-size:22px;` +
          `border:1px solid rgba(15,23,42,0.10);box-shadow:0 12px 28px rgba(15,23,42,0.08);` +
          `white-space:nowrap;z-index:${i + 10};opacity:0;`
        );
        callout.textContent = String(obj.label || `Layer ${i + 1}`).slice(0, 32);
        stackWrap.appendChild(callout);
        calloutEls.push({ callout, isActive });
      });

      plateEls.forEach(({ plate, baseY }, i) => {
        tl.fromTo(
          plate,
          { opacity: 0, top: baseY - 48 },
          { opacity: 1, top: baseY, duration: 0.36, ease: "back.out(1.25)" },
          st + i * 0.10
        );
      });
      calloutEls.forEach(({ callout }, i) => {
        tl.fromTo(
          callout,
          { opacity: 0, y: 14, scale: 0.9 },
          { opacity: 1, y: 0, scale: 1, duration: 0.30, ease: "power3.out" },
          st + 0.14 + i * 0.10
        );
      });

      const liftT = st + Math.max(0.55, list.length * 0.12 + 0.35);
      plateEls.forEach(({ plate, baseY, isActive }) => {
        if (isActive) {
          tl.to(
            plate,
            { top: baseY - 26, boxShadow: `-8px 8px 0 #4338CA, 0 28px 60px ${accent}55`, duration: 0.45, ease: "power2.out" },
            liftT
          );
        } else {
          tl.to(plate, { opacity: 0.58, duration: 0.40, ease: "power2.out" }, liftT);
        }
      });
    },

    /**
     * 2. Dashed SVG Data-Flow & Trim Paths (deterministic getPointAtLength packet motion).
     */
    flowPath(tl, svgSel, pathSel, dotSel, startSec, duration = 1.6, opts = {}) {
      const pathEl = _resolveOne(pathSel);
      const dotEl = _resolveOne(dotSel);
      if (!pathEl || !tl) return;
      const st = Math.max(0, Number(startSec) || 0);
      const dur = Math.max(0.25, Number(duration) || 1.6);
      const len = typeof pathEl.getTotalLength === "function" ? pathEl.getTotalLength() : 200;

      pathEl.style.strokeDasharray = `${len}`;
      pathEl.style.strokeDashoffset = `${len}`;

      tl.to(
        pathEl,
        { strokeDashoffset: 0, duration: Math.min(dur * 0.65, 0.9), ease: "power2.out" },
        st
      );

      if (dotEl) {
        const blockAt = typeof opts.blockAt === "number" ? opts.blockAt : null;
        const proxy = { p: 0 };
        const updateDot = () => {
          if (typeof pathEl.getPointAtLength !== "function") return;
          const pt = pathEl.getPointAtLength(Math.max(0, Math.min(1, proxy.p)) * len);
          if (dotEl.tagName.toLowerCase() === "circle" || dotEl.tagName.toLowerCase() === "ellipse") {
            dotEl.setAttribute("cx", pt.x.toFixed(1));
            dotEl.setAttribute("cy", pt.y.toFixed(1));
          } else {
            dotEl.style.transform = `translate(${pt.x.toFixed(1)}px, ${pt.y.toFixed(1)}px)`;
          }
        };
        updateDot();

        if (blockAt !== null && blockAt > 0 && blockAt < 1) {
          const hitDur = dur * 0.55;
          tl.to(proxy, { p: blockAt, duration: hitDur, ease: "power2.in", onUpdate: updateDot }, st + 0.1);
          tl.to(dotEl, { fill: "#DC2626", duration: 0.08 }, st + 0.1 + hitDur);
          tl.to(proxy, { p: Math.max(0, blockAt - 0.10), duration: 0.18, ease: "power2.out", onUpdate: updateDot }, st + 0.1 + hitDur);
          tl.to(dotEl, { opacity: 0, duration: 0.20 }, st + 0.1 + hitDur + 0.16);
        } else {
          tl.fromTo(dotEl, { opacity: 0 }, { opacity: 1, duration: 0.12 }, st + 0.06);
          tl.to(proxy, { p: 1, duration: dur, ease: opts.ease || "power1.inOut", onUpdate: updateDot }, st + 0.08);
        }
      }

      if (opts.flywheelRingSel) {
        const ring = _resolveOne(opts.flywheelRingSel);
        if (ring) {
          tl.to(ring, { rotation: 360, duration: dur, ease: "none", transformOrigin: "center center" }, st);
        }
      }
    },

    /**
     * 3. Rolling Stat Odometer (tabular numeric proxy tween).
     */
    odometer(tl, elSel, cfg = {}, startSec = 0, duration = 1.2) {
      const el = _resolveOne(elSel);
      if (!el || !tl) return;
      const st = Math.max(0, Number(startSec) || 0);
      const dur = Math.max(0.2, Number(duration) || 1.2);
      const fromVal = Number(cfg.from ?? 0);
      const toVal = Number(cfg.to ?? 100);
      const prefix = String(cfg.prefix || "");
      const suffix = String(cfg.suffix || "");
      const decimals = Number(cfg.decimals ?? 0);
      const useFormat = cfg.format !== false;

      el.style.fontVariantNumeric = "tabular-nums";
      const renderVal = (v) => {
        const numStr = useFormat
          ? Number(v).toLocaleString("en-US", { minimumFractionDigits: decimals, maximumFractionDigits: decimals })
          : Number(v).toFixed(decimals);
        el.textContent = `${prefix}${numStr}${suffix}`;
      };

      const proxy = { val: fromVal };
      renderVal(fromVal);

      tl.to(
        proxy,
        {
          val: toVal,
          duration: dur,
          ease: "power2.out",
          onUpdate: () => renderVal(proxy.val),
        },
        st
      );
      tl.fromTo(
        el,
        { scale: 1 },
        { scale: 1.08, duration: 0.14, yoyo: true, repeat: 1, ease: "power2.out" },
        st + dur
      );
    },

    /**
     * 4. Word-Synced Squircle Pop-Ins at exact Whisper timestamps.
     */
    syllablePop(tl, selectors, timestamps, opts = {}) {
      if (!tl) return;
      const els = _resolveEls(selectors);
      const ts = Array.isArray(timestamps) ? timestamps : [];
      const dur = Number(opts.duration || 0.38);
      els.forEach((el, idx) => {
        const t = Math.max(0, Number(ts[idx] ?? (Number(opts.baseStart || 0) + idx * 0.22)));
        tl.fromTo(
          el,
          { scale: 0.55, opacity: 0, y: 20 },
          { scale: 1, opacity: 1, y: 0, duration: dur, ease: "back.out(1.45)" },
          t
        );
      });
    },

    /**
     * 5. Directional Motion-Blur Whip-Pan & Zoom (returns filter to "none" cleanly).
     */
    cameraPan(tl, trackSel, cfg = {}, startSec = 0, duration = 0.28) {
      const el = _resolveOne(trackSel);
      if (!el || !tl) return;
      const st = Math.max(0, Number(startSec) || 0);
      const dur = Math.max(0.18, Number(duration) || 0.28);
      const blurPx = Number(cfg.blurPx ?? 8);

      const fromVars = {};
      const toVars = { duration: dur, ease: "power3.inOut" };
      if (cfg.fromX !== undefined) fromVars.x = cfg.fromX;
      if (cfg.toX !== undefined) toVars.x = cfg.toX;
      if (cfg.fromY !== undefined) fromVars.y = cfg.fromY;
      if (cfg.toY !== undefined) toVars.y = cfg.toY;
      if (cfg.fromScale !== undefined) fromVars.scale = cfg.fromScale;
      if (cfg.toScale !== undefined) toVars.scale = cfg.toScale;

      if (Object.keys(fromVars).length) {
        tl.fromTo(el, fromVars, toVars, st);
      } else {
        tl.to(el, toVars, st);
      }

      if (blurPx > 0) {
        const half = Number((dur * 0.45).toFixed(3));
        tl.to(el, { filter: `blur(${blurPx}px)`, duration: half, ease: "power1.in" }, st);
        tl.to(el, { filter: "none", duration: dur - half, ease: "power1.out" }, st + half);
      }
    },

    /**
     * 6. Directional Clip-Path Reveal + Animated Strikethrough.
     */
    maskReveal(tl, elSel, direction = "left", startSec = 0, duration = 0.45) {
      const el = _resolveOne(elSel);
      if (!el || !tl) return;
      const st = Math.max(0, Number(startSec) || 0);
      const dur = Math.max(0.15, Number(duration) || 0.45);
      const startInset = {
        left: "inset(0 100% 0 0)",
        right: "inset(0 0 0 100%)",
        top: "inset(0 0 100% 0)",
        bottom: "inset(100% 0 0 0)",
        strikethrough: "inset(0 100% 0 0)",
      }[direction] || "inset(0 100% 0 0)";

      tl.fromTo(
        el,
        { clipPath: startInset, opacity: 1 },
        { clipPath: "inset(0 0% 0 0)", opacity: 1, duration: dur, ease: "power3.out" },
        st
      );
    },

    /**
     * 7. Shallow-vs-Deep Comparison Bars.
     */
    depthBars(tl, containerSel, bars, startSec = 0, duration = 0.9) {
      const container = _resolveOne(containerSel);
      if (!container || !tl) return;
      const st = Math.max(0, Number(startSec) || 0);
      const dur = Math.max(0.25, Number(duration) || 0.9);
      const list = Array.isArray(bars) ? bars : [];

      container.innerHTML = "";
      container.style.display = "flex";
      container.style.flexDirection = "column";
      container.style.gap = "16px";
      container.style.width = "100%";

      list.forEach((b, i) => {
        const row = document.createElement("div");
        row.style.cssText = "display:flex;flex-direction:column;gap:8px;width:100%;";

        const head = document.createElement("div");
        head.style.cssText = "display:flex;justify-content:space-between;align-items:center;font-weight:800;font-size:24px;color:#0F172A;";
        head.innerHTML = `<span>${String(b.label || "")}</span><span style="color:${b.highlight ? (b.color || "#4F46E5") : "#475569"};">${String(b.valueLabel || "")}</span>`;

        const track = document.createElement("div");
        track.style.cssText = "width:100%;height:34px;border-radius:999px;background:#E2E8F0;overflow:hidden;";

        const fill = document.createElement("div");
        const fillCol = b.highlight ? (b.color || "#4F46E5") : "#94A3B8";
        const pct = Math.max(4, Math.min(100, Number(b.percent ?? 20)));
        fill.style.cssText = `width:0%;height:100%;border-radius:999px;background:${fillCol};${b.highlight ? `box-shadow:0 0 24px ${fillCol}66;` : ""}`;

        track.appendChild(fill);
        row.appendChild(head);
        row.appendChild(track);
        container.appendChild(row);

        tl.to(fill, { width: `${pct}%`, duration: dur, ease: "power3.out" }, st + i * 0.12);
      });
    },
  };

  global.IFPrimitives = IFPrimitives;
})(window);
