'use client';

import React, { Suspense, useEffect, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import Link from 'next/link';
import { api } from '@/lib/api';
import { ShieldCheck, ShieldAlert, Search, Upload, CheckCircle2, XCircle, ArrowLeft, FileCheck2 } from 'lucide-react';

function VerifyContent() {
  const searchParams = useSearchParams();
  const initialId = searchParams.get('inspection_id') || '';

  const [inspectionId, setInspectionId] = useState(initialId);
  const [pdfSha256, setPdfSha256] = useState<string>('');
  const [pdfFileName, setPdfFileName] = useState<string>('');
  const [result, setResult] = useState<any | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runVerify = async (targetId: string, hashOverride?: string) => {
    const cleanId = targetId.trim();
    if (!cleanId) return;
    setLoading(true);
    setError(null);
    try {
      const data = await api.verifyDocumentIntegrity(cleanId, hashOverride || undefined);
      setResult(data);
    } catch (err: any) {
      setError(err?.message || 'Verification request failed.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (initialId) {
      setInspectionId(initialId);
      runVerify(initialId);
    }
  }, [initialId]);

  const handleLocalPdfCheck = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setPdfFileName(file.name);
    const buf = await file.arrayBuffer();
    const digest = await crypto.subtle.digest('SHA-256', buf);
    const hex = Array.from(new Uint8Array(digest))
      .map((b) => b.toString(16).padStart(2, '0'))
      .join('');
    setPdfSha256(hex);
    if (inspectionId.trim()) {
      await runVerify(inspectionId, hex);
    }
  };

  const isUnchanged = result?.status === 'unchanged';

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div className="flex items-center justify-between">
        <Link href="/inspections" className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#615d59] hover:text-[#000000]">
          <ArrowLeft className="w-4 h-4" />
          <span>Back to Inspections</span>
        </Link>
      </div>

      <div className="bg-white rounded-xl border border-[#e6e6e6] p-6 space-y-4">
        <div className="flex items-center gap-2.5">
          <FileCheck2 className="w-5 h-5 text-[#0075de]" />
          <div>
            <h1 className="text-lg font-bold text-[#000000]">Audit Ledger &amp; PDF Integrity Verification</h1>
            <p className="text-xs text-[#615d59]">
              Recomputes the append-only SHA-256 audit chain, uploaded photo hashes, and final PDF SHA-256.
            </p>
          </div>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            runVerify(inspectionId, pdfSha256 || undefined);
          }}
          className="flex flex-col sm:flex-row gap-2"
        >
          <input
            type="text"
            value={inspectionId}
            onChange={(e) => setInspectionId(e.target.value)}
            placeholder="Enter Inspection ID (UUID from QR code)"
            className="flex-1 px-3 py-2 text-xs font-mono border border-[#e6e6e6] rounded-lg bg-[#f6f5f4] focus:outline-none focus:border-[#0075de]"
          />
          <button
            type="submit"
            disabled={loading || !inspectionId.trim()}
            className="px-4 py-2 rounded-lg bg-[#0075de] text-white text-xs font-bold hover:bg-[#005bab] disabled:opacity-50 inline-flex items-center justify-center gap-1.5"
          >
            <Search className="w-3.5 h-3.5" />
            <span>{loading ? 'Verifying...' : 'Verify Integrity'}</span>
          </button>
        </form>

        <div className="pt-2 border-t border-[#e6e6e6] flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs">
          <span className="text-[#615d59]">Optional: select a downloaded PDF file to compare its local SHA-256:</span>
          <label className="cursor-pointer px-3 py-1.5 bg-[#f6f5f4] hover:bg-[#e6e6e6] border border-[#d1d5db] rounded-md font-semibold text-[#31302e] inline-flex items-center gap-1.5 w-fit">
            <Upload className="w-3.5 h-3.5 text-[#0075de]" />
            <span>{pdfFileName ? pdfFileName : 'Check Local PDF File'}</span>
            <input type="file" accept=".pdf,application/pdf" onChange={handleLocalPdfCheck} className="hidden" />
          </label>
        </div>
        {pdfSha256 && (
          <p className="text-[11px] font-mono text-[#475569] break-all">
            Local PDF SHA-256: {pdfSha256}
          </p>
        )}
      </div>

      {error && (
        <div role="alert" className="p-4 rounded-xl bg-red-50 border border-red-200 text-xs text-[#991B1B]">
          {error}
        </div>
      )}

      {result && (
        <div className="space-y-4">
          <div
            className={`rounded-xl border p-5 flex items-start gap-3 ${
              isUnchanged
                ? 'bg-green-50 border-green-200 text-[#166534]'
                : 'bg-red-50 border-red-200 text-[#991B1B]'
            }`}
          >
            {isUnchanged ? (
              <ShieldCheck className="w-6 h-6 shrink-0 mt-0.5" />
            ) : (
              <ShieldAlert className="w-6 h-6 shrink-0 mt-0.5" />
            )}
            <div className="space-y-1 text-xs">
              <p className="text-sm font-extrabold uppercase tracking-wide">
                Verification Result: {result.status}
              </p>
              <p>
                Inspection: <span className="font-mono font-bold">{result.inspection_number || result.inspection_id}</span>
                {result.product_name ? ` — ${result.product_name}` : ''}
              </p>
              <p>
                Audit Chain: <b>{result.chain_valid ? 'VALID' : 'BROKEN'}</b> ({result.total_audit_entries ?? 0} total entries)
              </p>
              {result.reasons && result.reasons.length > 0 && (
                <ul className="list-disc pl-4 pt-1 space-y-0.5 font-semibold">
                  {result.reasons.map((r: string, i: number) => (
                    <li key={i}>{r}</li>
                  ))}
                </ul>
              )}
            </div>
          </div>

          {result.pdf && (
            <div className="bg-white rounded-xl border border-[#e6e6e6] p-4 text-xs space-y-2">
              <div className="flex items-center justify-between font-bold">
                <span>Final PDF Report Hash</span>
                <span className={result.pdf.intact ? 'text-[#166534]' : 'text-[#991B1B]'}>
                  {result.pdf.intact ? 'MATCHES LEDGER' : 'MODIFIED / MISMATCH'}
                </span>
              </div>
              <p className="font-mono text-[11px] break-all text-[#475569]">
                Recorded: {result.pdf.expected_sha256 || 'none'}
              </p>
              <p className="font-mono text-[11px] break-all text-[#475569]">
                On Disk:  {result.pdf.disk_sha256 || 'missing'}
              </p>
            </div>
          )}

          {result.photos && result.photos.length > 0 && (
            <div className="bg-white rounded-xl border border-[#e6e6e6] p-4 text-xs space-y-2">
              <p className="font-bold">Uploaded Photo SHA-256 Checks ({result.photos.length})</p>
              {result.photos.map((ph: any) => (
                <div key={ph.image_id} className="p-2 rounded-lg bg-[#f6f5f4] flex items-start justify-between gap-3">
                  <div className="space-y-0.5 min-w-0">
                    <p className="font-semibold">{ph.surface_type} — {ph.filename}</p>
                    <p className="font-mono text-[10px] break-all text-[#475569]">Expected: {ph.expected_sha256}</p>
                    <p className="font-mono text-[10px] break-all text-[#475569]">On Disk:  {ph.disk_sha256 || 'missing'}</p>
                  </div>
                  {ph.intact ? (
                    <CheckCircle2 className="w-4 h-4 text-[#166534] shrink-0 mt-0.5" />
                  ) : (
                    <XCircle className="w-4 h-4 text-[#991B1B] shrink-0 mt-0.5" />
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export default function VerifyPage() {
  return (
    <Suspense fallback={<div className="max-w-3xl mx-auto p-6 text-xs text-[#615d59]">Loading verifier...</div>}>
      <VerifyContent />
    </Suspense>
  );
}
