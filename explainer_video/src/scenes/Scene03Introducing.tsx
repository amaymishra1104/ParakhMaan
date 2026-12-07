import React from "react";
import { AbsoluteFill, Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { ShieldCheck, Sparkles, UserCheck } from "lucide-react";
import { ParakhMaanLogo } from "../components/ParakhMaanLogo";
import { GlassCard } from "../components/GlassCard";
import { THEME } from "../theme";

export const Scene03Introducing: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  // Phase A (0..85): Cluttered inspection desk cards slide outward & fade out
  const clutterFade = interpolate(frame, [20, 80], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const clutterSpread = interpolate(frame, [20, 85], [0, 180], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

  // Phase B (50..320): Clean Modern Interface + Logo + Title
  const uiReveal = spring({ frame: Math.max(0, frame - 45), fps, config: { damping: 16, stiffness: 95 } });
  const titleP = spring({ frame: Math.max(0, frame - 70), fps, config: { damping: 15, stiffness: 100 } });

  // Phase C (245..621): Package image glides into modern interface & scanning frame surrounds it
  const packEnter = spring({ frame: Math.max(0, frame - 245), fps, config: { damping: 15, stiffness: 95 } });
  const scanFrame = spring({ frame: Math.max(0, frame - 315), fps, config: { damping: 14, stiffness: 110 } });
  const scanY = interpolate((Math.max(0, frame - 320)) % 100, [0, 100], [6, 94]);

  return (
    <AbsoluteFill style={{ padding: "84px 72px 54px" }}>
      {/* Cluttered Desk Transition Layer */}
      {clutterFade > 0.02 && (
        <AbsoluteFill style={{ opacity: clutterFade, pointerEvents: "none", zIndex: 5 }}>
          {[
            { label: "Paper Checklist #412", x: 180 - clutterSpread, y: 220, rot: -11 },
            { label: "Pending Box Batch", x: 1220 + clutterSpread, y: 240, rot: 9 },
            { label: "Unverified Stamp Note", x: 640, y: 680 + clutterSpread * 0.7, rot: -5 },
          ].map((c) => (
            <div
              key={c.label}
              style={{
                position: "absolute",
                left: c.x,
                top: c.y,
                padding: "22px 34px",
                borderRadius: 14,
                backgroundColor: "rgba(30, 41, 59, 0.92)",
                border: `1.5px solid ${THEME.amber}88`,
                color: THEME.mutedSlate,
                fontSize: 20,
                fontWeight: 700,
                transform: `rotate(${c.rot}deg)`,
              }}
            >
              {c.label}
            </div>
          ))}
        </AbsoluteFill>
      )}

      {/* Clean Modern Interface Shell */}
      <div
        style={{
          opacity: uiReveal,
          transform: `scale(${interpolate(uiReveal, [0, 1], [0.95, 1])})`,
          flex: 1,
          display: "grid",
          gridTemplateColumns: "1fr 1.02fr",
          gap: 48,
          alignItems: "center",
          height: "100%",
        }}
      >
        {/* Left: ParakhMaan Brand Identity */}
        <div style={{ display: "flex", flexDirection: "column", alignItems: "flex-start" }}>
          <div
            style={{
              padding: "8px 20px",
              borderRadius: 999,
              backgroundColor: "rgba(16, 185, 129, 0.14)",
              border: `1px solid ${THEME.emeraldGlow}88`,
              color: THEME.emeraldBright,
              fontSize: 15,
              fontWeight: 800,
              letterSpacing: "0.14em",
              marginBottom: 26,
            }}
          >
            SMART INDIA HACKATHON 2026 • SIH26034
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: 28, marginBottom: 24 }}>
            <ParakhMaanLogo scale={1.08} startFrame={45} />
            <div style={{ opacity: titleP }}>
              <div style={{ fontSize: 64, fontWeight: 900, letterSpacing: "-0.02em", color: THEME.warmWhite, lineHeight: 1.02 }}>
                PARAKHMAAN
              </div>
              <div style={{ fontSize: 48, fontWeight: 800, color: THEME.amber, marginTop: 4 }}>
                परखमान
              </div>
            </div>
          </div>

          <div
            style={{
              opacity: titleP,
              fontSize: 22,
              fontWeight: 800,
              letterSpacing: "0.14em",
              color: THEME.emeraldBright,
              marginBottom: 20,
            }}
          >
            AI-ASSISTED LEGAL METROLOGY COMPLIANCE
          </div>

          <GlassCard delay={130} accent="emerald" style={{ padding: "24px 28px", width: "100%" }}>
            <div style={{ fontSize: 22, fontWeight: 700, color: THEME.warmWhite, lineHeight: 1.45 }}>
              Turn a single product label photograph into an{" "}
              <span style={{ color: THEME.amber }}>evidence-backed compliance report</span>.
            </div>
            <div style={{ marginTop: 18, display: "flex", gap: 16 }}>
              <div
                style={{
                  flex: 1,
                  padding: "12px 16px",
                  borderRadius: 12,
                  backgroundColor: "rgba(7, 16, 32, 0.75)",
                  display: "flex",
                  alignItems: "center",
                  gap: 10,
                }}
              >
                <UserCheck size={20} color={THEME.emeraldBright} />
                <span style={{ fontSize: 15, fontWeight: 700, color: THEME.offWhite }}>Inspector in Control</span>
              </div>
              <div
                style={{
                  flex: 1,
                  padding: "12px 16px",
                  borderRadius: 12,
                  backgroundColor: "rgba(7, 16, 32, 0.75)",
                  display: "flex",
                  alignItems: "center",
                  gap: 10,
                }}
              >
                <ShieldCheck size={20} color={THEME.amber} />
                <span style={{ fontSize: 15, fontWeight: 700, color: THEME.offWhite }}>Audit-Ready Proof</span>
              </div>
            </div>
          </GlassCard>
        </div>

        {/* Right: Clean Modern Interface Viewport + Package Entering with Scanning Frame */}
        <GlassCard
          delay={90}
          style={{
            padding: 0,
            overflow: "hidden",
            borderRadius: 24,
            border: `1.5px solid rgba(16, 185, 129, 0.45)`,
            boxShadow: THEME.shadowHeavy,
          }}
        >
          {/* App Window Chrome */}
          <div
            style={{
              height: 44,
              padding: "0 20px",
              backgroundColor: "#0B162C",
              borderBottom: "1px solid rgba(250,248,245,0.12)",
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
            }}
          >
            <div style={{ display: "flex", gap: 8 }}>
              <span style={{ width: 11, height: 11, borderRadius: "50%", backgroundColor: "#EF4444" }} />
              <span style={{ width: 11, height: 11, borderRadius: "50%", backgroundColor: "#F59E0B" }} />
              <span style={{ width: 11, height: 11, borderRadius: "50%", backgroundColor: "#10B981" }} />
            </div>
            <span style={{ fontFamily: THEME.fontMono, fontSize: 13, color: THEME.emeraldBright, fontWeight: 700 }}>
              PARAKHMAAN WORKSPACE • NEW INSPECTION
            </span>
            <Sparkles size={16} color={THEME.amber} />
          </div>

          {/* Interface Dropzone Area */}
          <div
            style={{
              height: 540,
              padding: 28,
              backgroundColor: "#081224",
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              justifyContent: "center",
              position: "relative",
            }}
          >
            {/* Package Photo Gliding into Interface */}
            <div
              style={{
                position: "relative",
                width: 440,
                height: 390,
                borderRadius: 16,
                overflow: "hidden",
                opacity: packEnter,
                transform: `translateY(${interpolate(packEnter, [0, 1], [120, 0])}px) scale(${interpolate(packEnter, [0, 1], [0.82, 1])})`,
                boxShadow: "0 24px 60px rgba(0,0,0,0.7)",
              }}
            >
              <Img
                src={staticFile("assets/pack_back_5415.jpg")}
                style={{ width: "100%", height: "100%", objectFit: "cover" }}
              />

              {/* Animated Scanning Frame Surrounding the Package */}
              {frame >= 315 && (
                <>
                  <div
                    style={{
                      position: "absolute",
                      inset: 14,
                      border: `2px solid rgba(16, 185, 129, 0.55)`,
                      borderRadius: 12,
                      opacity: scanFrame,
                    }}
                  />
                  {/* Corner Brackets */}
                  {[
                    { top: 10, left: 10, bt: 4, bl: 4, br: 0, bb: 0 },
                    { top: 10, right: 10, bt: 4, bl: 0, br: 4, bb: 0 },
                    { bottom: 10, left: 10, bt: 0, bl: 4, br: 0, bb: 4 },
                    { bottom: 10, right: 10, bt: 0, bl: 0, br: 4, bb: 4 },
                  ].map((c, idx) => (
                    <div
                      key={idx}
                      style={{
                        position: "absolute",
                        top: c.top,
                        bottom: c.bottom,
                        left: c.left,
                        right: c.right,
                        width: 34,
                        height: 34,
                        borderTop: c.bt ? `${c.bt}px solid ${THEME.amber}` : "none",
                        borderLeft: c.bl ? `${c.bl}px solid ${THEME.amber}` : "none",
                        borderRight: c.br ? `${c.br}px solid ${THEME.amber}` : "none",
                        borderBottom: c.bb ? `${c.bb}px solid ${THEME.amber}` : "none",
                        opacity: scanFrame,
                      }}
                    />
                  ))}
                  {/* Scanning Line */}
                  <div
                    style={{
                      position: "absolute",
                      left: 14,
                      right: 14,
                      top: `${scanY}%`,
                      height: 4,
                      background: `linear-gradient(90deg, transparent, ${THEME.emeraldBright}, #FFF, ${THEME.emeraldBright}, transparent)`,
                      boxShadow: `0 0 22px ${THEME.emeraldBright}`,
                    }}
                  />
                </>
              )}
            </div>

            <div
              style={{
                marginTop: 22,
                display: "flex",
                alignItems: "center",
                gap: 14,
                padding: "10px 22px",
                borderRadius: 999,
                backgroundColor: "rgba(16, 185, 129, 0.14)",
                border: `1px solid ${THEME.emeraldBright}66`,
                fontSize: 15,
                fontWeight: 700,
                color: THEME.emeraldBright,
                opacity: scanFrame,
              }}
            >
              <span>SCANNING FRAME LOCKED • READY FOR STATUTORY EXTRACTION</span>
            </div>
          </div>
        </GlassCard>
      </div>
    </AbsoluteFill>
  );
};
