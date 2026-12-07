import React from "react";
import { Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { THEME } from "../theme";

interface ScreenshotFrameProps {
  src: string;
  label: string;
  delay?: number;
  width?: number;
  accentColor?: string;
  zoomScale?: number;
  style?: React.CSSProperties;
}

export const ScreenshotFrame: React.FC<ScreenshotFrameProps> = ({
  src,
  label,
  delay = 0,
  width = 860,
  accentColor = THEME.emeraldGlow,
  zoomScale = 1,
  style = {},
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const local = Math.max(0, frame - delay);
  const prog = spring({ frame: local, fps, config: { damping: 15, stiffness: 105 } });
  const ty = interpolate(prog, [0, 1], [32, 0]);

  return (
    <div
      style={{
        width,
        borderRadius: 18,
        overflow: "hidden",
        backgroundColor: "#0B1221",
        border: `1.5px solid rgba(250, 248, 245, 0.18)`,
        boxShadow: `0 28px 65px rgba(2, 6, 16, 0.72), 0 0 28px ${accentColor}22`,
        opacity: prog,
        transform: `translateY(${ty}px) scale(${interpolate(prog, [0, 1], [0.96, 1])})`,
        ...style,
      }}
    >
      {/* Clean Chrome Top Bar */}
      <div
        style={{
          height: 36,
          padding: "0 16px",
          backgroundColor: "#0F1B33",
          borderBottom: "1px solid rgba(250,248,245,0.1)",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
        }}
      >
        <div style={{ display: "flex", gap: 7, alignItems: "center" }}>
          <span style={{ width: 10, height: 10, borderRadius: "50%", background: "#EF4444" }} />
          <span style={{ width: 10, height: 10, borderRadius: "50%", background: "#F59E0B" }} />
          <span style={{ width: 10, height: 10, borderRadius: "50%", background: "#10B981" }} />
        </div>
        <div
          style={{
            fontFamily: THEME.fontMono,
            fontSize: 12,
            color: THEME.offWhite,
            opacity: 0.85,
          }}
        >
          {label}
        </div>
        <div style={{ width: 40 }} />
      </div>

      <div style={{ overflow: "hidden", backgroundColor: "#ffffff" }}>
        <Img
          src={staticFile(src)}
          style={{
            width: "100%",
            display: "block",
            transform: `scale(${zoomScale})`,
            transformOrigin: "center top",
          }}
        />
      </div>
    </div>
  );
};

