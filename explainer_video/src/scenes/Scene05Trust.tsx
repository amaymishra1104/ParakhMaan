import React from "react";
import { AbsoluteFill, Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import {
  CheckSquare,
  Eye,
  FileSpreadsheet,
  FileText,
  History,
  Link2,
  QrCode,
  Shield,
  ShieldAlert,
  ShieldCheck,
  UserCheck,
  UserCog,
} from "lucide-react";
import { GlassCard, SectionHeader } from "../components/GlassCard";
import { ScreenshotFrame } from "../components/ScreenshotFrame";
import { THEME } from "../theme";

export const Scene05Trust: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  // Phase 1 (0..320): Report Assembles Itself + Export Formats
  // Phase 2 (320..520): Four Role Icons (Inspector | Supervisor | Admin | Viewer)
  // Phase 3 (520..812): SHA-256 Hashing -> QR Code -> Verification Screen Tampering Alert
  const phase = frame < 320 ? 1 : frame < 520 ? 2 : 3;

  // Phase 3 animations
  const p3Local = Math.max(0, frame - 520);
  const docSlideX = interpolate(p3Local, [10, 95], [-160, 120], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const hashDone = p3Local >= 85;
  const qrAppear = spring({ frame: Math.max(0, p3Local - 110), fps, config: { damping: 14 } });
  const tamperAlert = p3Local >= 165;
  const alertPulse = 0.72 + 0.28 * Math.sin((p3Local - 165) * 0.35);

  return (
    <AbsoluteFill style={{ padding: "84px 72px 52px" }}>
      <SectionHeader
        kicker="Evidence, Reporting And Trust"
        title={
          phase === 1
            ? "Self-Assembling Evidence Dossiers & Multi-Format Export"
            : phase === 2
            ? "Strict Role-Based Access Control Across Every Action"
            : "SHA-256 Audit Chain & QR-Based Tamper Verification"
        }
        subtitle="Designed around accountability, not just automation — every report is photo-backed, hash-chained, and verifiable."
        kickerColor={THEME.emeraldBright}
      />

      {/* PHASE 1: ANIMATED SELF-ASSEMBLING INSPECTION REPORT */}
      {phase === 1 && (
        <div
          style={{
            marginTop: 30,
            display: "grid",
            gridTemplateColumns: "1.02fr 0.98fr",
            gap: 38,
            alignItems: "start",
          }}
        >
          {/* Assembling Report Card */}
          <GlassCard accent="emerald" style={{ padding: 26, display: "flex", flexDirection: "column", gap: 14 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", borderBottom: `1px solid ${THEME.borderSubtle}`, paddingBottom: 12 }}>
              <div>
                <div style={{ fontSize: 12, fontWeight: 800, color: THEME.amber, letterSpacing: "0.12em" }}>
                  INSPECTION REPORT #PM-2026-0842
                </div>
                <div style={{ fontSize: 22, fontWeight: 900, color: THEME.warmWhite, marginTop: 2 }}>
                  Evidence-Backed Compliance Dossier
                </div>
              </div>
              <div style={{ display: "flex", gap: 8 }}>
                {["PDF", "DOCX", "XLSX", "CSV"].map((fmt, idx) => {
                  const fp = spring({ frame: Math.max(0, frame - 90 - idx * 14), fps, config: { damping: 14 } });
                  return (
                    <span
                      key={fmt}
                      style={{
                        opacity: fp,
                        transform: `scale(${fp})`,
                        padding: "5px 11px",
                        borderRadius: 8,
                        backgroundColor: "rgba(16, 185, 129, 0.16)",
                        border: `1px solid ${THEME.emeraldBright}`,
                        color: THEME.emeraldBright,
                        fontFamily: THEME.fontMono,
                        fontSize: 12.5,
                        fontWeight: 800,
                      }}
                    >
                      {fmt}
                    </span>
                  );
                })}
              </div>
            </div>

            {/* Five Assembling Report Sections */}
            <div style={{ display: "grid", gridTemplateColumns: "165px 1fr", gap: 16, alignItems: "stretch" }}>
              {/* Original Package Photograph */}
              <div
                style={{
                  opacity: spring({ frame: Math.max(0, frame - 25), fps }),
                  borderRadius: 12,
                  overflow: "hidden",
                  border: `1.5px solid ${THEME.amber}88`,
                  backgroundColor: "#060D1A",
                  display: "flex",
                  flexDirection: "column",
                }}
              >
                <Img src={staticFile("assets/pack_back_5415.jpg")} style={{ width: "100%", height: 185, objectFit: "cover" }} />
                <div style={{ padding: "8px 10px", fontSize: 11.5, fontWeight: 800, color: THEME.amber, textAlign: "center" }}>
                  ORIGINAL PHOTO EVIDENCE
                </div>
              </div>

              {/* Declarations, Checklist, History, QR */}
              <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                {[
                  { icon: FileText, title: "Extracted Declarations", sub: "MRP ₹155 • Qty 200 g • Mfg/Exp • FSSAI", delay: 50, col: THEME.emeraldBright },
                  { icon: CheckSquare, title: "Compliance Checklist", sub: "40+ Legal Metrology Rules Evaluated", delay: 95, col: THEME.amber },
                  { icon: History, title: "Inspection History", sub: "Searchable Timestamped Officer Log", delay: 140, col: THEME.offWhite },
                  { icon: QrCode, title: "QR Verification Seal", sub: "Embedded Cryptographic Verification Link", delay: 185, col: THEME.emeraldBright },
                ].map((sec) => {
                  const sp = spring({ frame: Math.max(0, frame - sec.delay), fps, config: { damping: 15 } });
                  const Icon = sec.icon;
                  return (
                    <div
                      key={sec.title}
                      style={{
                        opacity: sp,
                        transform: `translateY(${interpolate(sp, [0, 1], [16, 0])}px)`,
                        padding: "11px 14px",
                        borderRadius: 10,
                        backgroundColor: "rgba(7, 16, 32, 0.82)",
                        border: `1px solid ${sec.col}55`,
                        display: "flex",
                        alignItems: "center",
                        gap: 12,
                      }}
                    >
                      <Icon size={20} color={sec.col} />
                      <div>
                        <div style={{ fontSize: 15.5, fontWeight: 800, color: THEME.warmWhite }}>{sec.title}</div>
                        <div style={{ fontSize: 12.5, color: THEME.mutedSlate }}>{sec.sub}</div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            <div style={{ display: "flex", alignItems: "center", gap: 10, fontSize: 14.5, color: THEME.offWhite, paddingTop: 4 }}>
              <FileSpreadsheet size={18} color={THEME.emeraldBright} />
              <span>Export-ready evidence packages with embedded photos &amp; searchable audit trail.</span>
            </div>
          </GlassCard>

          {/* Right: Live Searchable Dashboard Screenshot */}
          <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 12 }}>
            <ScreenshotFrame
              src="assets/shot_01_dashboard.png"
              label="ParakhMaan Dashboard — Searchable Inspection History"
              width={800}
              delay={45}
              accentColor={THEME.emeraldGlow}
            />
          </div>
        </div>
      )}

      {/* PHASE 2: FOUR ROLE ICONS (Inspector | Supervisor | Admin | Viewer) */}
      {phase === 2 && (
        <div style={{ marginTop: 55, display: "flex", flexDirection: "column", gap: 36 }}>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 28 }}>
            {[
              { role: "Inspector", desc: "Captures photos, reviews OCR extractions & submits field dossiers", perm: "CAPTURE & SUBMIT", col: THEME.emeraldBright, Icon: UserCheck, delay: 330 },
              { role: "Supervisor", desc: "Audits borderline Rule 6/7 flags & signs off enforcement actions", perm: "REVIEW & APPROVE", col: THEME.amber, Icon: ShieldCheck, delay: 360 },
              { role: "Admin", desc: "Manages users, RBAC policies & system compliance configuration", perm: "SYSTEM GOVERNANCE", col: THEME.orange, Icon: UserCog, delay: 390 },
              { role: "Viewer", desc: "Inspects published dossiers & audit logs with zero write capability", perm: "READ-ONLY (403 BLOCKED)", col: THEME.mutedSlate, Icon: Eye, delay: 420 },
            ].map((r) => {
              const rp = spring({ frame: Math.max(0, frame - r.delay), fps, config: { damping: 14, stiffness: 105 } });
              const Icon = r.Icon;
              return (
                <GlassCard
                  key={r.role}
                  style={{
                    opacity: rp,
                    transform: `translateY(${interpolate(rp, [0, 1], [32, 0])}px)`,
                    padding: "34px 26px",
                    borderColor: `${r.col}88`,
                    display: "flex",
                    flexDirection: "column",
                    alignItems: "center",
                    textAlign: "center",
                    gap: 16,
                  }}
                >
                  <div
                    style={{
                      width: 86,
                      height: 86,
                      borderRadius: "50%",
                      backgroundColor: `${r.col}1A`,
                      border: `2.5px solid ${r.col}`,
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                      boxShadow: `0 0 28px ${r.col}33`,
                    }}
                  >
                    <Icon size={40} color={r.col} />
                  </div>
                  <div style={{ fontSize: 28, fontWeight: 900, color: THEME.warmWhite }}>{r.role}</div>
                  <div style={{ fontSize: 16, color: THEME.offWhite, lineHeight: 1.45, minHeight: 72 }}>{r.desc}</div>
                  <div
                    style={{
                      padding: "6px 14px",
                      borderRadius: 999,
                      backgroundColor: `${r.col}22`,
                      border: `1px solid ${r.col}`,
                      color: r.col,
                      fontSize: 12,
                      fontWeight: 900,
                      letterSpacing: "0.08em",
                    }}
                  >
                    {r.perm}
                  </div>
                </GlassCard>
              );
            })}
          </div>

          <GlassCard accent="emerald" style={{ padding: "20px 30px", display: "flex", alignItems: "center", justifyContent: "space-between" }}>
            <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
              <Shield size={28} color={THEME.emeraldBright} />
              <span style={{ fontSize: 20, fontWeight: 700, color: THEME.warmWhite }}>
                Every inspection step is bound to an authenticated officer role &amp; cryptographic audit trail.
              </span>
            </div>
            <span style={{ fontFamily: THEME.fontMono, fontSize: 15, color: THEME.amber, fontWeight: 800 }}>
              JWT + STRICT RBAC
            </span>
          </GlassCard>
        </div>
      )}

      {/* PHASE 3: SHA-256 HASHING PROCESS + QR CODE + TAMPERING ALERT */}
      {phase === 3 && (
        <div
          style={{
            marginTop: 28,
            display: "grid",
            gridTemplateColumns: "0.95fr 1.05fr",
            gap: 38,
            alignItems: "start",
          }}
        >
          {/* Left: Document Passing Through SHA-256 Hash Engine + Audit Chain + QR */}
          <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
            <GlassCard accent="emerald" style={{ padding: 24 }}>
              <div style={{ fontSize: 13, fontWeight: 800, color: THEME.emeraldBright, letterSpacing: "0.12em", marginBottom: 16 }}>
                SHA-256 HASHING &amp; HASH-CHAINED AUDIT LOG
              </div>

              {/* Document -> SHA-256 Engine -> Digest */}
              <div
                style={{
                  height: 112,
                  borderRadius: 14,
                  backgroundColor: "rgba(7, 16, 32, 0.85)",
                  border: `1px solid ${THEME.borderSubtle}`,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-around",
                  padding: "0 20px",
                  position: "relative",
                  overflow: "hidden",
                }}
              >
                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: 10,
                    padding: "10px 16px",
                    borderRadius: 10,
                    backgroundColor: "#1E293B",
                    border: `1.5px solid ${THEME.amber}`,
                    transform: `translateX(${Math.min(40, docSlideX * 0.25)}px)`,
                  }}
                >
                  <FileText size={24} color={THEME.amber} />
                  <span style={{ fontSize: 14, fontWeight: 800, color: THEME.warmWhite }}>Report.pdf</span>
                </div>

                <div
                  style={{
                    padding: "14px 22px",
                    borderRadius: 12,
                    backgroundColor: "rgba(16, 185, 129, 0.2)",
                    border: `2px solid ${THEME.emeraldBright}`,
                    fontFamily: THEME.fontMono,
                    fontSize: 16,
                    fontWeight: 900,
                    color: THEME.emeraldBright,
                    boxShadow: `0 0 24px rgba(16, 185, 129, 0.35)`,
                  }}
                >
                  SHA-256
                </div>

                <div
                  style={{
                    opacity: hashDone ? 1 : 0.35,
                    fontFamily: THEME.fontMono,
                    fontSize: 13.5,
                    fontWeight: 800,
                    color: THEME.amber,
                    backgroundColor: "rgba(245, 158, 11, 0.14)",
                    padding: "10px 14px",
                    borderRadius: 10,
                    border: `1px solid ${THEME.amber}66`,
                  }}
                >
                  f8e01d70...aab76
                </div>
              </div>

              {/* Hash-Chained Audit Log */}
              <div style={{ marginTop: 18, display: "flex", alignItems: "center", gap: 10 }}>
                {[
                  { step: "UPLOAD", hash: "016f3b...cbc1" },
                  { step: "RULES", hash: "9c42e8...3f10" },
                  { step: "SIGNED PDF", hash: "f8e01d...ab76" },
                ].map((blk, i) => (
                  <React.Fragment key={blk.step}>
                    <div
                      style={{
                        flex: 1,
                        padding: "12px 14px",
                        borderRadius: 10,
                        backgroundColor: "rgba(7, 16, 32, 0.85)",
                        border: `1px solid ${THEME.emeraldGlow}77`,
                      }}
                    >
                      <div style={{ fontSize: 11, fontWeight: 800, color: THEME.amber }}>{blk.step}</div>
                      <div style={{ fontFamily: THEME.fontMono, fontSize: 13, color: THEME.warmWhite, marginTop: 4 }}>{blk.hash}</div>
                    </div>
                    {i < 2 && <Link2 size={18} color={THEME.emeraldBright} />}
                  </React.Fragment>
                ))}
              </div>
            </GlassCard>

            {/* QR Code + Tampering Alert Panel */}
            <GlassCard
              accent={tamperAlert ? "crimson" : "emerald"}
              style={{
                padding: 24,
                borderColor: tamperAlert ? `rgba(239, 68, 68, ${alertPulse})` : `${THEME.emeraldGlow}88`,
                boxShadow: tamperAlert ? `0 0 36px rgba(239, 68, 68, 0.35)` : THEME.shadowCard,
                display: "flex",
                alignItems: "center",
                gap: 22,
              }}
            >
              <div
                style={{
                  padding: 14,
                  borderRadius: 14,
                  backgroundColor: THEME.warmWhite,
                  transform: `scale(${qrAppear})`,
                  flexShrink: 0,
                }}
              >
                <QrCode size={78} color={THEME.navyDeep} />
              </div>

              <div style={{ flex: 1 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                  {tamperAlert ? <ShieldAlert size={28} color={THEME.crimson} /> : <ShieldCheck size={28} color={THEME.emeraldBright} />}
                  <span style={{ fontSize: 22, fontWeight: 900, color: tamperAlert ? THEME.crimson : THEME.emeraldBright }}>
                    {tamperAlert ? "TAMPERING ALERT: MODIFIED" : "QR VERIFICATION READY"}
                  </span>
                </div>
                <div style={{ marginTop: 8, fontSize: 15.5, color: THEME.offWhite, lineHeight: 1.45 }}>
                  {tamperAlert
                    ? "On-disk SHA-256 (1a11e61d...6f7968) mismatches QR signature — any alteration is flagged immediately."
                    : "Scanning the embedded QR code verifies report authenticity against the hash-chained ledger."}
                </div>
              </div>
            </GlassCard>
          </div>

          {/* Right: Real Tamper Verification Screen */}
          <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 12 }}>
            <ScreenshotFrame
              src="assets/shot_05_verify_modified_tamper.png"
              label="QR Verification Screen — Live Tampering Alert"
              width={810}
              delay={15}
              accentColor={tamperAlert ? THEME.crimson : THEME.emeraldGlow}
            />
          </div>
        </div>
      )}
    </AbsoluteFill>
  );
};
