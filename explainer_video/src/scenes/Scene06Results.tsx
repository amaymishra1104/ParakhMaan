import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { AlertCircle, Clock, Database, Images } from "lucide-react";
import { GlassCard, SectionHeader } from "../components/GlassCard";
import { THEME } from "../theme";

const HeroGauge: React.FC<{
  pct: number;
  label: string;
  sub: string;
  color: string;
  delay: number;
}> = ({ pct, label, sub, color, delay }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const prog = spring({ frame: Math.max(0, frame - delay), fps, config: { damping: 16, stiffness: 85 } });
  const r = 76;
  const circ = 2 * Math.PI * r;
  const animPct = Math.round(pct * prog);
  const dashOffset = circ * (1 - (pct / 100) * prog);

  return (
    <GlassCard
      delay={delay}
      accent={color === THEME.amber ? "amber" : "emerald"}
      style={{ padding: "24px 20px", display: "flex", flexDirection: "column", alignItems: "center", flex: 1 }}
    >
      <div style={{ position: "relative", width: 180, height: 180, display: "flex", alignItems: "center", justifyContent: "center" }}>
        <svg width="180" height="180" viewBox="0 0 180 180">
          <circle cx="90" cy="90" r={r} fill="none" stroke="rgba(250,248,245,0.1)" strokeWidth="14" />
          <circle
            cx="90"
            cy="90"
            r={r}
            fill="none"
            stroke={color}
            strokeWidth="14"
            strokeLinecap="round"
            strokeDasharray={circ}
            strokeDashoffset={dashOffset}
            transform="rotate(-90 90 90)"
            style={{ filter: `drop-shadow(0 0 12px ${color}66)` }}
          />
        </svg>
        <div style={{ position: "absolute", textAlign: "center" }}>
          <div style={{ fontSize: 44, fontWeight: 900, color: THEME.warmWhite }}>{animPct}%</div>
          <div style={{ fontSize: 12, fontWeight: 800, color, letterSpacing: "0.1em" }}>STRICT</div>
        </div>
      </div>
      <div style={{ marginTop: 10, fontSize: 20, fontWeight: 900, color: THEME.warmWhite, letterSpacing: "0.04em" }}>{label}</div>
      <div style={{ marginTop: 4, fontSize: 14, color: THEME.mutedSlate, textAlign: "center" }}>{sub}</div>
    </GlassCard>
  );
};

const FieldBar: React.FC<{
  title: string;
  precision: number;
  recall: number;
  delay: number;
}> = ({ title, precision, recall, delay }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const prog = spring({ frame: Math.max(0, frame - delay), fps, config: { damping: 16, stiffness: 85 } });

  return (
    <GlassCard delay={delay} style={{ padding: "22px 26px" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14 }}>
        <span style={{ fontSize: 22, fontWeight: 800, color: THEME.warmWhite }}>{title}</span>
        <span style={{ fontFamily: THEME.fontMono, fontSize: 15, fontWeight: 800, color: THEME.amber }}>
          {Math.round(precision * prog)}% Precision / {Math.round(recall * prog)}% Recall
        </span>
      </div>

      <div style={{ display: "flex", alignItems: "center", gap: 14, marginBottom: 12 }}>
        <span style={{ width: 96, fontSize: 13, fontWeight: 800, color: THEME.emeraldBright }}>PRECISION</span>
        <div style={{ flex: 1, height: 15, borderRadius: 999, backgroundColor: "rgba(255,255,255,0.08)", overflow: "hidden" }}>
          <div
            style={{
              width: `${precision * prog}%`,
              height: "100%",
              borderRadius: 999,
              background: `linear-gradient(90deg, ${THEME.forestMid}, ${THEME.emeraldBright})`,
            }}
          />
        </div>
        <span style={{ width: 50, textAlign: "right", fontWeight: 900, fontSize: 17 }}>{Math.round(precision * prog)}%</span>
      </div>

      <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
        <span style={{ width: 96, fontSize: 13, fontWeight: 800, color: THEME.amber }}>RECALL</span>
        <div style={{ flex: 1, height: 15, borderRadius: 999, backgroundColor: "rgba(255,255,255,0.08)", overflow: "hidden" }}>
          <div
            style={{
              width: `${recall * prog}%`,
              height: "100%",
              borderRadius: 999,
              background: `linear-gradient(90deg, ${THEME.orange}, ${THEME.amber})`,
            }}
          />
        </div>
        <span style={{ width: 50, textAlign: "right", fontWeight: 900, fontSize: 17 }}>{Math.round(recall * prog)}%</span>
      </div>
    </GlassCard>
  );
};

export const Scene06Results: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const scanSec = Math.round(interpolate(spring({ frame: Math.max(0, frame - 110), fps, config: { damping: 16 } }), [0, 1], [0, 15]));
  const photosCount = Math.round(interpolate(spring({ frame: Math.max(0, frame - 150), fps, config: { damping: 16 } }), [0, 1], [0, 60]));
  const fieldsCount = Math.round(interpolate(spring({ frame: Math.max(0, frame - 175), fps, config: { damping: 16 } }), [0, 1], [0, 224]));

  return (
    <AbsoluteFill style={{ padding: "84px 72px 52px" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
        <SectionHeader
          kicker="Our Results And Honest Limitations"
          title="Strict Benchmark Evaluation on Unseen Photographs"
          subtitle="Engineering means reporting real, early experimental performance transparently — never inflated claims."
        />
        <div
          style={{
            marginTop: 8,
            padding: "10px 18px",
            borderRadius: 12,
            backgroundColor: "rgba(245, 158, 11, 0.16)",
            border: `1.5px solid ${THEME.amber}`,
            color: THEME.amber,
            fontSize: 14,
            fontWeight: 900,
            letterSpacing: "0.08em",
            whiteSpace: "nowrap",
          }}
        >
          FIRST MEASUREMENT • HONEST BASELINE
        </div>
      </div>

      <div style={{ marginTop: 30, display: "grid", gridTemplateColumns: "1fr 1fr", gap: 36, alignItems: "stretch" }}>
        {/* Left: 41% Precision, 30% Recall, ~15s/scan + 60 Unseen Photos / 224 Readable Fields */}
        <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 0.92fr", gap: 18 }}>
            <HeroGauge pct={41} label="41% PRECISION" sub="Strict exact match" color={THEME.emeraldBright} delay={60} />
            <HeroGauge pct={30} label="30% RECALL" sub="Across all fields" color={THEME.amber} delay={90} />
            <GlassCard delay={110} style={{ padding: "24px 16px", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", textAlign: "center" }}>
              <Clock size={42} color={THEME.orange} />
              <div style={{ marginTop: 14, fontSize: 38, fontWeight: 900, color: THEME.warmWhite }}>~{scanSec}s</div>
              <div style={{ fontSize: 15, fontWeight: 800, color: THEME.orange, letterSpacing: "0.06em", marginTop: 4 }}>
                PER SCAN
              </div>
              <div style={{ fontSize: 13, color: THEME.mutedSlate, marginTop: 4 }}>Standard CPU</div>
            </GlassCard>
          </div>

          {/* Cohort Strip Below: 60 UNSEEN PHOTOS | 224 READABLE FIELDS */}
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 18 }}>
            <GlassCard delay={150} accent="emerald" style={{ padding: "22px 24px", display: "flex", alignItems: "center", gap: 18 }}>
              <Images size={36} color={THEME.emeraldBright} />
              <div>
                <div style={{ fontSize: 32, fontWeight: 900, color: THEME.warmWhite }}>{photosCount} UNSEEN PHOTOS</div>
                <div style={{ fontSize: 14, color: THEME.mutedSlate }}>Held-out evaluation set</div>
              </div>
            </GlassCard>
            <GlassCard delay={175} accent="amber" style={{ padding: "22px 24px", display: "flex", alignItems: "center", gap: 18 }}>
              <Database size={36} color={THEME.amber} />
              <div>
                <div style={{ fontSize: 32, fontWeight: 900, color: THEME.warmWhite }}>{fieldsCount} READABLE FIELDS</div>
                <div style={{ fontSize: 14, color: THEME.mutedSlate }}>Ground-truth annotated cells</div>
              </div>
            </GlassCard>
          </div>
        </div>

        {/* Right: Field-Level Results & Honest Next Priority */}
        <div style={{ display: "flex", flexDirection: "column", justifyContent: "space-between", gap: 18 }}>
          <FieldBar title="Net Quantity" precision={65} recall={65} delay={250} />
          <FieldBar title="Manufacturing Date" precision={62} recall={45} delay={310} />

          <GlassCard delay={380} accent="amber" style={{ padding: "20px 26px" }}>
            <div style={{ display: "flex", alignItems: "center", gap: 10, fontSize: 17, fontWeight: 800, color: THEME.orange }}>
              <AlertCircle size={20} />
              <span>Challenging Fields &amp; Next Engineering Priority</span>
            </div>
            <div style={{ marginTop: 8, fontSize: 16, color: THEME.offWhite, lineHeight: 1.5 }}>
              <strong>Manufacturer info &amp; consumer-care details</strong> remain challenging on dense, curved packs. These are{" "}
              <span style={{ color: THEME.amber, fontWeight: 700 }}>early measurements</span>, not claims of production-ready accuracy — our next focus is extraction reliability and expanding the dataset.
            </div>
          </GlassCard>
        </div>
      </div>
    </AbsoluteFill>
  );
};
