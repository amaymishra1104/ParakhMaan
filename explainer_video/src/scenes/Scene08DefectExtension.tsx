import React from "react";
import { AbsoluteFill, Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { AlertOctagon, Cpu } from "lucide-react";
import { GlassCard, SectionHeader } from "../components/GlassCard";
import { ScreenshotFrame } from "../components/ScreenshotFrame";
import { THEME } from "../theme";

export const Scene08DefectExtension: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const boxPulse = spring({ frame: Math.max(0, frame - 85), fps, config: { damping: 12 } });
  const reticleGlow = 0.7 + 0.3 * Math.sin(frame * 0.25);

  return (
    <AbsoluteFill style={{ padding: "86px 72px 54px" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
        <SectionHeader
          kicker="Experimental Extension • Separate From Core Legal Metrology"
          title="Surface & Package-Damage Visual Screening"
          subtitle="Combines the Optical Quality Gate with ONNX + OpenCV hybrid detection (defect_detection_service.py)."
          kickerColor={THEME.orange}
        />
        <div
          style={{
            padding: "10px 18px",
            borderRadius: 12,
            backgroundColor: "rgba(249, 115, 22, 0.16)",
            border: `1.5px solid ${THEME.orange}`,
            color: THEME.orange,
            fontSize: 13.5,
            fontWeight: 800,
            letterSpacing: "0.08em",
            textTransform: "uppercase",
            marginTop: 8,
            whiteSpace: "nowrap",
          }}
        >
          Retail-Pack Recall Not Measured
        </div>
      </div>

      <div
        style={{
          marginTop: 34,
          display: "grid",
          gridTemplateColumns: "0.9fr 1.1fr",
          gap: 38,
          alignItems: "start",
        }}
      >
        {/* Left: Animated Package-Damage Detection Bounding Box */}
        <GlassCard accent="amber" style={{ padding: 20 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
              <AlertOctagon size={20} color={THEME.orange} />
              <span style={{ fontSize: 16, fontWeight: 700, color: THEME.warmWhite }}>
                Positive Control Carton Screening
              </span>
            </div>
            <span style={{ fontFamily: THEME.fontMono, fontSize: 12.5, color: THEME.amber }}>
              Policy: 2026.1-industrial-qc
            </span>
          </div>

          <div
            style={{
              position: "relative",
              height: 410,
              borderRadius: 14,
              overflow: "hidden",
              backgroundColor: "#060D1A",
            }}
          >
            <Img
              src={staticFile("assets/damaged_carton.jpg")}
              style={{
                width: "100%",
                height: "100%",
                objectFit: "cover",
                transform: `scale(${interpolate(frame, [0, 300], [1.0, 1.06], { extrapolateRight: "clamp" })})`,
              }}
            />

            {/* Animated Package Damage Detection Box */}
            <div
              style={{
                position: "absolute",
                left: "21%",
                top: "10%",
                width: "44%",
                height: "68%",
                border: `3.5px solid ${THEME.crimson}`,
                backgroundColor: "rgba(239, 68, 68, 0.16)",
                borderRadius: 10,
                opacity: boxPulse,
                transform: `scale(${interpolate(boxPulse, [0, 1], [1.14, 1])})`,
                boxShadow: `0 0 ${26 * reticleGlow}px rgba(239,68,68,0.65)`,
              }}
            >
              <div
                style={{
                  position: "absolute",
                  bottom: -34,
                  left: 0,
                  padding: "6px 12px",
                  borderRadius: 8,
                  backgroundColor: THEME.crimson,
                  color: THEME.warmWhite,
                  fontSize: 14,
                  fontWeight: 800,
                  whiteSpace: "nowrap",
                }}
              >
                PACKAGE_DAMAGE • DEFECTIVE
              </div>
            </div>
          </div>

          <div
            style={{
              marginTop: 14,
              padding: "12px 14px",
              borderRadius: 10,
              backgroundColor: "rgba(7, 16, 32, 0.72)",
              display: "flex",
              alignItems: "center",
              gap: 12,
              fontSize: 14,
              color: THEME.offWhite,
            }}
          >
            <Cpu size={20} color={THEME.emeraldBright} />
            <span>
              <strong>Experimental Validation:</strong> Trained on crushed-box / surface defect sets — separate from Legal Metrology statutory rules.
            </span>
          </div>
        </GlassCard>

        {/* Right: Actual Defect UI Screenshot */}
        <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 14 }}>
          <ScreenshotFrame
            src="assets/shot_06_defect_damaged.png"
            label="Actual App Screen (/defects/[id]) — Package Damage Detected"
            width={820}
            delay={45}
            accentColor={THEME.orange}
          />
          <div style={{ fontSize: 15, color: THEME.mutedSlate }}>
            Defect mode toggles cleanly via the navigation bar while preserving independent audit records
          </div>
        </div>
      </div>
    </AbsoluteFill>
  );
};
