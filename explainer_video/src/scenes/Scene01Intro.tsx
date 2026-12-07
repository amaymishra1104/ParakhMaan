import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { ParakhMaanLogo } from "../components/ParakhMaanLogo";
import { THEME } from "../theme";

export const Scene01Intro: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const titleSpring = spring({ frame: Math.max(0, frame - 18), fps, config: { damping: 14, stiffness: 100 } });
  const subSpring = spring({ frame: Math.max(0, frame - 34), fps, config: { damping: 15, stiffness: 95 } });
  const metaSpring = spring({ frame: Math.max(0, frame - 52), fps, config: { damping: 16, stiffness: 95 } });
  const tagLineOpacity = interpolate(frame, [70, 95], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const glowPulse = 0.8 + 0.2 * Math.sin(frame / 18);

  return (
    <AbsoluteFill
      style={{
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        padding: "0 120px",
      }}
    >
      {/* Top SIH Pill */}
      <div
        style={{
          opacity: subSpring,
          transform: `translateY(${interpolate(subSpring, [0, 1], [-18, 0])}px)`,
          padding: "10px 24px",
          borderRadius: 999,
          backgroundColor: "rgba(19, 78, 58, 0.55)",
          border: `1px solid ${THEME.emeraldGlow}88`,
          color: THEME.emeraldBright,
          fontSize: 17,
          fontWeight: 700,
          letterSpacing: "0.14em",
          textTransform: "uppercase",
          marginBottom: 32,
          boxShadow: "0 8px 24px rgba(16,185,129,0.22)",
        }}
      >
        Smart India Hackathon 2026 • Problem Statement SIH26034
      </div>

      {/* Shield Logo Reveal */}
      <div style={{ marginBottom: 24 }}>
        <ParakhMaanLogo scale={1.18} startFrame={4} />
      </div>

      {/* Main Title */}
      <div
        style={{
          opacity: titleSpring,
          transform: `translateY(${interpolate(titleSpring, [0, 1], [28, 0])}px)`,
          display: "flex",
          alignItems: "baseline",
          gap: 22,
        }}
      >
        <span
          style={{
            fontSize: 92,
            fontWeight: 900,
            letterSpacing: "-0.03em",
            color: THEME.warmWhite,
            textShadow: "0 14px 40px rgba(0,0,0,0.65)",
          }}
        >
          ParakhMaan
        </span>
        <span
          style={{
            fontSize: 64,
            fontWeight: 800,
            color: THEME.amber,
            textShadow: `0 0 28px rgba(245,158,11,${0.35 * glowPulse})`,
          }}
        >
          परखमान
        </span>
      </div>

      {/* Subtitle */}
      <div
        style={{
          opacity: subSpring,
          marginTop: 14,
          fontSize: 28,
          fontWeight: 500,
          color: THEME.offWhite,
          textAlign: "center",
          maxWidth: 980,
          lineHeight: 1.4,
        }}
      >
        AI-Assisted Decision Support for Statutory Legal Metrology Verification
      </div>

      {/* Team Code Blood | Group 2 Card Strip */}
      <div
        style={{
          opacity: metaSpring,
          transform: `translateY(${interpolate(metaSpring, [0, 1], [22, 0])}px)`,
          marginTop: 42,
          display: "flex",
          gap: 24,
          alignItems: "center",
        }}
      >
        {[
          { k: "TEAM", v: "Code Blood" },
          { k: "GROUP", v: "Group 2" },
          { k: "RUNTIME", v: "Standard CPU Hardware" },
          { k: "STATUTE", v: "PC Rules 2011" },
        ].map((item) => (
          <div
            key={item.k}
            style={{
              padding: "14px 26px",
              borderRadius: 14,
              backgroundColor: THEME.navyGlass,
              border: `1px solid ${THEME.borderSubtle}`,
              boxShadow: THEME.shadowCard,
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              minWidth: 185,
            }}
          >
            <span
              style={{
                fontSize: 12,
                fontWeight: 700,
                letterSpacing: "0.14em",
                color: THEME.amber,
              }}
            >
              {item.k}
            </span>
            <span
              style={{
                marginTop: 4,
                fontSize: 20,
                fontWeight: 700,
                color: THEME.warmWhite,
              }}
            >
              {item.v}
            </span>
          </div>
        ))}
      </div>

      <div
        style={{
          opacity: tagLineOpacity,
          marginTop: 34,
          fontSize: 16,
          letterSpacing: "0.08em",
          textTransform: "uppercase",
          color: THEME.mutedSlate,
        }}
      >
        Human-Verified Enforcement • Audit-Chained Dossiers • Zero Cloud Dependency
      </div>
    </AbsoluteFill>
  );
};

