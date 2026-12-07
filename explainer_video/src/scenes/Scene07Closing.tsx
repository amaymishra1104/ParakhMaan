import React from "react";
import { AbsoluteFill, Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { AlertOctagon, CheckCircle2, Cpu } from "lucide-react";
import { GlassCard, SectionHeader } from "../components/GlassCard";
import { ParakhMaanLogo } from "../components/ParakhMaanLogo";
import { THEME } from "../theme";

export const Scene07Closing: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  // Phase 1 (0..225): YOLOv8n Experimental Package-Damage Screening
  // Phase 2 (225..547): Transition back to ParakhMaan Logo & Final Lockup
  const transOut = interpolate(frame, [205, 240], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const closingIn = interpolate(frame, [225, 260], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

  const boxP = spring({ frame: Math.max(0, frame - 35), fps, config: { damping: 13 } });
  const glow = 0.72 + 0.28 * Math.sin(frame * 0.25);

  const logoScale = spring({ frame: Math.max(0, frame - 235), fps, config: { damping: 14, stiffness: 95 } });
  const textP = spring({ frame: Math.max(0, frame - 265), fps, config: { damping: 15, stiffness: 95 } });
  const subP = spring({ frame: Math.max(0, frame - 295), fps, config: { damping: 16, stiffness: 95 } });

  return (
    <AbsoluteFill style={{ padding: "84px 72px 54px" }}>
      {/* PHASE 1: EXPERIMENTAL YOLOv8n PACKAGE-DAMAGE SCREENING */}
      {transOut > 0.01 && (
        <div style={{ opacity: transOut, display: "flex", flexDirection: "column", height: "100%" }}>
          <SectionHeader
            kicker="Experimental Extension • Package-Damage Screening"
            title="YOLOv8n Surface & Carton Damage Detection"
            kickerColor={THEME.orange}
          />

          <div style={{ marginTop: 32, display: "grid", gridTemplateColumns: "0.95fr 1.05fr", gap: 40, alignItems: "center", flex: 1 }}>
            {/* Shipping Box with Highlighted Damaged Region */}
            <GlassCard accent="amber" style={{ padding: 20 }}>
              <div style={{ position: "relative", height: 470, borderRadius: 16, overflow: "hidden", backgroundColor: "#060D1A" }}>
                <Img
                  src={staticFile("assets/damaged_carton.jpg")}
                  style={{
                    width: "100%",
                    height: "100%",
                    objectFit: "cover",
                    transform: `scale(${interpolate(frame, [0, 220], [1.0, 1.06], { extrapolateRight: "clamp" })})`,
                  }}
                />
                {/* Highlighted Damaged Region */}
                <div
                  style={{
                    position: "absolute",
                    left: "21%",
                    top: "10%",
                    width: "44%",
                    height: "68%",
                    border: `4px solid ${THEME.orange}`,
                    backgroundColor: "rgba(249, 115, 22, 0.2)",
                    borderRadius: 10,
                    opacity: boxP,
                    transform: `scale(${interpolate(boxP, [0, 1], [1.14, 1])})`,
                    boxShadow: `0 0 ${28 * glow}px rgba(249, 115, 22, 0.7)`,
                  }}
                >
                  <div
                    style={{
                      position: "absolute",
                      bottom: -36,
                      left: 0,
                      padding: "6px 14px",
                      borderRadius: 8,
                      backgroundColor: THEME.orange,
                      color: "#000000",
                      fontSize: 14,
                      fontWeight: 900,
                      display: "flex",
                      alignItems: "center",
                      gap: 8,
                      whiteSpace: "nowrap",
                    }}
                  >
                    <AlertOctagon size={16} />
                    <span>DAMAGED REGION • YOLOv8n</span>
                  </div>
                </div>
              </div>
            </GlassCard>

            {/* Experimental Metrics */}
            <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
              <GlassCard delay={25} accent="amber" style={{ padding: "24px 28px", display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
                  <Cpu size={32} color={THEME.orange} />
                  <div>
                    <div style={{ fontSize: 13, fontWeight: 800, color: THEME.orange, letterSpacing: "0.1em" }}>MODEL ARCHITECTURE</div>
                    <div style={{ fontSize: 34, fontWeight: 900, color: THEME.warmWhite }}>YOLOv8n</div>
                  </div>
                </div>
                <span style={{ padding: "6px 14px", borderRadius: 999, backgroundColor: "rgba(249,115,22,0.16)", border: `1px solid ${THEME.orange}`, color: THEME.orange, fontSize: 13, fontWeight: 800 }}>
                  EXPERIMENTAL
                </span>
              </GlassCard>

              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 20 }}>
                <GlassCard delay={55} accent="emerald" style={{ padding: "26px 24px", textAlign: "center" }}>
                  <div style={{ fontSize: 13, fontWeight: 800, color: THEME.emeraldBright, letterSpacing: "0.1em" }}>VALIDATION</div>
                  <div style={{ marginTop: 8, fontSize: 44, fontWeight: 900, color: THEME.warmWhite }}>0.956</div>
                  <div style={{ fontSize: 16, fontWeight: 700, color: THEME.mutedSlate }}>mAP50 Validation</div>
                </GlassCard>
                <GlassCard delay={80} accent="emerald" style={{ padding: "26px 24px", textAlign: "center" }}>
                  <div style={{ fontSize: 13, fontWeight: 800, color: THEME.amber, letterSpacing: "0.1em" }}>HELD-OUT TEST</div>
                  <div style={{ marginTop: 8, fontSize: 44, fontWeight: 900, color: THEME.warmWhite }}>0.937</div>
                  <div style={{ fontSize: 16, fontWeight: 700, color: THEME.mutedSlate }}>mAP50 Test</div>
                </GlassCard>
              </div>

              <GlassCard delay={110} accent="emerald" style={{ padding: "22px 26px", display: "flex", alignItems: "center", gap: 16 }}>
                <CheckCircle2 size={34} color={THEME.emeraldBright} />
                <div>
                  <div style={{ fontSize: 24, fontWeight: 900, color: THEME.emeraldBright }}>
                    0 false alarms on 71 negative samples.
                  </div>
                  <div style={{ fontSize: 15, color: THEME.offWhite, marginTop: 4 }}>
                    Controlled screening extension — separate from statutory Legal Metrology rule evaluation.
                  </div>
                </div>
              </GlassCard>
            </div>
          </div>
        </div>
      )}

      {/* PHASE 2: TRANSITION BACK TO PARAKHMAAN LOGO & FINAL LOCKUP */}
      {closingIn > 0.01 && (
        <AbsoluteFill
          style={{
            opacity: closingIn,
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            justifyContent: "center",
            padding: "0 110px",
          }}
        >
          <div style={{ transform: `scale(${logoScale})`, marginBottom: 24 }}>
            <ParakhMaanLogo scale={1.26} startFrame={230} />
          </div>

          <div
            style={{
              opacity: textP,
              transform: `translateY(${interpolate(textP, [0, 1], [24, 0])}px)`,
              display: "flex",
              alignItems: "baseline",
              gap: 22,
            }}
          >
            <span style={{ fontSize: 88, fontWeight: 900, letterSpacing: "-0.03em", color: THEME.warmWhite }}>
              PARAKHMAAN
            </span>
            <span style={{ fontSize: 60, fontWeight: 800, color: THEME.amber }}>परखमान</span>
          </div>

          <div
            style={{
              opacity: textP,
              marginTop: 12,
              fontSize: 38,
              fontWeight: 900,
              letterSpacing: "0.18em",
              color: THEME.emeraldBright,
              textShadow: `0 0 32px rgba(16, 185, 129, 0.35)`,
            }}
          >
            FROM PACK TO PROOF.
          </div>

          <div
            style={{
              opacity: subP,
              marginTop: 22,
              fontSize: 26,
              fontWeight: 600,
              color: THEME.offWhite,
              textAlign: "center",
            }}
          >
            Smarter Inspection. Better Evidence. Greater Accountability.
          </div>

          <GlassCard
            delay={315}
            accent="emerald"
            style={{
              marginTop: 42,
              padding: "16px 38px",
              display: "flex",
              alignItems: "center",
              gap: 24,
            }}
          >
            <span style={{ fontSize: 16, fontWeight: 800, letterSpacing: "0.12em", color: THEME.amber }}>
              SMART INDIA HACKATHON 2026
            </span>
            <span style={{ color: "rgba(250,248,245,0.28)" }}>|</span>
            <span style={{ fontSize: 18, fontWeight: 900, letterSpacing: "0.1em", color: THEME.warmWhite }}>
              SIH26034
            </span>
            <span style={{ color: "rgba(250,248,245,0.28)" }}>|</span>
            <span style={{ fontSize: 16, fontWeight: 700, color: THEME.emeraldBright }}>
              Team Code Blood • Group 2
            </span>
          </GlassCard>
        </AbsoluteFill>
      )}
    </AbsoluteFill>
  );
};
