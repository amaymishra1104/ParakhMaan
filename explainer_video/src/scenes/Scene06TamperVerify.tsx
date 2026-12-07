import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { ShieldCheck, ShieldAlert, Lock, QrCode, Link2 } from "lucide-react";
import { GlassCard, SectionHeader } from "../components/GlassCard";
import { ScreenshotFrame } from "../components/ScreenshotFrame";
import { THEME } from "../theme";

export const Scene06TamperVerify: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  // At frame 190..end simulate a 1-byte tamper altering hash -> MODIFIED / MISMATCH
  const isTampered = frame >= 185;
  const flashAlert = isTampered ? 0.75 + 0.25 * Math.sin((frame - 185) * 0.35) : 1;

  const origHash = "f8e01d70d6e139d81fec1d500df7fa14...aab76";
  const modifiedHash = "1a11e61d909a4fb4cff69e52a6fb82c3...6f7968";

  const qrPulse = spring({ frame: Math.max(0, frame - 45), fps, config: { damping: 14 } });

  return (
    <AbsoluteFill style={{ padding: "86px 72px 54px" }}>
      <SectionHeader
        kicker="Cryptographic Integrity & Strict RBAC"
        title="SHA-256 Hash Chain & Instant QR Tamper Detection"
        subtitle="Append-only SHA-256 ledger entries (audit_ledger_service.py) and public /verify checks expose any modified PDF."
      />

      <div
        style={{
          marginTop: 34,
          display: "grid",
          gridTemplateColumns: "0.92fr 1.08fr",
          gap: 40,
          alignItems: "start",
        }}
      >
        {/* Left: Animated Hash Chain + 1-Byte Tamper Demo */}
        <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
          {/* Hash Chain Blocks */}
          <GlassCard delay={15} accent="emerald" style={{ padding: 22 }}>
            <div style={{ fontSize: 13, fontWeight: 800, color: THEME.emeraldBright, letterSpacing: "0.1em", marginBottom: 14 }}>
              APPEND-ONLY SHA-256 AUDIT LEDGER
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
              {[
                { label: "UPLOAD PHOTO", h: "016f3b...cbc1" },
                { label: "RULE EVAL", h: "9c42e8...3f10" },
                { label: "FINAL PDF", h: "f8e01d...ab76" },
              ].map((blk, i) => (
                <React.Fragment key={blk.label}>
                  <div
                    style={{
                      flex: 1,
                      padding: "12px 14px",
                      borderRadius: 12,
                      backgroundColor: "rgba(7, 16, 32, 0.78)",
                      border: `1px solid ${THEME.emeraldGlow}77`,
                    }}
                  >
                    <div style={{ fontSize: 11, fontWeight: 700, color: THEME.amber }}>{blk.label}</div>
                    <div style={{ fontFamily: THEME.fontMono, fontSize: 12.5, color: THEME.warmWhite, marginTop: 4 }}>
                      {blk.h}
                    </div>
                  </div>
                  {i < 2 && <Link2 size={18} color={THEME.emeraldBright} />}
                </React.Fragment>
              ))}
            </div>
          </GlassCard>

          {/* Dynamic Tamper Comparison Panel */}
          <GlassCard
            delay={70}
            accent={isTampered ? "crimson" : "emerald"}
            style={{
              padding: 24,
              borderColor: isTampered ? `rgba(239,68,68,${0.8 * flashAlert})` : `${THEME.emeraldGlow}88`,
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                {isTampered ? (
                  <ShieldAlert size={30} color={THEME.crimson} />
                ) : (
                  <ShieldCheck size={30} color={THEME.emeraldBright} />
                )}
                <div>
                  <div
                    style={{
                      fontSize: 22,
                      fontWeight: 900,
                      color: isTampered ? THEME.crimson : THEME.emeraldBright,
                    }}
                  >
                    {isTampered ? "VERIFICATION RESULT: MODIFIED" : "VERIFICATION RESULT: UNCHANGED"}
                  </div>
                  <div style={{ fontSize: 14, color: THEME.mutedSlate }}>
                    {isTampered
                      ? "1-byte PDF modification detected immediately via SHA-256 mismatch"
                      : "Stored PDF digest matches QR verification signature cleanly"}
                  </div>
                </div>
              </div>

              <div
                style={{
                  padding: 10,
                  borderRadius: 10,
                  backgroundColor: THEME.warmWhite,
                  transform: `scale(${qrPulse})`,
                }}
              >
                <QrCode size={44} color={THEME.navyDeep} />
              </div>
            </div>

            <div
              style={{
                marginTop: 18,
                padding: "14px 16px",
                borderRadius: 12,
                backgroundColor: "rgba(7, 16, 32, 0.85)",
                fontFamily: THEME.fontMono,
                fontSize: 13.5,
                lineHeight: 1.7,
              }}
            >
              <div>
                <span style={{ color: THEME.mutedSlate }}>Recorded SHA-256 : </span>
                <span style={{ color: THEME.emeraldBright }}>{origHash}</span>
              </div>
              <div>
                <span style={{ color: THEME.mutedSlate }}>On-Disk  SHA-256 : </span>
                <span style={{ color: isTampered ? THEME.crimson : THEME.emeraldBright, fontWeight: 700 }}>
                  {isTampered ? modifiedHash : origHash}
                </span>
              </div>
            </div>
          </GlassCard>

          {/* Strict RBAC Notice */}
          <GlassCard delay={130} accent="amber" style={{ padding: "16px 20px", display: "flex", alignItems: "center", gap: 14 }}>
            <Lock size={24} color={THEME.amber} />
            <div style={{ fontSize: 15, color: THEME.offWhite }}>
              <strong>Strict RBAC (REQUIRE_AUTH=true):</strong> Read-only <code>VIEWER</code> accounts are blocked with <code>403 Forbidden</code> on all inspection writes and overrides.
            </div>
          </GlassCard>
        </div>

        {/* Right: Actual Tamper Screenshot */}
        <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 12 }}>
          <ScreenshotFrame
            src="assets/shot_05_verify_modified_tamper.png"
            label="Public /verify Endpoint — Live Tamper Mismatch Screen"
            width={820}
            delay={95}
            accentColor={isTampered ? THEME.crimson : THEME.emeraldGlow}
          />
          <div style={{ fontSize: 14.5, color: THEME.mutedSlate }}>
            Public QR check verifies audit chain entries &amp; detects 1-byte document alterations
          </div>
        </div>
      </div>
    </AbsoluteFill>
  );
};
