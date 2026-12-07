import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { ParakhMaanLogo } from "../components/ParakhMaanLogo";
import { GlassCard } from "../components/GlassCard";
import { THEME } from "../theme";

export const Scene09Outro: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const logoP = spring({ frame, fps, config: { damping: 14, stiffness: 100 } });
  const pillsP = spring({ frame: Math.max(0, frame - 30), fps, config: { damping: 16, stiffness: 105 } });
  const footerP = interpolate(frame, [65, 95], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

  return (
    <AbsoluteFill
      style={{
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        padding: "0 100px",
      }}
    >
      <div style={{ opacity: logoP, marginBottom: 22 }}>
        <ParakhMaanLogo scale={1.12} startFrame={0} />
      </div>

      <div
        style={{
          opacity: logoP,
          display: "flex",
          alignItems: "baseline",
          gap: 20,
        }}
      >
        <span style={{ fontSize: 80, fontWeight: 900, letterSpacing: "-0.03em", color: THEME.warmWhite }}>
          ParakhMaan
        </span>
        <span style={{ fontSize: 56, fontWeight: 800, color: THEME.amber }}>परखमान</span>
      </div>

      <div
        style={{
          opacity: logoP,
          marginTop: 10,
          fontSize: 25,
          color: THEME.offWhite,
          textAlign: "center",
        }}
      >
        Auditable Legal Metrology Compliance • Tamper-Evident Dossiers • Standard CPU Ready
      </div>

      {/* Summary Pillar Grid */}
      <div
        style={{
          opacity: pillsP,
          transform: `translateY(${interpolate(pillsP, [0, 1], [20, 0])}px)`,
          marginTop: 42,
          display: "grid",
          gridTemplateColumns: "repeat(4, 1fr)",
          gap: 20,
          width: "100%",
          maxWidth: 1380,
        }}
      >
        {[
          { k: "STATUTORY ENGINE", v: "40+ PC Rules 2011", c: THEME.emeraldBright },
          { k: "SAFETY GUARDRAILS", v: "Zero Fabricated OCR", c: THEME.amber },
          { k: "CRYPTOGRAPHIC LEDGER", v: "SHA-256 + QR Verify", c: THEME.emeraldBright },
          { k: "EXPERIMENTAL MODULE", v: "Damage Screening", c: THEME.orange },
        ].map((p) => (
          <GlassCard key={p.k} style={{ padding: "20px 22px", textAlign: "center" }}>
            <div style={{ fontSize: 12.5, fontWeight: 800, letterSpacing: "0.12em", color: p.c }}>{p.k}</div>
            <div style={{ marginTop: 8, fontSize: 21, fontWeight: 800, color: THEME.warmWhite }}>{p.v}</div>
          </GlassCard>
        ))}
      </div>

      {/* Closing SIH Lockup */}
      <GlassCard
        delay={55}
        accent="emerald"
        style={{
          opacity: footerP,
          marginTop: 42,
          padding: "20px 44px",
          display: "flex",
          alignItems: "center",
          gap: 32,
        }}
      >
        <div>
          <div style={{ fontSize: 13, fontWeight: 700, color: THEME.amber, letterSpacing: "0.12em" }}>
            SMART INDIA HACKATHON 2026
          </div>
          <div style={{ fontSize: 24, fontWeight: 800, color: THEME.warmWhite, marginTop: 3 }}>
            Problem Statement SIH26034
          </div>
        </div>
        <div style={{ width: 2, height: 46, backgroundColor: "rgba(250,248,245,0.2)" }} />
        <div>
          <div style={{ fontSize: 13, fontWeight: 700, color: THEME.emeraldBright, letterSpacing: "0.12em" }}>
            PRESENTED BY
          </div>
          <div style={{ fontSize: 24, fontWeight: 800, color: THEME.warmWhite, marginTop: 3 }}>
            Team Code Blood • Group 2
          </div>
        </div>
      </GlassCard>
    </AbsoluteFill>
  );
};

