import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { GlassCard, SectionHeader } from "../components/GlassCard";
import { ScreenshotFrame } from "../components/ScreenshotFrame";
import { THEME } from "../theme";

const NODES = [
  { id: "upload", step: "STAGE 1", title: "Surface Capture", sub: "HEIC / JPEG Convert", file: "image_io.py", x: 60, y: 18 },
  { id: "quality", step: "STAGE 2", title: "Optical Quality Gate", sub: "Blur, Glare & Empty Block", file: "image_quality.py", x: 370, y: 18 },
  { id: "rotate", step: "STAGE 3", title: "Orientation & OCR", sub: "Auto-Rotate + RapidOCR ONNX", file: "ocr_service.py", x: 680, y: 18 },
  { id: "parser", step: "STAGE 4", title: "Cue & Regex Parser", sub: "MRP, Net Qty, Mfr, Dates", file: "declaration_service.py", x: 680, y: 235 },
  { id: "rules", step: "STAGE 5", title: "Deterministic Rules", sub: "40+ PC Rules 2011 Checks", file: "rule_engine.py", x: 370, y: 235 },
  { id: "dossier", step: "STAGE 6", title: "Signed Dossier & Ledger", sub: "PDF, DOCX, XLSX, CSV + SHA-256", file: "audit_ledger_service.py", x: 60, y: 235 },
];

export const Scene03Architecture: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  // Travelling packet progress along the S-shaped pipeline 0 -> 5
  const activeHop = interpolate(frame, [20, 420], [0, 5.2], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const pulsePos = (from: { x: number; y: number }, to: { x: number; y: number }, t: number) => ({
    x: interpolate(t, [0, 1], [from.x + 135, to.x + 135]),
    y: interpolate(t, [0, 1], [from.y + 72, to.y + 72]),
  });

  const hopIdx = Math.min(4, Math.floor(activeHop));
  const hopFrac = activeHop - Math.floor(activeHop);
  const pkt = pulsePos(NODES[hopIdx], NODES[hopIdx + 1], hopFrac);

  return (
    <AbsoluteFill style={{ padding: "86px 72px 54px" }}>
      <SectionHeader
        kicker="Unified CPU-Only Architecture"
        title="Six-Stage Auditable Verification Pipeline"
        subtitle="FastAPI + ONNXRuntime + Next.js 16 running on standard 8 GB RAM laptops with zero cloud dependency."
        kickerColor={THEME.emeraldBright}
      />

      <div
        style={{
          marginTop: 34,
          display: "grid",
          gridTemplateColumns: "1.12fr 0.88fr",
          gap: 38,
          alignItems: "center",
        }}
      >
        {/* Left: Connected Node Graph */}
        <div style={{ position: "relative", height: 430 }}>
          <svg
            width="990"
            height="430"
            viewBox="0 0 990 430"
            style={{ position: "absolute", inset: 0, overflow: "visible" }}
          >
            <defs>
              <linearGradient id="edgeGrad" x1="0%" y1="0%" x2="100%" y2="0%">
                <stop offset="0%" stopColor={THEME.emeraldGlow} />
                <stop offset="100%" stopColor={THEME.amber} />
              </linearGradient>
            </defs>
            {/* Top row horizontal arrows */}
            <path d="M 325 90 L 370 90" stroke="url(#edgeGrad)" strokeWidth="4" strokeDasharray="8 6" />
            <path d="M 635 90 L 680 90" stroke="url(#edgeGrad)" strokeWidth="4" strokeDasharray="8 6" />
            {/* Right vertical turn Stage 3 -> Stage 4 */}
            <path d="M 815 162 L 815 235" stroke="url(#edgeGrad)" strokeWidth="4" strokeDasharray="8 6" />
            {/* Bottom row horizontal arrows (right -> left) */}
            <path d="M 680 307 L 635 307" stroke="url(#edgeGrad)" strokeWidth="4" strokeDasharray="8 6" />
            <path d="M 370 307 L 325 307" stroke="url(#edgeGrad)" strokeWidth="4" strokeDasharray="8 6" />

            {/* Moving luminous data packet */}
            <circle cx={pkt.x} cy={pkt.y} r="10" fill={THEME.amber} style={{ filter: `drop-shadow(0 0 14px ${THEME.amber})` }} />
            <circle cx={pkt.x} cy={pkt.y} r="18" fill="none" stroke={THEME.emeraldBright} strokeWidth="2" opacity={0.65} />
          </svg>

          {NODES.map((n, i) => {
            const p = spring({
              frame: Math.max(0, frame - i * 16),
              fps,
              config: { damping: 16, stiffness: 120 },
            });
            const isActive = Math.abs(activeHop - i) < 0.75;
            return (
              <div
                key={n.id}
                style={{
                  position: "absolute",
                  left: n.x,
                  top: n.y,
                  width: 265,
                  height: 144,
                  padding: "16px 18px",
                  borderRadius: 16,
                  backgroundColor: isActive ? "rgba(19, 78, 58, 0.85)" : THEME.navyGlass,
                  border: `1.5px solid ${isActive ? THEME.amber : "rgba(250, 248, 245, 0.16)"}`,
                  boxShadow: isActive ? `0 0 28px ${THEME.amber}33` : THEME.shadowCard,
                  opacity: p,
                  transform: `scale(${interpolate(p, [0, 1], [0.9, 1])})`,
                  display: "flex",
                  flexDirection: "column",
                  justifyContent: "space-between",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <span style={{ fontSize: 12, fontWeight: 800, color: THEME.amber, letterSpacing: "0.1em" }}>
                    {n.step}
                  </span>
                  <span
                    style={{
                      fontFamily: THEME.fontMono,
                      fontSize: 11,
                      color: THEME.emeraldBright,
                      backgroundColor: "rgba(16,185,129,0.14)",
                      padding: "2px 8px",
                      borderRadius: 6,
                    }}
                  >
                    {n.file}
                  </span>
                </div>
                <div>
                  <div style={{ fontSize: 20, fontWeight: 800, color: THEME.warmWhite }}>{n.title}</div>
                  <div style={{ marginTop: 4, fontSize: 13.5, color: THEME.offWhite, opacity: 0.85 }}>{n.sub}</div>
                </div>
              </div>
            );
          })}

          {/* Bottom Tech Footer Badges */}
          <GlassCard
            delay={120}
            accent="emerald"
            style={{
              position: "absolute",
              left: 60,
              right: 45,
              bottom: -76,
              padding: "12px 22px",
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
            }}
          >
            <span style={{ fontSize: 15, fontWeight: 700, color: THEME.emeraldBright }}>
              Unified Backend &amp; UI Pipeline (inspection_pipeline.py)
            </span>
            <span style={{ fontFamily: THEME.fontMono, fontSize: 14, color: THEME.offWhite }}>
              PDF • DOCX (photo-embedded) • XLSX • CSV
            </span>
          </GlassCard>
        </div>

        {/* Right: Actual Command Center Dashboard Screenshot */}
        <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 14 }}>
          <ScreenshotFrame
            src="assets/shot_01_dashboard.png"
            label="localhost:3000/dashboard — Live Enforcement Command Center"
            width={740}
            delay={45}
            accentColor={THEME.emeraldGlow}
          />
          <div style={{ fontSize: 15, color: THEME.mutedSlate, textAlign: "center" }}>
            Actual captured UI running under strict JWT auth (REQUIRE_AUTH=true)
          </div>
        </div>
      </div>
    </AbsoluteFill>
  );
};
