import React from "react";
import { AbsoluteFill, Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { AlertCircle, Check, ClipboardList, Clock, Search, X } from "lucide-react";
import { GlassCard, SectionHeader } from "../components/GlassCard";
import { THEME } from "../theme";

interface ShelfProduct {
  id: string;
  brand: string;
  name: string;
  color: string;
  accent: string;
  issueTitle: string;
  issueDetail: string;
  focusStart: number;
  focusEnd: number;
  usePhoto?: string;
}

const SHELF_PRODUCTS: ShelfProduct[] = [
  {
    id: "p1",
    brand: "GOLDEN CRISP",
    name: "Spiced Potato Chips",
    color: "#7C2D12",
    accent: "#F97316",
    issueTitle: "Missing MRP",
    issueDetail: "No maximum retail price printed on pack",
    focusStart: 50,
    focusEnd: 135,
  },
  {
    id: "p2",
    brand: "ROYAL GRAIN",
    name: "Whole Wheat Biscuits",
    color: "#1E3A8A",
    accent: "#F59E0B",
    issueTitle: "Incorrectly Placed Declarations",
    issueDetail: "Hidden on bottom seam instead of Display Panel",
    focusStart: 135,
    focusEnd: 220,
  },
  {
    id: "p3",
    brand: "GO CHEESE",
    name: "Processed Pizza Block",
    color: "#92400E",
    accent: "#FBBF24",
    issueTitle: "Unreadable Text",
    issueDetail: "Faint dot-matrix ink & low contrast stamps",
    focusStart: 220,
    focusEnd: 305,
    usePhoto: "assets/pack_back_5415.jpg",
  },
  {
    id: "p4",
    brand: "PURE VALLEY",
    name: "Roasted Masala Mix",
    color: "#064E3B",
    accent: "#34D399",
    issueTitle: "Missing Consumer-Care Info",
    issueDetail: "No helpline phone or email under Rule 6(2)",
    focusStart: 305,
    focusEnd: 390,
  },
];

export const Scene02Problem: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  // Phase 1: Retail Shelf & Zoom Highlights (0..405)
  // Phase 2: Inspector Manual Checking + Stacking Boxes + Clock (390..726)
  const phase2Blend = interpolate(frame, [385, 420], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const phase1Opacity = 1 - phase2Blend;

  // Shelf conveyor movement across x
  const shelfShift = interpolate(frame, [0, 390], [160, -320], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  // Active zoomed issue
  const activeIdx = SHELF_PRODUCTS.findIndex((p) => frame >= p.focusStart && frame < p.focusEnd);
  const currentIssue = activeIdx >= 0 ? SHELF_PRODUCTS[activeIdx] : SHELF_PRODUCTS[0];

  // Phase 2 animations
  const p2Local = Math.max(0, frame - 395);
  const stackCount = Math.min(6, Math.floor(p2Local / 36) + 1);
  const minuteDeg = p2Local * 7.5;
  const hourDeg = p2Local * 0.9;
  const elapsedMins = Math.min(48, Math.floor(p2Local / 6));
  const elapsedSecs = (p2Local * 9) % 60;

  return (
    <AbsoluteFill style={{ padding: "86px 72px 54px" }}>
      <SectionHeader
        kicker="Understanding The Problem • PC Rules 2011"
        title={
          phase2Blend < 0.5
            ? "Mandatory Declarations Must Match Prescribed Size & Location"
            : "Manual Verification Is Slow, Inconsistent & Hard to Document"
        }
        subtitle={
          phase2Blend < 0.5
            ? "Under the Legal Metrology (Packaged Commodities) Rules, 2011, pricing, quantity, dates, manufacturer & consumer-care info are compulsory."
            : "Inspectors face growing stacks of products while trying to produce clear, defensible evidence."
        }
      />

      {/* PHASE 1: RETAIL SHELF + ZOOMED LABEL CALLOUTS */}
      {phase1Opacity > 0.01 && (
        <div
          style={{
            position: "absolute",
            left: 72,
            right: 72,
            top: 235,
            bottom: 58,
            opacity: phase1Opacity,
            display: "flex",
            flexDirection: "column",
            justifyContent: "space-between",
          }}
        >
          {/* Retail Shelf Track */}
          <div
            style={{
              position: "relative",
              height: 365,
              borderRadius: 22,
              background: "linear-gradient(180deg, rgba(15, 29, 54, 0.85) 0%, rgba(9, 19, 38, 0.96) 100%)",
              border: `1.5px solid ${THEME.borderSubtle}`,
              overflow: "hidden",
              boxShadow: THEME.shadowHeavy,
              display: "flex",
              alignItems: "center",
            }}
          >
            {/* Shelf Rail & Price Strip */}
            <div
              style={{
                position: "absolute",
                left: 0,
                right: 0,
                bottom: 24,
                height: 22,
                background: "linear-gradient(180deg, #334155, #1E293B)",
                borderTop: "2px solid #64748B",
                borderBottom: "3px solid #0F172A",
              }}
            />

            {/* Moving Packages on Shelf */}
            <div
              style={{
                display: "flex",
                gap: 64,
                paddingLeft: 140,
                transform: `translateX(${shelfShift}px)`,
                alignItems: "flex-end",
                marginBottom: 20,
              }}
            >
              {SHELF_PRODUCTS.map((prod, idx) => {
                const isFocused = frame >= prod.focusStart && frame < prod.focusEnd;
                const zoomScale = isFocused ? 1.14 : 0.94;
                return (
                  <div
                    key={prod.id}
                    style={{
                      width: 280,
                      height: 278,
                      borderRadius: 18,
                      background: `linear-gradient(155deg, ${prod.color}, #091326)`,
                      border: `2.5px solid ${isFocused ? THEME.orange : "rgba(250,248,245,0.2)"}`,
                      boxShadow: isFocused
                        ? `0 22px 50px rgba(0,0,0,0.75), 0 0 32px rgba(249, 115, 22, 0.45)`
                        : "0 16px 35px rgba(0,0,0,0.5)",
                      transform: `scale(${zoomScale}) translateY(${isFocused ? -12 : 0}px)`,
                      padding: 18,
                      display: "flex",
                      flexDirection: "column",
                      justifyContent: "space-between",
                      position: "relative",
                      flexShrink: 0,
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <span style={{ fontSize: 11, fontWeight: 800, letterSpacing: "0.12em", color: prod.accent }}>
                        {prod.brand}
                      </span>
                      <span
                        style={{
                          padding: "3px 8px",
                          borderRadius: 6,
                          fontSize: 10.5,
                          fontWeight: 800,
                          backgroundColor: isFocused ? THEME.orange : "rgba(255,255,255,0.12)",
                          color: isFocused ? "#000" : THEME.offWhite,
                        }}
                      >
                        SKU #{idx + 1}
                      </span>
                    </div>

                    {prod.usePhoto ? (
                      <div
                        style={{
                          height: 132,
                          borderRadius: 10,
                          overflow: "hidden",
                          border: `1.5px solid ${isFocused ? THEME.orange : "rgba(255,255,255,0.2)"}`,
                          position: "relative",
                        }}
                      >
                        <Img
                          src={staticFile(prod.usePhoto)}
                          style={{
                            width: "100%",
                            height: "100%",
                            objectFit: "cover",
                            filter: isFocused ? "blur(1.8px) contrast(1.1)" : "none",
                          }}
                        />
                        {isFocused && (
                          <div
                            style={{
                              position: "absolute",
                              inset: 8,
                              border: `2px dashed ${THEME.orange}`,
                              borderRadius: 6,
                            }}
                          />
                        )}
                      </div>
                    ) : (
                      <div
                        style={{
                          height: 132,
                          borderRadius: 10,
                          backgroundColor: "#FAF6EE",
                          color: "#111827",
                          padding: "10px 12px",
                          display: "flex",
                          flexDirection: "column",
                          justifyContent: "space-between",
                          border: `2px solid ${isFocused ? THEME.orange : "#CBD5E1"}`,
                        }}
                      >
                        <div style={{ fontSize: 13, fontWeight: 900 }}>{prod.name}</div>
                        <div style={{ fontSize: 10.5, fontFamily: THEME.fontMono, color: "#475569", lineHeight: 1.45 }}>
                          {idx === 0 && (
                            <>
                              <div>Net Qty: 200 g | Mfg: 04/2026</div>
                              <div style={{ color: "#EA580C", fontWeight: 900, backgroundColor: "#FFEDD5", padding: "2px 4px", marginTop: 3 }}>
                                MRP: [ NOT PRINTED ]
                              </div>
                            </>
                          )}
                          {idx === 1 && (
                            <>
                              <div>MRP: ₹ 60.00 | Net Qty: 150 g</div>
                              <div style={{ color: "#D97706", fontWeight: 900, fontSize: 9, marginTop: 4, transform: "rotate(-3deg)" }}>
                                *Declaration folded under bottom flap*
                              </div>
                            </>
                          )}
                          {idx === 3 && (
                            <>
                              <div>MRP: ₹ 95.00 | Net Qty: 100 g</div>
                              <div style={{ color: "#EA580C", fontWeight: 900, backgroundColor: "#FFEDD5", padding: "2px 4px", marginTop: 3 }}>
                                CONSUMER CARE: MISSING
                              </div>
                            </>
                          )}
                        </div>
                      </div>
                    )}

                    <div
                      style={{
                        fontSize: 13,
                        fontWeight: 800,
                        color: isFocused ? THEME.orange : THEME.offWhite,
                        display: "flex",
                        alignItems: "center",
                        gap: 6,
                      }}
                    >
                      <AlertCircle size={15} />
                      <span>{prod.issueTitle}</span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* 4-Card Issue Strip Highlighting Active Zoom */}
          <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 20 }}>
            {SHELF_PRODUCTS.map((p) => {
              const active = p.id === currentIssue.id;
              return (
                <GlassCard
                  key={p.id}
                  delay={10}
                  accent={active ? "amber" : "none"}
                  style={{
                    padding: "18px 20px",
                    borderColor: active ? THEME.orange : THEME.borderSubtle,
                    backgroundColor: active ? "rgba(249, 115, 22, 0.14)" : THEME.navyGlass,
                    transform: active ? "translateY(-6px)" : "none",
                  }}
                >
                  <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                    <Search size={18} color={active ? THEME.orange : THEME.mutedSlate} />
                    <span style={{ fontSize: 16, fontWeight: 800, color: active ? THEME.orange : THEME.warmWhite }}>
                      {p.issueTitle}
                    </span>
                  </div>
                  <div style={{ marginTop: 8, fontSize: 14, color: THEME.offWhite, lineHeight: 1.4 }}>{p.issueDetail}</div>
                </GlassCard>
              );
            })}
          </div>
        </div>
      )}

      {/* PHASE 2: INSPECTOR MANUAL CHECKING + BUILDING STACK + CLOCK */}
      {phase2Blend > 0.01 && (
        <div
          style={{
            position: "absolute",
            left: 72,
            right: 72,
            top: 235,
            bottom: 58,
            opacity: phase2Blend,
            display: "grid",
            gridTemplateColumns: "1.12fr 0.88fr",
            gap: 36,
            alignItems: "stretch",
          }}
        >
          {/* Left: Inspector Workstation & Manual Paper Checklist */}
          <GlassCard accent="amber" style={{ padding: 28, display: "flex", flexDirection: "column", justifyContent: "space-between" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                <ClipboardList size={26} color={THEME.amber} />
                <span style={{ fontSize: 22, fontWeight: 800, color: THEME.warmWhite }}>
                  Manual Field Inspection Desk
                </span>
              </div>
              <span
                style={{
                  padding: "6px 14px",
                  borderRadius: 999,
                  backgroundColor: "rgba(239, 68, 68, 0.16)",
                  border: `1px solid ${THEME.crimson}`,
                  color: THEME.crimson,
                  fontSize: 13,
                  fontWeight: 800,
                }}
              >
                MANUAL BOTTLENECK
              </span>
            </div>

            {/* Illustrated Inspector + Magnifying Glass + Checklist */}
            <div style={{ display: "grid", gridTemplateColumns: "0.9fr 1.1fr", gap: 24, alignItems: "center", margin: "14px 0" }}>
              {/* SVG Inspector + Desk + Package */}
              <div
                style={{
                  height: 330,
                  borderRadius: 16,
                  backgroundColor: "rgba(7, 16, 32, 0.78)",
                  border: `1px solid ${THEME.borderSubtle}`,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  position: "relative",
                  overflow: "hidden",
                }}
              >
                <svg width="320" height="300" viewBox="0 0 320 300">
                  {/* Inspector Silhouette */}
                  <circle cx="120" cy="72" r="30" fill="#1E3A5F" stroke={THEME.amber} strokeWidth="2.5" />
                  <path d="M70 165 C70 120 170 120 170 165 L178 210 L62 210 Z" fill="#163254" stroke={THEME.offWhite} strokeWidth="2" />
                  {/* Desk */}
                  <rect x="20" y="210" width="280" height="18" rx="6" fill="#334155" />
                  {/* Package under review */}
                  <rect x="175" y="148" width="94" height="62" rx="8" fill="#B45309" stroke={THEME.amber} strokeWidth="2.5" />
                  <rect x="188" y="160" width="68" height="36" rx="4" fill="#FAF6EE" />
                  {/* Magnifying glass moving slightly */}
                  <g transform={`translate(${162 + Math.sin(p2Local * 0.12) * 14}, ${135 + Math.cos(p2Local * 0.1) * 8})`}>
                    <circle cx="35" cy="35" r="24" fill="rgba(16, 185, 129, 0.18)" stroke={THEME.emeraldBright} strokeWidth="4" />
                    <line x1="52" y1="52" x2="72" y2="72" stroke={THEME.amber} strokeWidth="6" strokeLinecap="round" />
                  </g>
                </svg>
              </div>

              {/* Manual Checklist Rows */}
              <div style={{ display: "flex", flexDirection: "column", gap: 11 }}>
                {[
                  { item: "MRP Declaration", status: "done", delay: 20 },
                  { item: "Net Quantity & Units", status: "done", delay: 70 },
                  { item: "Mfg. & Expiry Dates", status: "slow", delay: 120 },
                  { item: "Manufacturer Details", status: "slow", delay: 170 },
                  { item: "Consumer Care & Font Size", status: "fail", delay: 220 },
                ].map((row) => {
                  const rowP = spring({ frame: Math.max(0, p2Local - row.delay), fps, config: { damping: 16 } });
                  const col = row.status === "done" ? THEME.emeraldBright : row.status === "slow" ? THEME.amber : THEME.crimson;
                  return (
                    <div
                      key={row.item}
                      style={{
                        opacity: 0.45 + 0.55 * rowP,
                        padding: "11px 16px",
                        borderRadius: 10,
                        backgroundColor: "rgba(7, 16, 32, 0.8)",
                        border: `1px solid ${col}66`,
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                      }}
                    >
                      <span style={{ fontSize: 16, fontWeight: 700, color: THEME.warmWhite }}>{row.item}</span>
                      <span style={{ fontSize: 13, fontWeight: 800, color: col, display: "flex", alignItems: "center", gap: 6 }}>
                        {row.status === "done" ? <Check size={16} /> : row.status === "fail" ? <X size={16} /> : <Clock size={15} />}
                        {row.status === "done" ? "CHECKED" : row.status === "slow" ? "VERIFYING..." : "NO PROOF"}
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>

            <div style={{ fontSize: 16, color: THEME.offWhite, backgroundColor: "rgba(245,158,11,0.12)", padding: "12px 18px", borderRadius: 12, border: `1px solid ${THEME.amber}44` }}>
              <strong style={{ color: THEME.amber }}>Evidence Gap:</strong> When a violation is spotted manually, capturing clear, tamper-proof evidence is just as critical.
            </div>
          </GlassCard>

          {/* Right: Building Stack of Packages + Ticking Clock */}
          <div style={{ display: "flex", flexDirection: "column", gap: 22 }}>
            {/* Animated Clock */}
            <GlassCard style={{ padding: "22px 26px", display: "flex", alignItems: "center", justifyContent: "space-between" }}>
              <div style={{ display: "flex", alignItems: "center", gap: 22 }}>
                <svg width="108" height="108" viewBox="0 0 110 110">
                  <circle cx="55" cy="55" r="48" fill="rgba(7, 16, 32, 0.9)" stroke={THEME.orange} strokeWidth="4" />
                  {[0, 30, 60, 90, 120, 150, 180, 210, 240, 270, 300, 330].map((a) => (
                    <line
                      key={a}
                      x1="55"
                      y1="13"
                      x2="55"
                      y2="19"
                      stroke={THEME.mutedSlate}
                      strokeWidth="2.5"
                      transform={`rotate(${a} 55 55)`}
                    />
                  ))}
                  {/* Hour Hand */}
                  <line
                    x1="55"
                    y1="55"
                    x2="55"
                    y2="29"
                    stroke={THEME.warmWhite}
                    strokeWidth="4.5"
                    strokeLinecap="round"
                    transform={`rotate(${hourDeg} 55 55)`}
                  />
                  {/* Minute Hand */}
                  <line
                    x1="55"
                    y1="55"
                    x2="55"
                    y2="19"
                    stroke={THEME.orange}
                    strokeWidth="3.5"
                    strokeLinecap="round"
                    transform={`rotate(${minuteDeg} 55 55)`}
                  />
                  <circle cx="55" cy="55" r="5" fill={THEME.amber} />
                </svg>
                <div>
                  <div style={{ fontSize: 13, fontWeight: 800, color: THEME.orange, letterSpacing: "0.1em" }}>
                    MANUAL INSPECTION TIME
                  </div>
                  <div style={{ fontFamily: THEME.fontMono, fontSize: 38, fontWeight: 900, color: THEME.warmWhite, marginTop: 4 }}>
                    {String(elapsedMins).padStart(2, "0")}:{String(elapsedSecs).padStart(2, "0")}
                  </div>
                  <div style={{ fontSize: 14, color: THEME.mutedSlate }}>Slow &amp; inconsistent per commodity batch</div>
                </div>
              </div>
            </GlassCard>

            {/* Building Stack of Packages Beside Inspector */}
            <GlassCard style={{ padding: "22px 26px", flex: 1, display: "flex", flexDirection: "column", justifyContent: "space-between" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span style={{ fontSize: 15, fontWeight: 800, color: THEME.amber, letterSpacing: "0.08em" }}>
                  PENDING PACKAGE QUEUE
                </span>
                <span style={{ fontFamily: THEME.fontMono, fontSize: 15, fontWeight: 800, color: THEME.orange }}>
                  {stackCount} / 6 PACKS WAITING
                </span>
              </div>

              <div
                style={{
                  flex: 1,
                  display: "flex",
                  flexDirection: "column-reverse",
                  alignItems: "center",
                  justifyContent: "flex-start",
                  gap: 8,
                  paddingTop: 14,
                }}
              >
                {Array.from({ length: stackCount }).map((_, idx) => {
                  const boxP = spring({ frame: Math.max(0, p2Local - idx * 36), fps, config: { damping: 13, stiffness: 120 } });
                  const widths = [380, 360, 345, 325, 310, 290];
                  const colors = ["#92400E", "#1E3A8A", "#065F46", "#7C2D12", "#3730A3", "#9A3412"];
                  return (
                    <div
                      key={idx}
                      style={{
                        width: widths[idx],
                        height: 44,
                        borderRadius: 10,
                        backgroundColor: colors[idx],
                        border: `1.5px solid rgba(250,248,245,0.28)`,
                        boxShadow: "0 8px 18px rgba(0,0,0,0.45)",
                        transform: `translateY(${interpolate(boxP, [0, 1], [-40, 0])}px)`,
                        opacity: boxP,
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                        padding: "0 18px",
                      }}
                    >
                      <span style={{ fontSize: 13, fontWeight: 800, color: THEME.warmWhite }}>
                        COMMODITY LOT #{idx + 1}
                      </span>
                      <span style={{ fontFamily: THEME.fontMono, fontSize: 12, color: THEME.amber }}>
                        UNVERIFIED
                      </span>
                    </div>
                  );
                })}
              </div>
            </GlassCard>
          </div>
        </div>
      )}
    </AbsoluteFill>
  );
};
