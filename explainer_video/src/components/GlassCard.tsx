import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { THEME } from "../theme";

interface GlassCardProps {
  children: React.ReactNode;
  delay?: number;
  style?: React.CSSProperties;
  accent?: "none" | "emerald" | "amber" | "crimson";
}

export const GlassCard: React.FC<GlassCardProps> = ({
  children,
  delay = 0,
  style = {},
  accent = "none",
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const local = Math.max(0, frame - delay);

  const prog = spring({
    frame: local,
    fps,
    config: { damping: 16, stiffness: 110 },
  });

  const y = interpolate(prog, [0, 1], [24, 0]);
  const borderColor =
    accent === "emerald"
      ? "rgba(16, 185, 129, 0.45)"
      : accent === "amber"
      ? "rgba(245, 158, 11, 0.50)"
      : accent === "crimson"
      ? "rgba(239, 68, 68, 0.50)"
      : THEME.borderSubtle;

  return (
    <div
      style={{
        backgroundColor: THEME.navyGlass,
        backdropFilter: "blur(16px)",
        border: `1.5px solid ${borderColor}`,
        borderRadius: 20,
        boxShadow: THEME.shadowCard,
        opacity: prog,
        transform: `translateY(${y}px)`,
        ...style,
      }}
    >
      {children}
    </div>
  );
};

export const SectionHeader: React.FC<{
  kicker: string;
  title: string;
  subtitle?: string;
  kickerColor?: string;
  delay?: number;
}> = ({ kicker, title, subtitle, kickerColor = THEME.amber, delay = 0 }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const local = Math.max(0, frame - delay);
  const prog = spring({ frame: local, fps, config: { damping: 18, stiffness: 115 } });
  const x = interpolate(prog, [0, 1], [-24, 0]);

  return (
    <div style={{ opacity: prog, transform: `translateX(${x}px)` }}>
      <div
        style={{
          fontSize: 15,
          fontWeight: 700,
          letterSpacing: "0.14em",
          textTransform: "uppercase",
          color: kickerColor,
          marginBottom: 8,
        }}
      >
        {kicker}
      </div>
      <div
        style={{
          fontSize: 44,
          fontWeight: 800,
          lineHeight: 1.12,
          letterSpacing: "-0.02em",
          color: THEME.warmWhite,
        }}
      >
        {title}
      </div>
      {subtitle && (
        <div
          style={{
            marginTop: 10,
            fontSize: 20,
            lineHeight: 1.45,
            color: THEME.mutedSlate,
            maxWidth: 880,
          }}
        >
          {subtitle}
        </div>
      )}
    </div>
  );
};

