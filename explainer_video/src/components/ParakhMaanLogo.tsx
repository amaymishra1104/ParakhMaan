import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { THEME } from "../theme";

interface ParakhMaanLogoProps {
  scale?: number;
  startFrame?: number;
}

export const ParakhMaanLogo: React.FC<ParakhMaanLogoProps> = ({
  scale = 1,
  startFrame = 0,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const local = Math.max(0, frame - startFrame);

  const ringProgress = spring({
    frame: local,
    fps,
    config: { damping: 14, stiffness: 90 },
  });

  const shieldScale = spring({
    frame: Math.max(0, local - 6),
    fps,
    config: { damping: 12, stiffness: 120 },
  });

  const flareX = interpolate(local, [18, 44], [-180, 220], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const reticleRot = interpolate(local, [0, 90], [0, 45]);

  return (
    <div
      style={{
        position: "relative",
        width: 170 * scale,
        height: 170 * scale,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        transform: `scale(${scale})`,
      }}
    >
      {/* Glowing Outer Halo */}
      <div
        style={{
          position: "absolute",
          inset: -16,
          borderRadius: "50%",
          background: `radial-gradient(circle, rgba(16,185,129,0.28) 0%, rgba(245,158,11,0.12) 48%, transparent 72%)`,
          opacity: ringProgress,
          filter: "blur(10px)",
        }}
      />

      <svg width="170" height="170" viewBox="0 0 170 170" style={{ overflow: "visible" }}>
        <defs>
          <linearGradient id="pmShieldGrad" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor={THEME.forestMid} />
            <stop offset="55%" stopColor="#0E6B4E" />
            <stop offset="100%" stopColor={THEME.navyCard} />
          </linearGradient>
          <linearGradient id="pmAmberStroke" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor={THEME.amber} />
            <stop offset="100%" stopColor={THEME.emeraldBright} />
          </linearGradient>
          <clipPath id="pmShieldClip">
            <path d="M85 18 L142 38 V84 C142 119 117 143 85 155 C53 143 28 119 28 84 V38 Z" />
          </clipPath>
        </defs>

        {/* Rotating Metrology Vernier Reticle */}
        <g transform={`translate(85,85) rotate(${reticleRot}) translate(-85,-85)`} opacity={ringProgress * 0.8}>
          <circle
            cx="85"
            cy="85"
            r="77"
            fill="none"
            stroke="url(#pmAmberStroke)"
            strokeWidth="2"
            strokeDasharray="10 8"
          />
          <circle cx="85" cy="85" r="68" fill="none" stroke="rgba(250,248,245,0.22)" strokeWidth="1" />
        </g>

        {/* Main Shield Emblem */}
        <g
          transform={`translate(85,85) scale(${shieldScale}) translate(-85,-85)`}
          style={{ filter: "drop-shadow(0 16px 28px rgba(0,0,0,0.6))" }}
        >
          <path
            d="M85 18 L142 38 V84 C142 119 117 143 85 155 C53 143 28 119 28 84 V38 Z"
            fill="url(#pmShieldGrad)"
            stroke="url(#pmAmberStroke)"
            strokeWidth="3.5"
          />

          {/* Precision Checkmark + Scan Crosshair */}
          <path
            d="M58 88 L77 107 L114 66"
            fill="none"
            stroke={THEME.warmWhite}
            strokeWidth="8.5"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <circle cx="85" cy="48" r="4.5" fill={THEME.amber} />

          {/* Sweeping Specular Light Sheen */}
          <g clipPath="url(#pmShieldClip)">
            <rect
              x={flareX}
              y="-20"
              width="38"
              height="220"
              fill="rgba(255,255,255,0.26)"
              transform="rotate(24 85 85)"
            />
          </g>
        </g>
      </svg>
    </div>
  );
};

