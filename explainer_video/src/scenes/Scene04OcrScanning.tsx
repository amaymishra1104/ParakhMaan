import React from "react";
import { AbsoluteFill, Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { GlassCard, SectionHeader } from "../components/GlassCard";
import { ScreenshotFrame } from "../components/ScreenshotFrame";
import { THEME } from "../theme";

const DETECTED_BOXES = [
  { label: "NET QTY: 200 g", x: "53%", y: "58%", w: "9%", h: "18%", delay: 115 },
  { label: "MFR: PARAG MILK FOODS LTD.", x: "29%", y: "67%", w: "14%", h: "23%", delay: 145 },
  { label: "CARE: 1800 1033 611", x: "45%", y: "34%", w: "9%", h: "13%", delay: 175 },
  { label: "MRP: ₹ 155.00 (Dot-Matrix)", x: "66%", y: "41%", w: "12%", h: "18%", delay: 205 },
];

export const Scene04OcrScanning: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  // Smooth orientation rotation (-90 -> 0 deg feel via image tilt -> upright)
  const rotDeg = interpolate(frame, [15, 78], [-18, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  // Laser scanline sweeping top -> bottom repeatedly across 90..260
  const scanPct = interpolate((frame - 80) % 110, [0, 110], [6, 94], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const showLaser = frame >= 80 && frame <= 360;

  const blurryInset = spring({
    frame: Math.max(0, frame - 290),
    fps,
    config: { damping: 14, stiffness: 105 },
  });

  return (
    <AbsoluteFill style={{ padding: "86px 72px 54px" }}>
      <SectionHeader
        kicker="Orientation, RapidOCR & Safety Guardrails"
        title="Animated Text Detection with Zero Hallucinated Outputs"
        subtitle="Every extracted declaration carries an explicit verification warning; blurry or blank uploads suppress OCR."
      />

      <div
        style={{
          marginTop: 34,
          display: "grid",
          gridTemplateColumns: "0.95fr 1.05fr",
          gap: 44,
          alignItems: "start",
        }}
      >
        {/* Left: Animated Pack Rotation + Laser OCR Boxes */}
        <GlassCard accent="emerald" style={{ padding: 22, position: "relative" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14 }}>
            <span style={{ fontSize: 16, fontWeight: 700, color: THEME.emeraldBright }}>
              {frame < 78 ? "Auto-Detecting Orientation..." : "Orientation Corrected • RapidOCR ONNX Scan"}
            </span>
            <span
              style={{
                fontFamily: THEME.fontMono,
                fontSize: 13,
                padding: "4px 10px",
                borderRadius: 6,
                backgroundColor: "rgba(245, 158, 11, 0.18)",
                color: THEME.amber,
                border: `1px solid ${THEME.amber}66`,
              }}
            >
              AI-extracted: verify against the pack
            </span>
          </div>

          <div
            style={{
              position: "relative",
              height: 520,
              borderRadius: 14,
              overflow: "hidden",
              backgroundColor: "#060D1A",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
            }}
          >
            <div
              style={{
                position: "relative",
                width: "82%",
                height: "92%",
                transform: `rotate(${rotDeg}deg)`,
                borderRadius: 12,
                overflow: "hidden",
                boxShadow: THEME.shadowHeavy,
              }}
            >
              <Img
                src={staticFile("assets/pack_back_5415.jpg")}
                style={{ width: "100%", height: "100%", objectFit: "cover" }}
              />

              {/* Laser Sweep Line */}
              {showLaser && (
                <div
                  style={{
                    position: "absolute",
                    left: 0,
                    right: 0,
                    top: `${scanPct}%`,
                    height: 4,
                    background: `linear-gradient(90deg, transparent, ${THEME.amber}, ${THEME.warmWhite}, ${THEME.amber}, transparent)`,
                    boxShadow: `0 0 22px ${THEME.amber}, 0 0 42px ${THEME.emeraldBright}`,
                  }}
                />
              )}

              {/* OCR Detected Bounding Boxes */}
              {DETECTED_BOXES.map((b) => {
                const p = spring({ frame: Math.max(0, frame - b.delay), fps, config: { damping: 14 } });
                return (
                  <div
                    key={b.label}
                    style={{
                      position: "absolute",
                      left: b.x,
                      top: b.y,
                      width: b.w,
                      height: b.h,
                      border: `2.5px solid ${THEME.emeraldBright}`,
                      backgroundColor: "rgba(16, 185, 129, 0.18)",
                      borderRadius: 6,
                      opacity: p,
                      transform: `scale(${interpolate(p, [0, 1], [1.15, 1])})`,
                    }}
                  >
                    <div
                      style={{
                        position: "absolute",
                        top: -22,
                        left: 0,
                        padding: "2px 7px",
                        borderRadius: 4,
                        backgroundColor: THEME.forestDark,
                        border: `1px solid ${THEME.emeraldBright}`,
                        color: THEME.warmWhite,
                        fontSize: 10.5,
                        fontWeight: 700,
                        whiteSpace: "nowrap",
                      }}
                    >
                      {b.label}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </GlassCard>

        {/* Right: Actual Inspection UI + Blurry Guardrail Inset */}
        <div style={{ position: "relative", display: "flex", flexDirection: "column", gap: 22 }}>
          <ScreenshotFrame
            src="assets/shot_02_scan_5645_review.png"
            label="Actual App Screen — Extracted Legal Declarations & Decision Support Notice"
            width={820}
            delay={35}
            accentColor={THEME.amber}
          />

          {/* Guardrail Overlay Card appearing later in scene */}
          <div
            style={{
              opacity: blurryInset,
              transform: `translateY(${interpolate(blurryInset, [0, 1], [32, 0])}px)`,
              display: "flex",
              gap: 20,
              alignItems: "center",
              padding: "16px 20px",
              borderRadius: 16,
              backgroundColor: "rgba(18, 35, 66, 0.94)",
              border: `1.5px solid ${THEME.amber}`,
              boxShadow: THEME.shadowHeavy,
            }}
          >
            <Img
              src={staticFile("assets/shot_04_blurry_retake.png")}
              style={{
                width: 290,
                borderRadius: 10,
                border: `1px solid ${THEME.borderSubtle}`,
              }}
            />
            <div>
              <div style={{ fontSize: 13, fontWeight: 800, color: THEME.amber, letterSpacing: "0.08em" }}>
                OPTICAL QUALITY GATE GUARDRAIL
              </div>
              <div style={{ marginTop: 6, fontSize: 20, fontWeight: 800, color: THEME.warmWhite }}>
                RETAKE PHOTO WARNING
              </div>
              <div style={{ marginTop: 6, fontSize: 15, color: THEME.offWhite, lineHeight: 1.4 }}>
                Sharpness 2.2 &lt; 65.0 threshold or blank frame suppresses OCR completely so zero declarations are fabricated.
              </div>
            </div>
          </div>
        </div>
      </div>
    </AbsoluteFill>
  );
};
