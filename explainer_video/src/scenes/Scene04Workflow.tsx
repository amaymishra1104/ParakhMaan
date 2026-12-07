import React from "react";
import { AbsoluteFill, Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { AlertTriangle, CheckCircle2, Compass, FileSearch, Scale, ShieldAlert, UploadCloud } from "lucide-react";
import { GlassCard, SectionHeader } from "../components/GlassCard";
import { THEME } from "../theme";

const PIPELINE_STEPS = [
  { id: 1, title: "Image Upload", start: 0, end: 155, Icon: UploadCloud },
  { id: 2, title: "Quality Check", start: 155, end: 420, Icon: ShieldAlert },
  { id: 3, title: "Orientation", start: 420, end: 585, Icon: Compass },
  { id: 4, title: "OCR & Extract", start: 585, end: 815, Icon: FileSearch },
  { id: 5, title: "Rule Engine", start: 815, end: 1083, Icon: Scale },
];

const OCR_FIELDS = [
  { tag: "MRP", val: "₹ 155.00 (Incl. Taxes)", delay: 620 },
  { tag: "Quantity", val: "200 g (7.05 oz)", delay: 655 },
  { tag: "Dates", val: "Mfg: 11/06/2026 • Exp: 10/03/2027", delay: 690 },
  { tag: "Address", val: "Parag Milk Foods Ltd., Pune - 410503", delay: 725 },
  { tag: "FSSAI", val: "Lic. No. 10012022001320", delay: 760 },
];

export const Scene04Workflow: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const activeStepIdx = Math.max(
    0,
    PIPELINE_STEPS.findIndex((s) => frame >= s.start && frame < s.end)
  );
  const currentStep = activeStepIdx >= 0 ? activeStepIdx + 1 : 5;

  // Step 2 sub-phases: 155..305 blurry rejected -> 305..420 clear passed
  const isClearPhase = frame >= 305;

  // Step 3 orientation rotation: sideways pack_back_5415 rotates +90deg upright!
  const alignDeg = interpolate(frame, [435, 520], [0, 90], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  // Step 4 OCR laser sweep
  const ocrScanPct = interpolate(Math.max(0, frame - 595) % 95, [0, 95], [6, 94]);

  // Step 5 connector animation
  const ruleConnectP = spring({ frame: Math.max(0, frame - 835), fps, config: { damping: 16, stiffness: 85 } });

  return (
    <AbsoluteFill style={{ padding: "82px 72px 50px" }}>
      <SectionHeader
        kicker="How The System Works • Transparent 5-Stage Pipeline"
        title="From Raw Label Photo to Statutory Compliance Checklist"
        kickerColor={THEME.emeraldBright}
      />

      {/* Top 5-Step Animated Pipeline Progress Bar */}
      <div style={{ marginTop: 22, display: "grid", gridTemplateColumns: "repeat(5, 1fr)", gap: 14 }}>
        {PIPELINE_STEPS.map((st, idx) => {
          const isActive = currentStep === st.id;
          const isDone = currentStep > st.id;
          const Icon = st.Icon;
          const col = isActive ? THEME.amber : isDone ? THEME.emeraldBright : THEME.mutedSlate;
          return (
            <div
              key={st.id}
              style={{
                padding: "13px 16px",
                borderRadius: 14,
                backgroundColor: isActive ? "rgba(245, 158, 11, 0.16)" : isDone ? "rgba(16, 185, 129, 0.12)" : THEME.navyGlass,
                border: `1.5px solid ${isActive ? THEME.amber : isDone ? THEME.emeraldGlow : THEME.borderSubtle}`,
                boxShadow: isActive ? `0 0 22px rgba(245, 158, 11, 0.25)` : "none",
                display: "flex",
                alignItems: "center",
                gap: 12,
              }}
            >
              <div
                style={{
                  width: 34,
                  height: 34,
                  borderRadius: 10,
                  backgroundColor: isActive ? THEME.amber : isDone ? THEME.emeraldGlow : "rgba(255,255,255,0.08)",
                  color: isActive || isDone ? "#071020" : THEME.offWhite,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  fontWeight: 900,
                  fontSize: 15,
                  flexShrink: 0,
                }}
              >
                <Icon size={18} />
              </div>
              <div>
                <div style={{ fontSize: 11, fontWeight: 800, letterSpacing: "0.08em", color: col }}>
                  STEP {idx + 1}
                </div>
                <div style={{ fontSize: 16, fontWeight: 800, color: THEME.warmWhite }}>{st.title}</div>
              </div>
            </div>
          );
        })}
      </div>

      {/* Main Dynamic Stage */}
      <div style={{ marginTop: 26, flex: 1, position: "relative" }}>
        {/* STEP 1: IMAGE UPLOAD */}
        {currentStep === 1 && (
          <GlassCard accent="emerald" style={{ height: 615, padding: 36, display: "grid", gridTemplateColumns: "1fr 1fr", gap: 40, alignItems: "center" }}>
            <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
              <div style={{ fontSize: 14, fontWeight: 800, color: THEME.emeraldBright, letterSpacing: "0.14em" }}>
                STEP 1 • IMAGE UPLOAD
              </div>
              <div style={{ fontSize: 40, fontWeight: 900, color: THEME.warmWhite, lineHeight: 1.15 }}>
                Inspector Captures &amp; Uploads a Product Label Photo
              </div>
              <div style={{ fontSize: 20, color: THEME.offWhite, lineHeight: 1.5 }}>
                Standard smartphone or desktop uploads (JPEG / PNG / HEIC) enter ParakhMaan&apos;s CPU-first pipeline without requiring specialized scanners.
              </div>
              {/* Upload progress bar */}
              <div style={{ marginTop: 10 }}>
                <div style={{ display: "flex", justifyContent: "space-between", fontSize: 14, fontWeight: 700, color: THEME.amber, marginBottom: 8 }}>
                  <span>UPLOADING PACK_LABEL_5415.JPG</span>
                  <span>{Math.min(100, Math.round(interpolate(frame, [20, 125], [0, 100], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })))}%</span>
                </div>
                <div style={{ height: 12, borderRadius: 999, backgroundColor: "rgba(255,255,255,0.1)", overflow: "hidden" }}>
                  <div
                    style={{
                      width: `${Math.min(100, interpolate(frame, [20, 125], [0, 100], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }))}%`,
                      height: "100%",
                      background: `linear-gradient(90deg, ${THEME.emeraldGlow}, ${THEME.amber})`,
                    }}
                  />
                </div>
              </div>
            </div>

            <div style={{ display: "flex", alignItems: "center", justifyContent: "center" }}>
              <div
                style={{
                  width: 480,
                  height: 460,
                  borderRadius: 20,
                  border: `2.5px dashed ${THEME.emeraldBright}`,
                  backgroundColor: "rgba(7, 16, 32, 0.8)",
                  padding: 18,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  transform: `translateY(${interpolate(spring({ frame, fps, config: { damping: 14 } }), [0, 1], [60, 0])}px)`,
                }}
              >
                <Img
                  src={staticFile("assets/pack_back_5415.jpg")}
                  style={{ width: "100%", height: "100%", objectFit: "cover", borderRadius: 12 }}
                />
              </div>
            </div>
          </GlassCard>
        )}

        {/* STEP 2: IMAGE QUALITY CHECK */}
        {currentStep === 2 && (
          <GlassCard
            accent={isClearPhase ? "emerald" : "crimson"}
            style={{ height: 615, padding: 36, display: "grid", gridTemplateColumns: "1fr 1fr", gap: 40, alignItems: "center" }}
          >
            <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
              <div style={{ fontSize: 14, fontWeight: 800, color: isClearPhase ? THEME.emeraldBright : THEME.orange, letterSpacing: "0.14em" }}>
                STEP 2 • OPTICAL IMAGE QUALITY GATE
              </div>
              <div style={{ fontSize: 38, fontWeight: 900, color: THEME.warmWhite, lineHeight: 1.15 }}>
                {isClearPhase ? "Sharp Photograph Passes Quality Check" : "Blurry, Undersized, or Blank Photos Are Blocked"}
              </div>
              <div
                style={{
                  padding: "20px 24px",
                  borderRadius: 16,
                  backgroundColor: isClearPhase ? "rgba(16, 185, 129, 0.16)" : "rgba(239, 68, 68, 0.18)",
                  border: `2px solid ${isClearPhase ? THEME.emeraldBright : THEME.crimson}`,
                  display: "flex",
                  alignItems: "center",
                  gap: 16,
                }}
              >
                {isClearPhase ? <CheckCircle2 size={34} color={THEME.emeraldBright} /> : <AlertTriangle size={34} color={THEME.crimson} />}
                <div>
                  <div style={{ fontSize: 23, fontWeight: 900, color: isClearPhase ? THEME.emeraldBright : THEME.warmWhite }}>
                    {isClearPhase ? "Quality Check Passed — Proceeding to OCR" : "\"Image quality insufficient. Please retake.\""}
                  </div>
                  <div style={{ fontSize: 15, color: THEME.offWhite, marginTop: 4 }}>
                    {isClearPhase
                      ? "Laplacian sharpness score 142.8 > 65.0 threshold • Clear declarations"
                      : "OCR is strictly suppressed so ParakhMaan never invents or guesses text."}
                  </div>
                </div>
              </div>
            </div>

            <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 14 }}>
              <div
                style={{
                  width: 520,
                  height: 410,
                  borderRadius: 18,
                  overflow: "hidden",
                  border: `3px solid ${isClearPhase ? THEME.emeraldBright : THEME.crimson}`,
                  boxShadow: THEME.shadowHeavy,
                  position: "relative",
                }}
              >
                <Img
                  src={staticFile(isClearPhase ? "assets/pack_back_5415.jpg" : "assets/demo_blurry.jpg")}
                  style={{ width: "100%", height: "100%", objectFit: "cover" }}
                />
                <div
                  style={{
                    position: "absolute",
                    bottom: 16,
                    left: 16,
                    right: 16,
                    padding: "10px 16px",
                    borderRadius: 10,
                    backgroundColor: "rgba(7, 16, 32, 0.9)",
                    border: `1px solid ${isClearPhase ? THEME.emeraldBright : THEME.crimson}`,
                    fontFamily: THEME.fontMono,
                    fontSize: 14,
                    fontWeight: 800,
                    color: isClearPhase ? THEME.emeraldBright : THEME.crimson,
                    textAlign: "center",
                  }}
                >
                  {isClearPhase ? "SHARPNESS: 142.8 (PASS)" : "SHARPNESS: 2.2 < 65.0 • RETAKE REQUIRED"}
                </div>
              </div>
            </div>
          </GlassCard>
        )}

        {/* STEP 3: ORIENTATION DETECTION */}
        {currentStep === 3 && (
          <GlassCard accent="amber" style={{ height: 615, padding: 36, display: "grid", gridTemplateColumns: "0.92fr 1.08fr", gap: 40, alignItems: "center" }}>
            <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
              <div style={{ fontSize: 14, fontWeight: 800, color: THEME.amber, letterSpacing: "0.14em" }}>
                STEP 3 • ORIENTATION DETECTION
              </div>
              <div style={{ fontSize: 38, fontWeight: 900, color: THEME.warmWhite, lineHeight: 1.15 }}>
                Auto-Rotating Sideways Labels Upright
              </div>
              <div style={{ fontSize: 20, color: THEME.offWhite, lineHeight: 1.5 }}>
                Retail photos are often snapped vertically or sideways. Orientation detection rotates and aligns the label cleanly before OCR runs.
              </div>
              <div
                style={{
                  padding: "18px 24px",
                  borderRadius: 14,
                  backgroundColor: "rgba(7, 16, 32, 0.85)",
                  border: `1.5px solid ${alignDeg >= 88 ? THEME.emeraldBright : THEME.amber}`,
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                }}
              >
                <span style={{ fontSize: 16, fontWeight: 700, color: THEME.offWhite }}>DETECTED ROTATION CORRECTION</span>
                <span style={{ fontFamily: THEME.fontMono, fontSize: 26, fontWeight: 900, color: alignDeg >= 88 ? THEME.emeraldBright : THEME.amber }}>
                  +{Math.round(alignDeg)}° {alignDeg >= 88 ? "ALIGNED ✓" : ""}
                </span>
              </div>
            </div>

            <div
              style={{
                height: 480,
                borderRadius: 20,
                backgroundColor: "#060D1A",
                border: `1.5px solid ${THEME.borderSubtle}`,
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                position: "relative",
                overflow: "hidden",
              }}
            >
              {/* Alignment Grid */}
              <div
                style={{
                  position: "absolute",
                  inset: 0,
                  backgroundImage:
                    "linear-gradient(to right, rgba(16,185,129,0.12) 1px, transparent 1px), linear-gradient(to bottom, rgba(16,185,129,0.12) 1px, transparent 1px)",
                  backgroundSize: "40px 40px",
                }}
              />
              <div
                style={{
                  width: 340,
                  height: 400,
                  borderRadius: 14,
                  overflow: "hidden",
                  border: `3px solid ${alignDeg >= 88 ? THEME.emeraldBright : THEME.amber}`,
                  transform: `rotate(${alignDeg}deg)`,
                  boxShadow: THEME.shadowHeavy,
                }}
              >
                <Img src={staticFile("assets/pack_back_5415.jpg")} style={{ width: "100%", height: "100%", objectFit: "cover" }} />
              </div>
            </div>
          </GlassCard>
        )}

        {/* STEP 4: OCR AND INFORMATION EXTRACTION */}
        {currentStep === 4 && (
          <GlassCard accent="emerald" style={{ height: 615, padding: 30, display: "grid", gridTemplateColumns: "1.02fr 0.98fr", gap: 36, alignItems: "center" }}>
            {/* Upright Label with Sweeping Laser + Bounding Highlights */}
            <div
              style={{
                height: 530,
                borderRadius: 18,
                backgroundColor: "#060D1A",
                border: `1.5px solid ${THEME.emeraldGlow}66`,
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                position: "relative",
                overflow: "hidden",
              }}
            >
              {/* Rotated 90deg upright container */}
              <div style={{ position: "relative", width: 520, height: 390, borderRadius: 12, overflow: "hidden", boxShadow: THEME.shadowHeavy }}>
                <Img
                  src={staticFile("assets/pack_back_5415.jpg")}
                  style={{
                    position: "absolute",
                    left: "50%",
                    top: "50%",
                    width: 390,
                    height: 520,
                    objectFit: "cover",
                    transform: "translate(-50%, -50%) rotate(90deg)",
                  }}
                />
                {/* Laser Scanline */}
                <div
                  style={{
                    position: "absolute",
                    left: 0,
                    right: 0,
                    top: `${ocrScanPct}%`,
                    height: 4,
                    background: `linear-gradient(90deg, transparent, ${THEME.amber}, #FFF, ${THEME.amber}, transparent)`,
                    boxShadow: `0 0 24px ${THEME.amber}`,
                  }}
                />
                {/* Highlighted OCR Regions on upright pack */}
                {[
                  { label: "MRP / DATES", x: "55%", y: "6%", w: "36%", h: "28%", d: 620 },
                  { label: "NET QTY", x: "54%", y: "41%", w: "30%", h: "14%", d: 655 },
                  { label: "FSSAI", x: "32%", y: "43%", w: "14%", h: "22%", d: 760 },
                  { label: "ADDRESS", x: "60%", y: "64%", w: "32%", h: "24%", d: 725 },
                ].map((b) => {
                  const bp = spring({ frame: Math.max(0, frame - b.d), fps, config: { damping: 14 } });
                  return (
                    <div
                      key={b.label}
                      style={{
                        position: "absolute",
                        left: b.x,
                        top: b.y,
                        width: b.w,
                        height: b.h,
                        border: `2.5px solid ${THEME.emeraldBright}`,
                        backgroundColor: "rgba(16, 185, 129, 0.18)",
                        borderRadius: 6,
                        opacity: bp,
                      }}
                    />
                  );
                })}
              </div>
            </div>

            {/* Extracted Fields List */}
            <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
              <div style={{ fontSize: 14, fontWeight: 800, color: THEME.emeraldBright, letterSpacing: "0.14em" }}>
                STEP 4 • OCR &amp; INFORMATION EXTRACTION
              </div>
              <div style={{ fontSize: 30, fontWeight: 900, color: THEME.warmWhite, marginBottom: 4 }}>
                Structured Declarations Parsed
              </div>
              {OCR_FIELDS.map((f) => {
                const p = spring({ frame: Math.max(0, frame - f.delay), fps, config: { damping: 15, stiffness: 120 } });
                return (
                  <div
                    key={f.tag}
                    style={{
                      opacity: p,
                      transform: `translateX(${interpolate(p, [0, 1], [28, 0])}px)`,
                      padding: "14px 20px",
                      borderRadius: 12,
                      backgroundColor: "rgba(7, 16, 32, 0.85)",
                      border: `1.5px solid ${THEME.emeraldGlow}77`,
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                    }}
                  >
                    <span
                      style={{
                        padding: "4px 12px",
                        borderRadius: 8,
                        backgroundColor: "rgba(16, 185, 129, 0.18)",
                        color: THEME.emeraldBright,
                        fontSize: 13,
                        fontWeight: 900,
                        letterSpacing: "0.08em",
                      }}
                    >
                      {f.tag.toUpperCase()}
                    </span>
                    <span style={{ fontSize: 17, fontWeight: 700, color: THEME.warmWhite }}>{f.val}</span>
                  </div>
                );
              })}
            </div>
          </GlassCard>
        )}

        {/* STEP 5: STATUTORY RULE ENGINE */}
        {currentStep === 5 && (
          <GlassCard accent="amber" style={{ height: 615, padding: 32, display: "grid", gridTemplateColumns: "0.68fr 0.24fr 1.08fr", gap: 0, alignItems: "center" }}>
            {/* Left: Extracted Field Chips */}
            <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
              <div style={{ fontSize: 13, fontWeight: 800, color: THEME.emeraldBright, letterSpacing: "0.12em" }}>
                EXTRACTED DECLARATIONS
              </div>
              {["MRP: ₹ 155.00", "Net Quantity: 200 g", "Mfg & Exp Dates", "Manufacturer & Address", "FSSAI License"].map((label, i) => (
                <div
                  key={label}
                  style={{
                    padding: "14px 18px",
                    borderRadius: 12,
                    backgroundColor: "rgba(7, 16, 32, 0.88)",
                    border: `1.5px solid ${THEME.emeraldGlow}88`,
                    fontSize: 16,
                    fontWeight: 800,
                    color: THEME.warmWhite,
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                  }}
                >
                  <span>{label}</span>
                  <span style={{ width: 10, height: 10, borderRadius: "50%", backgroundColor: THEME.emeraldBright }} />
                </div>
              ))}
            </div>

            {/* Middle: Animated SVG Connections */}
            <svg width="100%" height="440" viewBox="0 0 180 440" preserveAspectRatio="none">
              {[50, 130, 210, 290, 370].map((y1, i) => {
                const y2 = i < 2 ? 110 : i === 2 ? 225 : 340;
                return (
                  <path
                    key={i}
                    d={`M 0 ${y1} C 90 ${y1}, 90 ${y2}, 180 ${y2}`}
                    fill="none"
                    stroke={i >= 3 ? THEME.amber : THEME.emeraldBright}
                    strokeWidth="3"
                    strokeDasharray="300"
                    strokeDashoffset={300 * (1 - ruleConnectP)}
                    opacity={0.85}
                  />
                );
              })}
            </svg>

            {/* Right: 40+ Legal Metrology Rules Checklist */}
            <div
              style={{
                padding: "24px 26px",
                borderRadius: 18,
                backgroundColor: "rgba(7, 16, 32, 0.9)",
                border: `2px solid ${THEME.amber}`,
                boxShadow: "0 0 32px rgba(245, 158, 11, 0.2)",
                display: "flex",
                flexDirection: "column",
                gap: 16,
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span style={{ fontSize: 22, fontWeight: 900, color: THEME.amber, letterSpacing: "0.06em" }}>
                  40+ LEGAL METROLOGY RULES
                </span>
                <span style={{ fontFamily: THEME.fontMono, fontSize: 13, color: THEME.offWhite }}>PC Rules 2011</span>
              </div>

              {[
                {
                  title: "Declaration Presence",
                  desc: "Checks MRP, Net Qty, Dates, Manufacturer & Consumer Care",
                  status: "PASS ✓",
                  col: THEME.emeraldBright,
                  delay: 855,
                },
                {
                  title: "Main Display Panel Placement",
                  desc: "Verifies Principal Display Panel grouping & visibility",
                  status: "REVIEW ⚠",
                  col: THEME.amber,
                  delay: 905,
                },
                {
                  title: "Font-Height Verification Using Pack Dimensions",
                  desc: "Cannot verify exact mm height without pack dimensions — flagged transparently",
                  status: "UNABLE TO VERIFY",
                  col: THEME.orange,
                  delay: 955,
                },
              ].map((chk) => {
                const cp = spring({ frame: Math.max(0, frame - chk.delay), fps, config: { damping: 14 } });
                return (
                  <div
                    key={chk.title}
                    style={{
                      opacity: cp,
                      transform: `translateY(${interpolate(cp, [0, 1], [18, 0])}px)`,
                      padding: "16px 18px",
                      borderRadius: 12,
                      backgroundColor: "rgba(18, 35, 66, 0.85)",
                      border: `1.5px solid ${chk.col}`,
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      gap: 14,
                    }}
                  >
                    <div>
                      <div style={{ fontSize: 18, fontWeight: 800, color: THEME.warmWhite }}>{chk.title}</div>
                      <div style={{ fontSize: 14, color: THEME.mutedSlate, marginTop: 3 }}>{chk.desc}</div>
                    </div>
                    <span
                      style={{
                        padding: "6px 12px",
                        borderRadius: 8,
                        backgroundColor: `${chk.col}22`,
                        border: `1px solid ${chk.col}`,
                        color: chk.col,
                        fontSize: 12,
                        fontWeight: 900,
                        whiteSpace: "nowrap",
                      }}
                    >
                      {chk.status}
                    </span>
                  </div>
                );
              })}

              <div
                style={{
                  marginTop: 4,
                  padding: "12px 16px",
                  borderRadius: 10,
                  backgroundColor: "rgba(249, 115, 22, 0.14)",
                  border: `1px solid ${THEME.orange}66`,
                  fontSize: 15,
                  fontWeight: 700,
                  color: THEME.warmWhite,
                }}
              >
                When something cannot be verified, ParakhMaan explicitly says so.
              </div>
            </div>
          </GlassCard>
        )}
      </div>
    </AbsoluteFill>
  );
};
