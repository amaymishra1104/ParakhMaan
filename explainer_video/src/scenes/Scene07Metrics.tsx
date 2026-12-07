import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { GlassCard, SectionHeader } from "../components/GlassCard";
import { THEME } from "../theme";

const RadialGauge: React.FC<{
  pct: number;
  label: string;
  sub: string;
  color: string;
  delay: number;
}> = ({ pct, label, sub, color, delay }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const prog = spring({ frame: Math.max(0, frame - delay), fps, config: { damping: 16, stiffness: 90 } });
  const r = 84;
  const circ = 2 * Math.PI * r;
  const animPct = Math.round(pct * prog);
  const dashOffset = circ * (1 - (pct / 100) * prog);

  return (
    <GlassCard
      delay={delay}
      accent={color === THEME.amber ? "amber" : "emerald"}
      style={{ padding: "26px 24px", display: "flex", flexDirection: "column", alignItems: "center", flex: 1 }}
    >
      <div style={{ position: "relative", width: 200, height: 200, display: "flex", alignItems: "center", justifyContent: "center" }}>
        <svg width="200" height="200" viewBox="0 0 200 200">
          <circle cx="100" cy="100" r={r} fill="none" stroke="rgba(250,248,245,0.10)" strokeWidth="16" />
          <circle
            cx="100"
            cy="100"
            r={r}
            fill="none"
            stroke={color}
            strokeWidth="16"
            strokeLinecap="round"
            strokeDasharray={circ}
            strokeDashoffset={dashOffset}
            transform="rotate(-90 100 100)"
            style={{ filter: `drop-shadow(0 0 12px ${color}66)` }}
          />
        </svg>
        <div style={{ position: "absolute", textAlign: "center" }}>
          <div style={{ fontSize: 48, fontWeight: 900, color: THEME.warmWhite }}>{animPct}%</div>
          <div style={{ fontSize: 13, fontWeight: 700, color, letterSpacing: "0.08em", textTransform: "uppercase" }}>
            STRICT
          </div>
        </div>
      </div>
      <div style={{ marginTop: 12, fontSize: 22, fontWeight: 800, color: THEME.warmWhite }}>{label}</div>
      <div style={{ marginTop: 4, fontSize: 15, color: THEME.mutedSlate, textAlign: "center" }}>{sub}</div>
    </GlassCard>
  );
};

const AnimatedBarRow: React.FC<{
  field: string;
  precision: number;
  recall: number;
  delay: number;
}> = ({ field, precision, recall, delay }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const prog = spring({ frame: Math.max(0, frame - delay), fps, config: { damping: 16, stiffness: 85 } });

  return (
    <GlassCard delay={delay} style={{ padding: "20px 26px" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
        <span style={{ fontSize: 21, fontWeight: 800, color: THEME.warmWhite }}>{field}</span>
        <span style={{ fontFamily: THEME.fontMono, fontSize: 15, color: THEME.amber }}>
          Precision {Math.round(precision * prog)}% • Recall {Math.round(recall * prog)}%
        </span>
      </div>

      {/* Precision Bar */}
      <div style={{ display: "flex", alignItems: "center", gap: 14, marginBottom: 10 }}>
        <span style={{ width: 92, fontSize: 13, fontWeight: 700, color: THEME.emeraldBright }}>PRECISION</span>
        <div style={{ flex: 1, height: 14, borderRadius: 999, backgroundColor: "rgba(250,248,245,0.08)", overflow: "hidden" }}>
          <div
            style={{
              width: `${precision * prog}%`,
              height: "100%",
              background: `linear-gradient(90deg, ${THEME.forestMid}, ${THEME.emeraldBright})`,
              borderRadius: 999,
            }}
          />
        </div>
        <span style={{ width: 48, textAlign: "right", fontWeight: 800, fontSize: 16 }}>{Math.round(precision * prog)}%</span>
      </div>

      {/* Recall Bar */}
      <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
        <span style={{ width: 92, fontSize: 13, fontWeight: 700, color: THEME.amber }}>RECALL</span>
        <div style={{ flex: 1, height: 14, borderRadius: 999, backgroundColor: "rgba(250,248,245,0.08)", overflow: "hidden" }}>
          <div
            style={{
              width: `${recall * prog}%`,
              height: "100%",
              background: `linear-gradient(90deg, ${THEME.orange}, ${THEME.amber})`,
              borderRadius: 999,
            }}
          />
        </div>
        <span style={{ width: 48, textAlign: "right", fontWeight: 800, fontSize: 16 }}>{Math.round(recall * prog)}%</span>
      </div>
    </GlassCard>
  );
};

export const Scene07Metrics: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const badgeOpacity = interpolate(frame, [20, 45], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

  return (
    <AbsoluteFill style={{ padding: "86px 72px 54px" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
        <SectionHeader
          kicker="Honest Benchmark Disclosure"
          title="Early Experimental Measurements on Unseen Retail Photos"
          subtitle="Evaluated under strict character-level matching (labels_Aditi_final.csv) across randomly sampled unseen store photos."
        />
        <div
          style={{
            opacity: badgeOpacity,
            padding: "10px 18px",
            borderRadius: 12,
            backgroundColor: "rgba(245, 158, 11, 0.16)",
            border: `1.5px solid ${THEME.amber}`,
            color: THEME.amber,
            fontSize: 14,
            fontWeight: 800,
            letterSpacing: "0.06em",
            textTransform: "uppercase",
            marginTop: 8,
            whiteSpace: "nowrap",
          }}
        >
          Early Experimental Baseline
        </div>
      </div>

      <div
        style={{
          marginTop: 32,
          display: "grid",
          gridTemplateColumns: "0.95fr 1.05fr",
          gap: 36,
          alignItems: "stretch",
        }}
      >
        {/* Left: Primary Held-Out Gauges + Scan Cohort */}
        <div style={{ display: "flex", flexDirection: "column", gap: 22 }}>
          <div style={{ display: "flex", gap: 22 }}>
            <RadialGauge
              pct={41}
              label="Overall Precision"
              sub="67 / 162 exact matches (0.414)"
              color={THEME.emeraldBright}
              delay={40}
            />
            <RadialGauge
              pct={30}
              label="Overall Recall"
              sub="67 / 221 scoreable fields (0.303)"
              color={THEME.amber}
              delay={75}
            />
          </div>

          <GlassCard delay={120} style={{ padding: "22px 26px", display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 16 }}>
            {[
              { k: "HELD-OUT COHORT", v: "60 Unseen Photos", c: THEME.warmWhite },
              { k: "READABLE FIELDS", v: "224 Field Cells", c: THEME.emeraldBright },
              { k: "BROWSER LATENCY", v: "~15s / Scan", c: THEME.amber },
            ].map((m) => {
              const s = spring({ frame: Math.max(0, frame - 135), fps });
              return (
                <div key={m.k} style={{ textAlign: "center", opacity: s }}>
                  <div style={{ fontSize: 12, fontWeight: 700, letterSpacing: "0.1em", color: THEME.mutedSlate }}>{m.k}</div>
                  <div style={{ marginTop: 6, fontSize: 24, fontWeight: 900, color: m.c }}>{m.v}</div>
                </div>
              );
            })}
          </GlassCard>
        </div>

        {/* Right: Field-Level Bars + Why Decision Support */}
        <div style={{ display: "flex", flexDirection: "column", justifyContent: "space-between", gap: 20 }}>
          <AnimatedBarRow field="Net Quantity (Rule 6)" precision={65} recall={65} delay={175} />
          <AnimatedBarRow field="Manufacturing Date (Rule 6)" precision={62} recall={45} delay={225} />

          <GlassCard delay={280} accent="amber" style={{ padding: "18px 24px" }}>
            <div style={{ fontSize: 16, fontWeight: 800, color: THEME.amber, marginBottom: 6 }}>
              Why These Numbers Are Reported Openly
            </div>
            <div style={{ fontSize: 15, color: THEME.offWhite, lineHeight: 1.48 }}>
              Faint dot-matrix ink, specular pouch glare, and sideways fine print cause missed spans on real packs. That is why every output is framed as{" "}
              <strong>decision support</strong> rather than unverified automation.
            </div>
          </GlassCard>
        </div>
      </div>
    </AbsoluteFill>
  );
};
