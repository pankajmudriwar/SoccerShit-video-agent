import React from "react";
import { Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { PALETTE, type SceneProps } from "../types";

export const PressEvidenceScene: React.FC<{ scene: SceneProps }> = ({ scene }) => {
  const localFrame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const globalFrame = scene.startFrame + localFrame;
  const mbs = scene.micro_beats;

  const sweepBeat = mbs[1] ?? mbs[0];
  const sweepProg = sweepBeat
    ? spring({
        frame: Math.max(0, globalFrame - sweepBeat.frame),
        fps,
        config: { damping: 20, stiffness: 130, mass: 0.9 },
      })
    : 1;

  const imgSrc = scene.captured_image_path
    ? staticFile(scene.captured_image_path)
    : scene.captured_image_uri || "";

  const isWebCapture = scene.evidence_mode === "web_capture" && Boolean(imgSrc);
  const pubName = (scene.publication_name || "VERIFIED BRIEF").toUpperCase();
  const quote = scene.quote_text || scene.headline;
  const highlight = (scene.highlight_phrase || "").trim();

  const renderHighlightedQuote = () => {
    if (!highlight) {
      return <span>{quote}</span>;
    }
    const idx = quote.toLowerCase().indexOf(highlight.toLowerCase());
    if (idx < 0) {
      return <span>{quote}</span>;
    }
    const before = quote.slice(0, idx);
    const match = quote.slice(idx, idx + highlight.length);
    const after = quote.slice(idx + highlight.length);
    const clipPct = Math.round(interpolate(sweepProg, [0, 1], [100, 0]));

    return (
      <span>
        {before}
        <span style={{ position: "relative", display: "inline", padding: "2px 6px" }}>
          <span
            style={{
              position: "absolute",
              inset: 0,
              backgroundColor: PALETTE.highlighter,
              borderRadius: 6,
              clipPath: `inset(0 ${clipPct}% 0 0)`,
              zIndex: 0,
            }}
          />
          <span style={{ position: "relative", zIndex: 1 }}>{match}</span>
        </span>
        {after}
      </span>
    );
  };

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        padding: "98px 110px 168px 110px",
        display: "flex",
        flexDirection: "column",
        justifyContent: "center",
        gap: 24,
      }}
    >
      <div style={{ fontSize: 48, fontWeight: 900, letterSpacing: "-0.03em", color: PALETTE.ink }}>
        {scene.headline}
      </div>

      {isWebCapture ? (
        <div
          style={{
            flex: 1,
            backgroundColor: PALETTE.card,
            border: `2px solid ${PALETTE.border}`,
            borderRadius: 26,
            overflow: "hidden",
            boxShadow: "0 14px 32px rgba(15, 23, 42, 0.10)",
            display: "flex",
            flexDirection: "column",
            position: "relative",
          }}
        >
          {/* Minimal 3D browser bar */}
          <div
            style={{
              height: 46,
              backgroundColor: "#F1F5F9",
              borderBottom: `1px solid ${PALETTE.border}`,
              padding: "0 20px",
              display: "flex",
              alignItems: "center",
              gap: 10,
            }}
          >
            <span style={{ width: 12, height: 12, borderRadius: 999, backgroundColor: "#EF4444" }} />
            <span style={{ width: 12, height: 12, borderRadius: 999, backgroundColor: "#F59E0B" }} />
            <span style={{ width: 12, height: 12, borderRadius: 999, backgroundColor: "#10B981" }} />
            <span
              style={{
                marginLeft: 16,
                fontSize: 16,
                fontWeight: 700,
                color: PALETTE.inkMuted,
              }}
            >
              {scene.source_url || pubName}
            </span>
          </div>

          <div style={{ position: "relative", flex: 1, overflow: "hidden" }}>
            <Img
              src={imgSrc}
              style={{
                width: "100%",
                height: "100%",
                objectFit: "cover",
                objectPosition: "top center",
              }}
            />
            {/* Light scrim rgba(15,23,42,0.10) */}
            <div
              style={{
                position: "absolute",
                inset: 0,
                backgroundColor: PALETTE.scrim,
                pointerEvents: "none",
              }}
            />
            {scene.focus_box && (
              <div
                style={{
                  position: "absolute",
                  left: `${scene.focus_box.x_pct}%`,
                  top: `${scene.focus_box.y_pct}%`,
                  width: `${scene.focus_box.w_pct}%`,
                  height: `${scene.focus_box.h_pct}%`,
                  border: `4px solid ${PALETTE.terracotta}`,
                  borderRadius: 14,
                  backgroundColor: "rgba(217, 93, 57, 0.08)",
                  clipPath: `inset(0 ${Math.round(interpolate(sweepProg, [0, 1], [100, 0]))}% 0 0)`,
                }}
              />
            )}
          </div>
        </div>
      ) : (
        <div
          style={{
            flex: 1,
            backgroundColor: PALETTE.card,
            border: `2px solid ${PALETTE.border}`,
            borderLeft: `10px solid ${PALETTE.terracotta}`,
            borderRadius: 28,
            padding: "56px 64px",
            boxShadow: "0 12px 28px rgba(15, 23, 42, 0.08)",
            display: "flex",
            flexDirection: "column",
            justifyContent: "space-between",
          }}
        >
          <div
            style={{
              display: "inline-flex",
              alignItems: "center",
              width: "fit-content",
              backgroundColor: "#FFF7ED",
              color: PALETTE.terracotta,
              border: `2px solid rgba(217, 93, 57, 0.35)`,
              padding: "8px 20px",
              borderRadius: 999,
              fontSize: 19,
              fontWeight: 900,
              letterSpacing: "0.08em",
            }}
          >
            {pubName}
          </div>

          <div
            style={{
              fontSize: 44,
              fontWeight: 800,
              lineHeight: 1.32,
              color: PALETTE.ink,
              letterSpacing: "-0.02em",
            }}
          >
            “{renderHighlightedQuote()}”
          </div>

          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              fontSize: 22,
              fontWeight: 700,
              color: PALETTE.inkMuted,
            }}
          >
            <span>{scene.callout_label || "DOCUMENTED EVIDENCE"}</span>
            <span style={{ color: PALETTE.indigo }}>VERIFIED SOURCE</span>
          </div>
        </div>
      )}
    </div>
  );
};
