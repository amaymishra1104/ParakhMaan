import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { CheckCircle2, AlertTriangle, Scale } from "lucide-react";
import { GlassCard, SectionHeader } from "../components/GlassCard";
import { ScreenshotFrame } from "../components/ScreenshotFrame";
import { THEME } from "../theme";

const RULE_CHECKS = [
  { code: "PC-APP-001", name: "Retail Package Applicability", status: "PASS", detail: "Chapter II Scope Verified", delay: 25 },
  { code: "PC-DEC-002", name: "Country of Origin", status: "PASS", detail: "INDIA Detected (Rule 6(11))", delay: 48 },
  { code: "PC-DEC-003", name: "Net Quantity", status: "PASS", detail: "200 g Standard Metric Unit", delay: 72 },
  { code: "PC-DEC-010", name: "Consumer Care Helpline", status: "PASS", detail: "Toll-Free 1800 1033 611", delay: 96 },
  { code: "PC-DEC-007", name: "MRP Declaration", status: "REVIEW", detail: "Faint Dot-Matrix — Verify Pack", delay: 135 },
  { code: "PC-DEC-008", name: "Unit Sale Price (USP)", status: "REVIEW", detail: "Check Per-Gram Rule 6(11)", delay: 162 },
  { code: "PC-PLACE-001", name: "Declaration Placement", status: "REVIEW", detail: "Back-Only — Confirm Front", delay: 188 },
  { code: "PC-FONT-001", name: "Rule 7 Minimum Font Height", status: "REVIEW", detail: "Cannot Verify Without Dimensions", delay: 215 },
];

export const Scene05Rules: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const bannerSpring = spring({ frame: Math.max(0, frame - 245), fps, config: { damping: 14 } });

  return (
    <AbsoluteFill style={{ padding: "86px 72px 54px" }}>
      <SectionHeader
        kicker="Rule 6 & Rule 7 Compliance Engine"
        title="Deterministic Rule Validation with Green & Amber Triage"
        subtitle="40+ Legal Metrology rules validate declarations and physical dimensions — routing uncertain cases to human review."
        kickerColor={THEME.emeraldBright}
      />

      <div
        style={{
          marginTop: 32,
          display: "grid",
          gridTemplateColumns: "1fr 0.96fr",
          gap: 38,
          alignItems: "start",
        }}
      >
        {/* Left: Animated Rule Matrix */}
        <div style={{ display: "flex", flexDirection: "column", gap: 11 }}>
          {RULE_CHECKS.map((r) => {
            const p = spring({ frame: Math.max(0, frame - r.delay), fps, config: { damping: 15, stiffness: 120 } });
            const isPass = r.status === "PASS";
            const badgeColor = isPass ? THEME.emeraldBright : THEME.amber;
            const bgTint = isPass ? "rgba(16, 185, 129, 0.14)" : "rgba(245, 158, 11, 0.16)";
            const Icon = isPass ? CheckCircle2 : AlertTriangle;

            return (
              <div
                key={r.code}
                style={{
                  opacity: p,
                  transform: `translateX(${interpolate(p, [0, 1], [-28, 0])}px)`,
                  padding: "12px 18px",
                  borderRadius: 12,
                  backgroundColor: THEME.navyGlass,
                  border: `1.5px solid ${badgeColor}66`,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  boxShadow: THEME.shadowCard,
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
                  <Icon size={22} color={badgeColor} />
                  <div>
                    <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                      <span style={{ fontFamily: THEME.fontMono, fontSize: 13, fontWeight: 700, color: badgeColor }}>
                        {r.code}
                      </span>
                      <span style={{ fontSize: 17, fontWeight: 700, color: THEME.warmWhite }}>{r.name}</span>
                    </div>
                    <div style={{ fontSize: 13.5, color: THEME.mutedSlate, marginTop: 2 }}>{r.detail}</div>
                  </div>
                </div>

                <div
                  style={{
                    padding: "5px 14px",
                    borderRadius: 999,
                    backgroundColor: bgTint,
                    border: `1px solid ${badgeColor}`,
                    color: badgeColor,
                    fontSize: 12.5,
                    fontWeight: 800,
                    letterSpacing: "0.08em",
                  }}
                >
                  {r.status}
                </div>
              </div>
            );
          })}
        </div>

        {/* Right: Actual Compliance Matrix Screenshot + Decision Support Callout */}
        <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
          <ScreenshotFrame
            src="assets/shot_03_scan_5415_rotated_font.png"
            label="Statutory Compliance Evaluation Matrix (Decision Support)"
            width={800}
            delay={40}
            accentColor={THEME.emeraldGlow}
          />

          <GlassCard
            delay={245}
            accent="amber"
            style={{
              padding: "18px 22px",
              display: "flex",
              alignItems: "center",
              gap: 16,
              opacity: bannerSpring,
            }}
          >
            <Scale size={32} color={THEME.amber} />
            <div>
              <div style={{ fontSize: 18, fontWeight: 800, color: THEME.amber }}>
                Decision Support — Human Officer Decides
              </div>
              <div style={{ fontSize: 14.5, color: THEME.offWhite, marginTop: 3, lineHeight: 1.4 }}>
                Borderline stamps or missing physical dimensions route to <strong>REVIEW</strong> instead of silently auto-approving non-compliant packs.
              </div>
            </div>
          </GlassCard>
        </div>
      </div>
    </AbsoluteFill>
  );
};

