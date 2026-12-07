import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { AlertTriangle, ScanLine } from "lucide-react";
import { THEME } from "../theme";

const MANDATORY_FIELDS = [
  { id: "mrp", label: "MRP", value: "₹ 145.00 (Incl. of all taxes)", delay: 145, state: "normal" as const },
  { id: "qty", label: "Net Quantity", value: "250 g (Net Wt.)", delay: 185, state: "normal" as const },
  { id: "mfg", label: "Manufacturing Date", value: "03 / 2026", delay: 225, state: "blur" as const },
  { id: "exp", label: "Expiry Date", value: "MISSING", delay: 265, state: "missing" as const },
  { id: "mfr", label: "Manufacturer Details", value: "Harvest Foods Pvt. Ltd., Pune", delay: 305, state: "blur" as const },
];

export const Scene01Hook: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  // 0..45: pure black -> subtle spotlight fade in
  const stageReveal = interpolate(frame, [10, 55], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

  // Product 3D rotation: front panel (-135deg) -> slowly rotates to back label (180deg)
  const rotY = interpolate(frame, [12, 135], [-130, 180], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  // Camera zoom towards back label once it faces viewer
  const camScale = interpolate(frame, [125, 215], [0.95, 1.24], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const shiftLeft = interpolate(frame, [155, 220], [0, -230], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  // Text degradation phase (blur + missing)
  const blurAmount = interpolate(frame, [345, 405], [0, 5.5], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const missingProgress = interpolate(frame, [355, 405], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  // Scanning line across package (390..565)
  const scanActive = frame >= 390;
  const scanY = interpolate((frame - 390) % 105, [0, 105], [5, 95], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const orangeAlert = spring({ frame: Math.max(0, frame - 425), fps, config: { damping: 14, stiffness: 110 } });
  const pulse = 0.72 + 0.28 * Math.sin(frame * 0.25);

  const bottomPrompt = interpolate(frame, [210, 240], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#000000",
        fontFamily: THEME.fontSans,
        color: THEME.warmWhite,
        overflow: "hidden",
      }}
    >
      {/* Subtle studio rim spotlight rising out of pure black */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          opacity: stageReveal,
          background:
            "radial-gradient(circle at 42% 48%, rgba(19, 78, 58, 0.24) 0%, rgba(7, 16, 32, 0.45) 45%, #000000 82%)",
        }}
      />

      {/* Top Subtle Hook Tag */}
      <div
        style={{
          position: "absolute",
          top: 38,
          left: 72,
          right: 72,
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          opacity: interpolate(frame, [25, 65], [0, 0.88], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }),
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <span
            style={{
              width: 9,
              height: 9,
              borderRadius: "50%",
              backgroundColor: scanActive ? THEME.orange : THEME.emeraldBright,
              boxShadow: `0 0 12px ${scanActive ? THEME.orange : THEME.emeraldBright}`,
            }}
          />
          <span style={{ fontSize: 15, fontWeight: 700, letterSpacing: "0.14em", color: THEME.offWhite }}>
            PARAKHMAAN • FROM PACK TO PROOF
          </span>
        </div>
        <span style={{ fontSize: 14, fontWeight: 600, letterSpacing: "0.1em", color: THEME.amber }}>
          SMART INDIA HACKATHON 2026 | SIH26034
        </span>
      </div>

      {/* Main Centered -> Left-Shifted 3D Packaged Food Product */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          perspective: 1600,
          opacity: stageReveal,
          transform: `translateX(${shiftLeft}px) scale(${camScale})`,
        }}
      >
        <div
          style={{
            width: 390,
            height: 510,
            position: "relative",
            transformStyle: "preserve-3d",
            transform: `rotateY(${rotY}deg) rotateX(4deg)`,
          }}
        >
          {/* FRONT OF PACKAGED FOOD PRODUCT */}
          <div
            style={{
              position: "absolute",
              inset: 0,
              backfaceVisibility: "hidden",
              borderRadius: 22,
              background: "linear-gradient(155deg, #164E3B 0%, #0A2E23 58%, #071915 100%)",
              border: `2.5px solid rgba(245, 158, 11, 0.65)`,
              boxShadow: "0 30px 75px rgba(0,0,0,0.85)",
              padding: 32,
              display: "flex",
              flexDirection: "column",
              justifyContent: "space-between",
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <span
                style={{
                  padding: "5px 12px",
                  borderRadius: 6,
                  backgroundColor: THEME.amber,
                  color: THEME.navyDeep,
                  fontSize: 13,
                  fontWeight: 900,
                  letterSpacing: "0.08em",
                }}
              >
                100% WHOLE GRAIN
              </span>
              {/* Veg mark */}
              <div
                style={{
                  width: 26,
                  height: 26,
                  border: "2.5px solid #22C55E",
                  borderRadius: 4,
                  backgroundColor: "#FAF8F5",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                }}
              >
                <div style={{ width: 12, height: 12, borderRadius: "50%", backgroundColor: "#16A34A" }} />
              </div>
            </div>

            <div style={{ textAlign: "center" }}>
              <div style={{ fontSize: 15, fontWeight: 700, letterSpacing: "0.2em", color: THEME.amber }}>
                DESI HARVEST
              </div>
              <div style={{ fontSize: 42, fontWeight: 900, lineHeight: 1.05, color: THEME.warmWhite, marginTop: 8 }}>
                MASALA OATS
              </div>
              <div style={{ fontSize: 16, color: THEME.emeraldBright, marginTop: 8, fontWeight: 600 }}>
                Spiced Classic Savoury Mix
              </div>
              {/* Stylized bowl artwork */}
              <div
                style={{
                  margin: "28px auto 0",
                  width: 175,
                  height: 175,
                  borderRadius: "50%",
                  background: "radial-gradient(circle at 40% 35%, #F59E0B, #B45309 68%, #78350F 100%)",
                  border: "6px solid rgba(250,248,245,0.22)",
                  boxShadow: "0 14px 36px rgba(0,0,0,0.5)",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  fontSize: 14,
                  fontWeight: 800,
                  color: "#FFFBEB",
                  letterSpacing: "0.1em",
                }}
              >
                PACKAGED FOOD
              </div>
            </div>

            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", borderTop: "1px solid rgba(255,255,255,0.18)", paddingTop: 14 }}>
              <span style={{ fontSize: 14, fontWeight: 700, color: THEME.offWhite }}>NET WT. 250 g</span>
              <span style={{ fontSize: 14, fontWeight: 700, color: THEME.amber }}>FRONT PANEL</span>
            </div>
          </div>

          {/* RIGHT SIDE SPINE FOR 3D DEPTH */}
          <div
            style={{
              position: "absolute",
              top: 8,
              bottom: 8,
              right: -28,
              width: 56,
              background: "linear-gradient(180deg, #0D382B, #061A14)",
              transform: "rotateY(90deg)",
              borderRadius: 6,
              border: "1px solid rgba(245,158,11,0.3)",
            }}
          />

          {/* BACK STATUTORY LABEL OF PACKAGED FOOD PRODUCT */}
          <div
            style={{
              position: "absolute",
              inset: 0,
              backfaceVisibility: "hidden",
              transform: "rotateY(180deg)",
              borderRadius: 22,
              backgroundColor: "#FAF6EE",
              color: "#111827",
              border: `3px solid ${scanActive ? THEME.orange : "#D97706"}`,
              boxShadow: scanActive
                ? `0 25px 70px rgba(0,0,0,0.85), 0 0 40px rgba(249, 115, 22, 0.35)`
                : "0 25px 70px rgba(0,0,0,0.85)",
              padding: "22px 24px",
              display: "flex",
              flexDirection: "column",
              justifyContent: "space-between",
              overflow: "hidden",
            }}
          >
            <div>
              <div
                style={{
                  fontSize: 12,
                  fontWeight: 800,
                  letterSpacing: "0.12em",
                  color: "#065F46",
                  borderBottom: "2px solid #065F46",
                  paddingBottom: 6,
                  display: "flex",
                  justifyContent: "space-between",
                }}
              >
                <span>MANDATORY DECLARATIONS</span>
                <span>FSSAI: 10019022009412</span>
              </div>

              {/* Declaration Rows on Package Label */}
              <div style={{ marginTop: 14, display: "flex", flexDirection: "column", gap: 11 }}>
                {/* MRP */}
                <div
                  style={{
                    padding: "8px 10px",
                    borderRadius: 8,
                    backgroundColor: frame >= 145 ? "rgba(16, 185, 129, 0.12)" : "transparent",
                    border: frame >= 145 ? "1.5px solid #059669" : "1px solid #E5E7EB",
                  }}
                >
                  <div style={{ fontSize: 10, fontWeight: 800, color: "#4B5563" }}>MRP (INCL. OF ALL TAXES)</div>
                  <div style={{ fontSize: 18, fontWeight: 900, color: "#111827" }}>₹ 145.00</div>
                </div>

                {/* Net Quantity */}
                <div
                  style={{
                    padding: "8px 10px",
                    borderRadius: 8,
                    backgroundColor: frame >= 185 ? "rgba(16, 185, 129, 0.12)" : "transparent",
                    border: frame >= 185 ? "1.5px solid #059669" : "1px solid #E5E7EB",
                  }}
                >
                  <div style={{ fontSize: 10, fontWeight: 800, color: "#4B5563" }}>NET QUANTITY</div>
                  <div style={{ fontSize: 17, fontWeight: 900, color: "#111827" }}>250 g</div>
                </div>

                {/* Manufacturing Date -> BLURS */}
                <div
                  style={{
                    padding: "8px 10px",
                    borderRadius: 8,
                    backgroundColor: frame >= 355 ? "rgba(245, 158, 11, 0.14)" : frame >= 225 ? "rgba(16, 185, 129, 0.12)" : "transparent",
                    border: frame >= 355 ? "1.5px solid #D97706" : frame >= 225 ? "1.5px solid #059669" : "1px solid #E5E7EB",
                  }}
                >
                  <div style={{ fontSize: 10, fontWeight: 800, color: "#4B5563" }}>MANUFACTURING DATE</div>
                  <div
                    style={{
                      fontSize: 15,
                      fontWeight: 800,
                      color: "#111827",
                      fontFamily: THEME.fontMono,
                      filter: `blur(${blurAmount}px)`,
                      opacity: interpolate(blurAmount, [0, 5.5], [1, 0.52]),
                    }}
                  >
                    PKD: 03/2026 BATCH A24
                  </div>
                </div>

                {/* Expiry Date -> MISSING & HIGHLIGHTED IN ORANGE */}
                <div
                  style={{
                    padding: "9px 10px",
                    borderRadius: 8,
                    backgroundColor:
                      missingProgress > 0.3
                        ? `rgba(249, 115, 22, ${0.22 * pulse})`
                        : frame >= 265
                        ? "rgba(16, 185, 129, 0.12)"
                        : "transparent",
                    border:
                      missingProgress > 0.3
                        ? `2.5px solid ${THEME.orange}`
                        : frame >= 265
                        ? "1.5px solid #059669"
                        : "1px solid #E5E7EB",
                    boxShadow: missingProgress > 0.3 ? `0 0 18px rgba(249, 115, 22, ${0.55 * pulse})` : "none",
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <span style={{ fontSize: 10, fontWeight: 800, color: missingProgress > 0.3 ? "#C2410C" : "#4B5563" }}>
                      EXPIRY / USE BY DATE
                    </span>
                    {missingProgress > 0.3 && (
                      <span
                        style={{
                          fontSize: 9.5,
                          fontWeight: 900,
                          color: "#FFF",
                          backgroundColor: THEME.orange,
                          padding: "2px 6px",
                          borderRadius: 4,
                        }}
                      >
                        MISSING!
                      </span>
                    )}
                  </div>
                  <div style={{ fontSize: 15, fontWeight: 800, color: "#111827", fontFamily: THEME.fontMono, marginTop: 2 }}>
                    {missingProgress > 0.4 ? (
                      <span style={{ color: "#EA580C", letterSpacing: "0.08em" }}>[ BLANK / NOT PRINTED ]</span>
                    ) : (
                      "USE BY: 02/2027"
                    )}
                  </div>
                </div>

                {/* Manufacturer Details -> BLURS */}
                <div
                  style={{
                    padding: "8px 10px",
                    borderRadius: 8,
                    backgroundColor: frame >= 355 ? "rgba(245, 158, 11, 0.14)" : frame >= 305 ? "rgba(16, 185, 129, 0.12)" : "transparent",
                    border: frame >= 355 ? "1.5px solid #D97706" : frame >= 305 ? "1.5px solid #059669" : "1px solid #E5E7EB",
                  }}
                >
                  <div style={{ fontSize: 10, fontWeight: 800, color: "#4B5563" }}>MANUFACTURED & PACKED BY</div>
                  <div
                    style={{
                      fontSize: 12.5,
                      fontWeight: 700,
                      color: "#111827",
                      lineHeight: 1.3,
                      filter: `blur(${blurAmount * 0.85}px)`,
                      opacity: interpolate(blurAmount, [0, 5.5], [1, 0.55]),
                    }}
                  >
                    Harvest Foods India Pvt. Ltd., Plot 42, MIDC Pune - 411019
                  </div>
                </div>
              </div>
            </div>

            {/* Barcode footer */}
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", borderTop: "1px solid #D1D5DB", paddingTop: 10 }}>
              <div style={{ display: "flex", gap: 2, height: 26, alignItems: "flex-end" }}>
                {[3, 1, 2, 4, 1, 2, 3, 1, 4, 2, 1, 3, 2, 1, 3, 2, 4, 1, 2].map((w, idx) => (
                  <div key={idx} style={{ width: w * 2, height: "100%", backgroundColor: "#111827" }} />
                ))}
              </div>
              <span style={{ fontSize: 10, fontWeight: 700, color: "#6B7280", fontFamily: THEME.fontMono }}>
                8 906012 440219
              </span>
            </div>

            {/* Scanning Laser Line across package */}
            {scanActive && (
              <div
                style={{
                  position: "absolute",
                  left: 0,
                  right: 0,
                  top: `${scanY}%`,
                  height: 5,
                  background: `linear-gradient(90deg, transparent, ${THEME.orange}, #FFFFFF, ${THEME.orange}, transparent)`,
                  boxShadow: `0 0 22px ${THEME.orange}, 0 0 42px ${THEME.amber}`,
                  zIndex: 10,
                }}
              />
            )}
          </div>
        </div>
      </div>

      {/* Right Side Callout Panel: Mandatory Declarations Appearing One-by-One */}
      <div
        style={{
          position: "absolute",
          right: 88,
          top: 170,
          width: 620,
          display: "flex",
          flexDirection: "column",
          gap: 16,
          opacity: interpolate(frame, [135, 165], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }),
        }}
      >
        <div
          style={{
            fontSize: 14,
            fontWeight: 800,
            letterSpacing: "0.14em",
            color: scanActive ? THEME.orange : THEME.emeraldBright,
            display: "flex",
            alignItems: "center",
            gap: 10,
            marginBottom: 4,
          }}
        >
          <ScanLine size={18} />
          <span>{scanActive ? "AUTOMATED SCAN CHECKING MANDATORY FIELDS" : "MANDATORY LABEL DECLARATIONS"}</span>
        </div>

        {MANDATORY_FIELDS.map((item) => {
          const itemProg = spring({ frame: Math.max(0, frame - item.delay), fps, config: { damping: 15, stiffness: 115 } });
          const isDegraded = frame >= 360 && item.state !== "normal";
          const isMissing = frame >= 360 && item.state === "missing";
          const isBlurred = frame >= 360 && item.state === "blur";

          const borderCol = isMissing
            ? THEME.orange
            : isBlurred
            ? THEME.amber
            : "rgba(16, 185, 129, 0.45)";

          return (
            <div
              key={item.id}
              style={{
                opacity: itemProg,
                transform: `translateX(${interpolate(itemProg, [0, 1], [36, 0])}px)`,
                padding: "16px 22px",
                borderRadius: 14,
                backgroundColor: isMissing ? "rgba(249, 115, 22, 0.16)" : "rgba(15, 29, 54, 0.85)",
                border: `1.5px solid ${borderCol}`,
                boxShadow: isMissing ? `0 0 26px rgba(249, 115, 22, ${0.35 * pulse})` : THEME.shadowCard,
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
              }}
            >
              <div>
                <div style={{ fontSize: 13, fontWeight: 800, letterSpacing: "0.08em", color: isMissing ? THEME.orange : THEME.mutedSlate }}>
                  {item.label.toUpperCase()}
                </div>
                <div
                  style={{
                    marginTop: 4,
                    fontSize: 20,
                    fontWeight: 700,
                    color: isMissing ? THEME.orange : THEME.warmWhite,
                    filter: isBlurred ? `blur(${blurAmount * 0.55}px)` : "none",
                  }}
                >
                  {isMissing ? "Declaration Missing on Pack" : item.value}
                </div>
              </div>

              {isDegraded && (
                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: 6,
                    padding: "6px 12px",
                    borderRadius: 999,
                    backgroundColor: isMissing ? THEME.orange : "rgba(245, 158, 11, 0.2)",
                    color: isMissing ? "#000000" : THEME.amber,
                    fontSize: 12,
                    fontWeight: 900,
                    letterSpacing: "0.06em",
                    opacity: orangeAlert,
                  }}
                >
                  <AlertTriangle size={14} />
                  <span>{isMissing ? "MISSING" : "BLURRED"}</span>
                </div>
              )}
            </div>
          );
        })}

        {/* Bottom Question Banner */}
        <div
          style={{
            marginTop: 10,
            opacity: bottomPrompt,
            padding: "16px 22px",
            borderRadius: 14,
            backgroundColor: "rgba(7, 16, 32, 0.9)",
            border: `1px solid ${THEME.borderSubtle}`,
            fontSize: 19,
            fontWeight: 600,
            color: THEME.offWhite,
            lineHeight: 1.4,
          }}
        >
          Present? Readable? Compliant with the law?{" "}
          <span style={{ color: THEME.orange, fontWeight: 800 }}>Manual checking isn&apos;t always easy.</span>
        </div>
      </div>
    </AbsoluteFill>
  );
};
