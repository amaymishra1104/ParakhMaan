import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame } from "remotion";
import { THEME } from "../theme";

interface CinematicStageProps {
  children: React.ReactNode;
  chapterIndex: number;
  chapterTitle: string;
  accentMode?: "navy" | "forest" | "amber" | "defect";
  showChrome?: boolean;
  globalFrame: number;
  totalFrames: number;
}

export const CinematicStage: React.FC<CinematicStageProps> = ({
  children,
  chapterIndex,
  chapterTitle,
  accentMode = "navy",
  showChrome = true,
  globalFrame,
  totalFrames,
}) => {
  const frame = useCurrentFrame();

  // Subtle breathing parallax light blobs
  const driftX = Math.sin(globalFrame / 90) * 60;
  const driftY = Math.cos(globalFrame / 110) * 35;

  const primarySpot =
    accentMode === "defect"
      ? "rgba(249, 115, 22, 0.16)"
      : accentMode === "forest"
      ? "rgba(16, 185, 129, 0.18)"
      : "rgba(19, 78, 58, 0.28)";

  const secondarySpot =
    accentMode === "amber" || accentMode === "defect"
      ? "rgba(245, 158, 11, 0.14)"
      : "rgba(245, 158, 11, 0.09)";

  const progress = Math.min(1, Math.max(0, globalFrame / Math.max(1, totalFrames - 1)));
  const fadeIn = interpolate(frame, [0, 12], [0, 1], { extrapolateRight: "clamp" });

  return (
    <AbsoluteFill
      style={{
        backgroundColor: THEME.navyDeep,
        backgroundImage: `radial-gradient(ellipse 85% 75% at 50% 42%, ${THEME.navyBase} 0%, ${THEME.navyDeep} 100%)`,
        fontFamily: THEME.fontSans,
        color: THEME.warmWhite,
        overflow: "hidden",
      }}
    >
      {/* Atmospheric Volumetric Spotlights */}
      <div
        style={{
          position: "absolute",
          width: 1100,
          height: 1100,
          left: -200 + driftX,
          top: -280 + driftY,
          borderRadius: "50%",
          background: `radial-gradient(circle, ${primarySpot} 0%, transparent 70%)`,
          filter: "blur(40px)",
          pointerEvents: "none",
        }}
      />
      <div
        style={{
          position: "absolute",
          width: 900,
          height: 900,
          right: -180 - driftX * 0.7,
          bottom: -260 - driftY * 0.7,
          borderRadius: "50%",
          background: `radial-gradient(circle, ${secondarySpot} 0%, transparent 72%)`,
          filter: "blur(45px)",
          pointerEvents: "none",
        }}
      />

      {/* Precision Blueprint Grid */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          backgroundImage: `
            linear-gradient(to right, rgba(250, 248, 245, 0.025) 1px, transparent 1px),
            linear-gradient(to bottom, rgba(250, 248, 245, 0.025) 1px, transparent 1px)
          `,
          backgroundSize: "64px 64px",
          maskImage: "radial-gradient(circle at center, black 45%, transparent 95%)",
          pointerEvents: "none",
        }}
      />

      {/* Scene Content */}
      <AbsoluteFill style={{ opacity: fadeIn }}>{children}</AbsoluteFill>

      {/* Top Subtle Brand Chrome */}
      {showChrome && (
        <div
          style={{
            position: "absolute",
            top: 28,
            left: 56,
            right: 56,
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            pointerEvents: "none",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
            <div
              style={{
                width: 10,
                height: 10,
                borderRadius: "50%",
                backgroundColor: THEME.amber,
                boxShadow: `0 0 12px ${THEME.amber}`,
              }}
            />
            <span
              style={{
                fontSize: 16,
                fontWeight: 700,
                letterSpacing: "0.08em",
                textTransform: "uppercase",
                color: THEME.offWhite,
              }}
            >
              ParakhMaan <span style={{ color: THEME.amber }}>परखमान</span>
            </span>
            <span style={{ color: "rgba(250,248,245,0.28)" }}>|</span>
            <span
              style={{
                fontSize: 14,
                fontWeight: 600,
                letterSpacing: "0.06em",
                color: THEME.emeraldBright,
                textTransform: "uppercase",
              }}
            >
              0{chapterIndex} • {chapterTitle}
            </span>
          </div>

          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: 12,
              padding: "7px 16px",
              borderRadius: 999,
              background: "rgba(12, 24, 46, 0.72)",
              border: `1px solid ${THEME.borderSubtle}`,
              fontSize: 13,
              fontWeight: 600,
              color: THEME.offWhite,
            }}
          >
            <span style={{ color: THEME.amber }}>SIH 2026 • SIH26034</span>
            <span style={{ color: "rgba(250,248,245,0.3)" }}>•</span>
            <span>Team Code Blood (Group 2)</span>
          </div>
        </div>
      )}

      {/* Subtle Bottom Progress Line */}
      {showChrome && (
        <div
          style={{
            position: "absolute",
            left: 56,
            right: 56,
            bottom: 22,
            height: 3,
            backgroundColor: "rgba(250, 248, 245, 0.10)",
            borderRadius: 999,
            overflow: "hidden",
          }}
        >
          <div
            style={{
              width: `${progress * 100}%`,
              height: "100%",
              background: `linear-gradient(90deg, ${THEME.emeraldGlow}, ${THEME.amber})`,
              boxShadow: `0 0 12px ${THEME.amber}`,
            }}
          />
        </div>
      )}
    </AbsoluteFill>
  );
};

