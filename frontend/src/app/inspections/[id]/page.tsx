'use client';

import React, { useEffect, useState, use } from 'react';
import Link from 'next/link';
import { api } from '@/lib/api';
import { Inspection, ComplianceResult } from '@/lib/types';
import EvidenceViewer from '@/components/EvidenceViewer';
import ComplianceMatrix from '@/components/ComplianceMatrix';
import ImageQualityCard from '@/components/ImageQualityCard';
import ReviewModal from '@/components/ReviewModal';
import AuditTimeline from '@/components/AuditTimeline';
import { formatDateTime } from '@/lib/formatters';
import {
  ShieldCheck, AlertTriangle, XCircle, Download, FileText,
  CheckCircle2, ArrowLeft, RefreshCw, UserCheck, ShieldAlert,
  BrainCircuit, Sparkles, Bot, AlertOctagon, Check, Activity
} from 'lucide-react';

export default function InspectionDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const resolvedParams = use(params);
  const id = resolvedParams.id;

  const [inspection, setInspection] = useState<Inspection | null>(null);
  const [loading, setLoading] = useState(true);
  const [ocrMode, setOcrMode] = useState<'quick' | 'accurate'>('accurate');
  const [reprocessing, setReprocessing] = useState(false);
  const [reprocessElapsedSec, setReprocessElapsedSec] = useState(0);
  const [selectedResult, setSelectedResult] = useState<ComplianceResult | null>(null);

  useEffect(() => {
    if (!reprocessing) return;
    const t0 = Date.now();
    setReprocessElapsedSec(0);
    const timer = setInterval(() => {
      setReprocessElapsedSec((Date.now() - t0) / 1000);
    }, 200);
    return () => clearInterval(timer);
  }, [reprocessing]);
  
  // AI Deep Analysis State
  const [aiAnalysis, setAiAnalysis] = useState<any | null>(null);
  const [loadingAi, setLoadingAi] = useState(false);
  const [llmStatus, setLlmStatus] = useState<any | null>(null);

  // Review Modal State
  const [reviewModalOpen, setReviewModalOpen] = useState(false);
  const [reviewTargetResult, setReviewTargetResult] = useState<ComplianceResult | null>(null);

  // Finalize, Dimensions & Error state
  const [finalizing, setFinalizing] = useState(false);
  const [dimHeight, setDimHeight] = useState('');
  const [dimWidth, setDimWidth] = useState('');
  const [dimDepth, setDimDepth] = useState('');
  const [dimShape, setDimShape] = useState('RECTANGULAR');
  const [savingDims, setSavingDims] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  useEffect(() => {
    loadInspection();
    checkLlm();
  }, [id]);

  const loadInspection = async () => {
    if (typeof window !== 'undefined' && !localStorage.getItem('token')) {
      return;
    }
    setLoading(true);
    try {
      const data = await api.getInspection(id);
      setInspection(data);
      setDimHeight(data.pack_height_mm ? String(data.pack_height_mm) : '');
      setDimWidth(data.pack_width_mm ? String(data.pack_width_mm) : '');
      setDimDepth(data.pack_depth_mm ? String(data.pack_depth_mm) : '');
      setDimShape(data.package_shape || 'RECTANGULAR');
      if (data.compliance_results && data.compliance_results.length > 0) {
        setSelectedResult(data.compliance_results[0]);
      }
    } catch (err: any) {
      console.error(err);
      setActionError(err?.message || 'Failed to load inspection details.');
    } finally {
      setLoading(false);
    }
  };

  const checkLlm = async () => {
    try {
      const status = await api.getLlmStatus();
      setLlmStatus(status);
    } catch (e) {
      console.error('LLM status check error:', e);
    }
  };

  const handleReprocess = async () => {
    if (!inspection) return;
    setReprocessing(true);
    setActionError(null);
    try {
      const updated = await api.reprocessInspection(inspection.id, ocrMode);
      setInspection(updated);
      if (updated.compliance_results && updated.compliance_results.length > 0) {
        setSelectedResult(updated.compliance_results[0]);
      }
      // Also refresh AI analysis if open
      if (aiAnalysis) {
        handleRunAiAnalysis();
      }
    } catch (err: any) {
      console.error('Error reprocessing inspection:', err);
      setActionError(err?.message || 'Failed to reprocess inspection.');
    } finally {
      setReprocessing(false);
    }
  };

  const handleRunAiAnalysis = async () => {
    if (!inspection) return;
    setLoadingAi(true);
    setActionError(null);
    try {
      const res = await api.getDeepAiAnalysis(inspection.id);
      setAiAnalysis(res);
    } catch (err: any) {
      console.error('Error running AI analysis:', err);
      setActionError(err?.message || 'Failed to run deep AI analysis.');
    } finally {
      setLoadingAi(false);
    }
  };

  const handleOpenReview = (result: ComplianceResult) => {
    setReviewTargetResult(result);
    setReviewModalOpen(true);
  };

  const handleSubmitReviewAction = async (actionData: any) => {
    if (!inspection) return;
    setActionError(null);
    try {
      await api.submitReviewAction(inspection.id, actionData);
      await loadInspection();
    } catch (err: any) {
      console.error('Review action failed:', err);
      setActionError(err?.message || 'Failed to submit review action.');
      throw err;
    }
  };

  const handleFinalize = async () => {
    if (!inspection) return;
    setFinalizing(true);
    setActionError(null);
    try {
      let signer = 'Authorized Officer';
      if (typeof window !== 'undefined') {
        try {
          const u = JSON.parse(localStorage.getItem('user') || '{}');
          if (u?.full_name) {
            signer = u.role ? `${u.full_name} (${u.role})` : u.full_name;
          }
        } catch {
          // ignore
        }
      }
      await api.finalizeInspection(inspection.id, {
        final_remarks: `Statutory inspection finalized and digitally signed by ${signer}`
      });
      await loadInspection();
    } catch (err: any) {
      console.error(err);
      setActionError(err?.message || 'Failed to finalize inspection.');
    } finally {
      setFinalizing(false);
    }
  };

  const handleSaveDimensions = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!inspection) return;
    setSavingDims(true);
    setActionError(null);
    try {
      const h = dimHeight.trim() ? parseFloat(dimHeight) : null;
      const w = dimWidth.trim() ? parseFloat(dimWidth) : null;
      const d = dimDepth.trim() ? parseFloat(dimDepth) : null;
      await api.updateInspection(inspection.id, {
        pack_height_mm: h,
        pack_width_mm: w,
        pack_depth_mm: d,
        package_shape: dimShape,
      });
      const updated = await api.reprocessInspection(inspection.id);
      setInspection(updated);
      if (updated.compliance_results && updated.compliance_results.length > 0) {
        setSelectedResult(updated.compliance_results[0]);
      }
    } catch (err: any) {
      console.error(err);
      setActionError(err?.message || 'Failed to update pack dimensions.');
    } finally {
      setSavingDims(false);
    }
  };

  if (loading && !inspection) {
    return (
      <div className="flex flex-col items-center justify-center py-24 text-center">
        <RefreshCw className="w-8 h-8 text-[#0075de] animate-spin mb-3" />
        <p className="text-sm font-semibold text-[#000000]">Loading Inspection Audit & Evidence...</p>
      </div>
    );
  }

  if (!inspection) {
    return (
      <div className="bg-white rounded-xl border border-[#e6e6e6] p-12 text-center">
        <AlertTriangle className="w-10 h-10 text-[#dd5b00] mx-auto mb-3" />
        <h2 className="text-sm font-bold text-[#000000]">Inspection Record Not Found</h2>
        <Link href="/inspections" className="text-xs text-[#0075de] underline mt-2 inline-block">
          Return to Inspections List
        </Link>
      </div>
    );
  }

  const outcome = inspection.overall_outcome || 'PENDING';
  const reportUrl = api.getReportUrl(inspection.id);
  const docxUrl = api.getDocxUrl(inspection.id);
  const xlsxUrl = api.getXlsxUrl(inspection.id);
  const csvUrl = api.getCsvUrl(inspection.id);
  const retakeImages = (inspection.images || []).filter(
    (im) =>
      im.quality_metadata?.retake_required ||
      im.quality_metadata?.blur ||
      im.quality_metadata?.resolution_ok === false ||
      im.quality_metadata?.is_empty
  );

  return (
    <div className="space-y-6">
      {/* Top Back Nav & Quick Actions */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <Link
          href="/inspections"
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#615d59] hover:text-[#000000] transition-colors"
        >
          <ArrowLeft className="w-4 h-4" />
          <span>Back to Inspections</span>
        </Link>

        <div className="flex items-center flex-wrap gap-2">
          {/* Quick / Accurate OCR Mode + Reprocess Button */}
          <div className="inline-flex items-center bg-[#f6f5f4] p-0.5 rounded-full border border-[#e6e6e6] text-[11px] font-semibold">
            <button
              type="button"
              onClick={() => setOcrMode('quick')}
              className={`px-2 py-1 rounded-full transition-all ${
                ocrMode === 'quick' ? 'bg-white text-[#0075de] shadow-2xs' : 'text-[#615d59]'
              }`}
              title="1280px fast scan without inkjet ROI pass"
            >
              Quick
            </button>
            <button
              type="button"
              onClick={() => setOcrMode('accurate')}
              className={`px-2 py-1 rounded-full transition-all ${
                ocrMode === 'accurate' ? 'bg-white text-[#0075de] shadow-2xs' : 'text-[#615d59]'
              }`}
              title="1800px scan with gated inkjet dot-matrix ROI pass"
            >
              Accurate
            </button>
          </div>
          <button
            onClick={handleReprocess}
            disabled={reprocessing}
            className="flex items-center gap-1.5 px-4 py-2 rounded-full text-xs font-semibold bg-white text-[#0075de] border border-[#0075de]/30 hover:bg-[#f0f7ff] transition-all shadow-xs disabled:opacity-50"
            title="Re-run OCR text localization and Rule Engine evaluation on uploaded package surfaces"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${reprocessing ? 'animate-spin' : ''}`} />
            <span>
              {reprocessing
                ? `Scanning (${ocrMode.toUpperCase()}) • ${reprocessElapsedSec.toFixed(1)}s`
                : 'Reprocess with AI / OCR'}
            </span>
          </button>

          {/* Download Official PDF & Editable Reports */}
          <a
            href={reportUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center gap-1.5 px-3.5 py-2 rounded-full text-xs font-semibold bg-white text-[#31302e] border border-[#e6e6e6] hover:bg-[#f6f5f4] transition-all shadow-xs"
          >
            <Download className="w-4 h-4 text-[#0075de]" />
            <span>PDF</span>
          </a>
          <a
            href={docxUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center gap-1 px-3 py-2 rounded-full text-xs font-semibold bg-white text-[#31302e] border border-[#e6e6e6] hover:bg-[#f6f5f4] transition-all shadow-xs"
            title="Download Editable Word (.docx) Report"
          >
            <Download className="w-3.5 h-3.5 text-[#1E3A8A]" />
            <span>DOCX</span>
          </a>
          <a
            href={xlsxUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center gap-1 px-3 py-2 rounded-full text-xs font-semibold bg-white text-[#31302e] border border-[#e6e6e6] hover:bg-[#f6f5f4] transition-all shadow-xs"
            title="Download Editable Excel (.xlsx) Workbook"
          >
            <Download className="w-3.5 h-3.5 text-[#166534]" />
            <span>XLSX</span>
          </a>
          <a
            href={csvUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center gap-1 px-3 py-2 rounded-full text-xs font-semibold bg-white text-[#31302e] border border-[#e6e6e6] hover:bg-[#f6f5f4] transition-all shadow-xs"
            title="Download Editable CSV Export"
          >
            <Download className="w-3.5 h-3.5 text-[#615d59]" />
            <span>CSV</span>
          </a>

          {/* Finalize Button */}
          {inspection.status !== 'FINALIZED' && (
            <button
              onClick={handleFinalize}
              disabled={finalizing}
              className="flex items-center gap-1.5 px-5 py-2 rounded-full text-xs font-bold bg-[#0075de] text-white hover:bg-[#005bab] transition-all shadow-xs disabled:opacity-50"
            >
              <CheckCircle2 className="w-4 h-4" />
              <span>{finalizing ? 'Finalizing...' : 'Finalize & Sign Off'}</span>
            </button>
          )}
        </div>
      </div>

      {/* Live Progress Bar during Reprocess */}
      {reprocessing && (
        <div className="bg-blue-50 border border-blue-200 rounded-xl p-3.5 space-y-2">
          <div className="flex items-center justify-between text-xs font-semibold text-[#1E3A8A]">
            <span className="flex items-center gap-2">
              <RefreshCw className="w-3.5 h-3.5 animate-spin text-[#0075de]" />
              Re-scanning {(inspection.images || []).length} package surface(s) in {ocrMode.toUpperCase()} OCR mode and evaluating compliance rules...
            </span>
            <span className="font-mono">{reprocessElapsedSec.toFixed(1)}s</span>
          </div>
          <div className="w-full h-1.5 bg-blue-100 rounded-full overflow-hidden">
            <div className="h-full bg-[#0075de] animate-pulse w-3/4 rounded-full" />
          </div>
        </div>
      )}

      {/* Outcome Banner */}
      <div
        className={`rounded-xl p-5 border flex flex-col md:flex-row items-start md:items-center justify-between gap-4 ${
          outcome === 'PASS'
            ? 'bg-green-50 border-green-200 text-[#166534]'
            : outcome === 'REVIEW'
            ? 'bg-amber-50 border-amber-200 text-[#854D0E]'
            : outcome === 'POSSIBLE_NON_COMPLIANCE'
            ? 'bg-red-50 border-red-200 text-[#991B1B]'
            : 'bg-gray-50 border-gray-200 text-gray-800'
        }`}
      >
        <div className="flex items-center gap-3.5">
          <div className="p-2.5 rounded-lg bg-white shadow-2xs">
            {outcome === 'PASS' && <CheckCircle2 className="w-6 h-6 text-[#1aae39]" />}
            {outcome === 'REVIEW' && <AlertTriangle className="w-6 h-6 text-[#dd5b00]" />}
            {outcome === 'POSSIBLE_NON_COMPLIANCE' && <XCircle className="w-6 h-6 text-[#991B1B]" />}
            {outcome === 'PENDING' && <FileText className="w-6 h-6 text-gray-600" />}
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="font-mono text-xs font-bold px-2 py-0.5 rounded-sm bg-white/70">
                {inspection.inspection_number}
              </span>
              <h2 className="font-bold text-sm tracking-tight">
                {outcome === 'PASS' && 'LEGAL METROLOGY COMPLIANT (PASS)'}
                {outcome === 'REVIEW' && 'INSPECTOR REVIEW REQUIRED'}
                {outcome === 'POSSIBLE_NON_COMPLIANCE' && 'POSSIBLE NON-COMPLIANCE DETECTED'}
                {outcome === 'PENDING' && 'INSPECTION PENDING'}
              </h2>
            </div>
            <p className="text-xs opacity-90 mt-0.5">
              {inspection.product_name || 'Packaged Commodity'} • Category: {inspection.category.replace('_', ' ')}
            </p>
            <p className="text-[11px] font-medium opacity-85 mt-1">
              Decision support verdict: AI-assisted compliance check — verify findings against physical packaging before official action.
            </p>
          </div>
        </div>

        <div className="flex items-center gap-4 text-xs">
          <div>
            <p className="text-[10px] opacity-75 uppercase font-semibold">Status</p>
            <p className="font-bold">{inspection.status}</p>
          </div>
          <div className="border-l border-current/20 pl-4">
            <p className="text-[10px] opacity-75 uppercase font-semibold">Sampling Date</p>
            <p className="font-mono">{formatDateTime(inspection.created_at)}</p>
          </div>
        </div>
      </div>

      {/* Action / API Error Banner (never fail silently) */}
      {actionError && (
        <div role="alert" className="p-4 bg-red-50 border border-red-200 rounded-xl flex items-center gap-3 text-xs text-[#991B1B]">
          <AlertOctagon className="w-5 h-5 shrink-0" />
          <span>{actionError}</span>
        </div>
      )}

      {/* Retake Photo Warning Banner */}
      {retakeImages.length > 0 && (
        <div className="rounded-xl p-4 border border-amber-300 bg-amber-50 text-[#854D0E] flex items-start gap-3">
          <AlertTriangle className="w-5 h-5 text-[#dd5b00] shrink-0 mt-0.5" />
          <div className="text-xs space-y-1">
            <p className="font-bold uppercase tracking-wide">
              Retake Photo Warning — OCR Suppressed for Low-Quality Surface{retakeImages.length > 1 ? 's' : ''}
            </p>
            <p className="opacity-90">
              {retakeImages.map((im) => im.surface_type).join(', ')} image{retakeImages.length > 1 ? 's failed' : ' failed'} sharpness/resolution checks. No synthetic declarations were fabricated; please capture a clearer photo.
            </p>
            <ul className="list-disc pl-4 space-y-0.5 font-medium">
              {retakeImages.map((im) => (
                <li key={im.id}>
                  <span className="font-bold">{im.surface_type}:</span>{' '}
                  {im.quality_metadata?.issues?.length
                    ? im.quality_metadata.issues.join(' | ')
                    : `Quality score ${Math.round((im.quality_score || 0) * 100)}%`}
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}

      {/* Pack Dimensions (mm) Form for Rule 7 PDP Font Check */}
      <form
        onSubmit={handleSaveDimensions}
        className="bg-white rounded-xl border border-[#e6e6e6] p-4 flex flex-col md:flex-row md:items-end justify-between gap-3"
      >
        <div className="flex-1">
          <p className="text-xs font-bold text-[#000000]">
            Physical Pack Dimensions (mm) — Rule 7 Font Size &amp; PDP Verification
          </p>
          <p className="text-[11px] text-[#615d59] mb-2">
            {inspection.pack_height_mm && inspection.pack_width_mm
              ? `Measured: ${inspection.pack_height_mm} × ${inspection.pack_width_mm}${inspection.pack_depth_mm ? ` × ${inspection.pack_depth_mm}` : ''} mm (${inspection.package_shape || 'RECTANGULAR'})`
              : 'No dimensions provided — Rule 7 check reports "Cannot verify" until measured.'}
          </p>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
            <select
              value={dimShape}
              onChange={(e) => setDimShape(e.target.value)}
              className="px-2.5 py-1.5 border border-[#e6e6e6] rounded-md bg-[#f6f5f4]"
            >
              <option value="RECTANGULAR">Rectangular</option>
              <option value="CYLINDRICAL">Cylindrical</option>
              <option value="POUCH_IRREGULAR">Pouch</option>
            </select>
            <input
              type="number"
              min="1"
              step="0.1"
              placeholder="Height (mm)"
              value={dimHeight}
              onChange={(e) => setDimHeight(e.target.value)}
              className="px-2.5 py-1.5 border border-[#e6e6e6] rounded-md bg-[#f6f5f4]"
            />
            <input
              type="number"
              min="1"
              step="0.1"
              placeholder="Width (mm)"
              value={dimWidth}
              onChange={(e) => setDimWidth(e.target.value)}
              className="px-2.5 py-1.5 border border-[#e6e6e6] rounded-md bg-[#f6f5f4]"
            />
            <input
              type="number"
              min="1"
              step="0.1"
              placeholder="Depth (mm)"
              value={dimDepth}
              onChange={(e) => setDimDepth(e.target.value)}
              className="px-2.5 py-1.5 border border-[#e6e6e6] rounded-md bg-[#f6f5f4]"
            />
          </div>
        </div>
        <button
          type="submit"
          disabled={savingDims}
          className="px-4 py-2 rounded-full text-xs font-bold bg-[#f6f5f4] text-[#0075de] border border-[#0075de]/30 hover:bg-[#e6f0fa] transition-all shrink-0 disabled:opacity-50"
        >
          {savingDims ? 'Updating & Re-checking...' : 'Update Dimensions & Re-check'}
        </button>
      </form>

      {/* Main Grid: Evidence Locator + Quality & Declarations */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left: Evidence Locator with Heatmap Support */}
        <div className="lg:col-span-7 space-y-4">
          <EvidenceViewer
            inspectionId={inspection.id}
            images={inspection.images || []}
            selectedResult={selectedResult}
            declarations={inspection.declarations || []}
          />
        </div>

        {/* Right: Quality & Extracted Declarations */}
        <div className="lg:col-span-5 space-y-4">
          {/* OpenCV Quality Cards for Uploaded Surfaces */}
          <div className="space-y-3">
            <h3 className="font-bold text-xs text-[#000000] uppercase tracking-wider">
              OpenCV Image Quality Engine Results
            </h3>
            {(inspection.images || []).map((img) => (
              <ImageQualityCard key={img.id} image={img} />
            ))}
          </div>

          {/* Extracted Structured Declarations Table */}
          <div className="bg-white rounded-xl border border-[#e6e6e6] p-4 elevation-0">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-2.5 pb-2 border-b border-[#e6e6e6]">
              <h3 className="font-bold text-xs text-[#000000] uppercase tracking-wider">
                Extracted Legal Declarations
              </h3>
              <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-amber-50 text-[#854D0E] border border-amber-200">
                AI-extracted: verify against the pack
              </span>
            </div>
            <div className="space-y-2">
              {(inspection.declarations || []).length === 0 ? (
                <div className="text-center py-4">
                  <p className="text-xs text-[#615d59]">No declarations parsed yet.</p>
                  <button
                    onClick={handleReprocess}
                    className="mt-2 text-xs text-[#0075de] font-semibold underline"
                  >
                    Click to extract via WinOCR
                  </button>
                </div>
              ) : (
                (inspection.declarations || []).map((d) => (
                  <div key={d.id} className="p-2.5 rounded-lg bg-[#f6f5f4] border border-[#e6e6e6] text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-bold text-[#000000]">{(d.field_name || d.field || '').replace('_', ' ').toUpperCase()}</span>
                      <div className="flex items-center gap-2">
                        <span className="text-[10px] font-medium text-[#854D0E]">
                          AI-extracted: verify against the pack
                        </span>
                        <span className="text-[10px] text-[#0075de] font-mono">
                          {Math.round((d.confidence ?? 0.0) * 100)}% conf
                        </span>
                      </div>
                    </div>
                    <p className="font-mono text-[11px] text-[#31302e] mt-1 break-words">
                      {d.reviewer_value || d.normalized_value || d.detected_value}
                    </p>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      </div>

      {/* AI Deep Statutory Legal Analysis Card */}
      <div className="bg-gradient-to-br from-white to-[#f8faff] rounded-xl border border-[#c7dcfb] p-5 elevation-0 shadow-xs">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-[#e2e8f0]">
          <div className="flex items-center gap-2.5">
            <div className="p-2 rounded-lg bg-[#0075de]/10 text-[#0075de]">
              <BrainCircuit className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h3 className="text-sm font-bold text-[#000000]">AI Statutory Reasoning & LLM Intelligence</h3>
                <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-blue-100 text-[#0075de] border border-blue-200">
                  {llmStatus?.connected ? `Ollama (${llmStatus.active_model}) Active` : 'Deterministic Fallback Active'}
                </span>
              </div>
              <p className="text-xs text-[#615d59]">
                Automated legal synthesis across Legal Metrology (Packaged Commodities) Rules, 2011 & Gazette Amendments
              </p>
            </div>
          </div>

          <button
            onClick={handleRunAiAnalysis}
            disabled={loadingAi}
            className="flex items-center gap-1.5 px-4 py-2 rounded-full text-xs font-bold bg-[#0075de] text-white hover:bg-[#005bab] transition-all shadow-xs disabled:opacity-50 shrink-0"
          >
            {loadingAi ? (
              <>
                <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                <span>Synthesizing Legal Analysis...</span>
              </>
            ) : (
              <>
                <Sparkles className="w-3.5 h-3.5" />
                <span>{aiAnalysis ? 'Refresh AI Analysis' : 'Run Deep LLM Legal Analysis'}</span>
              </>
            )}
          </button>
        </div>

        {/* AI Analysis Content */}
        {aiAnalysis ? (
          <div className="mt-4 space-y-4 text-xs">
            {/* Executive Summary */}
            <div className="p-3.5 rounded-lg bg-white border border-[#e2e8f0] shadow-2xs">
              <p className="font-bold text-[#000000] mb-1 flex items-center gap-1.5">
                <Bot className="w-4 h-4 text-[#0075de]" />
                Executive Statutory Summary
              </p>
              <p className="text-[#334155] leading-relaxed">{aiAnalysis.executive_summary}</p>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              {/* Risk Level */}
              <div className="p-3.5 rounded-lg bg-white border border-[#e2e8f0] shadow-2xs">
                <p className="text-[11px] font-bold uppercase text-[#615d59] mb-1">Assessed Risk Level</p>
                <div className="flex items-center gap-2">
                  <span
                    className={`text-xs font-bold px-2.5 py-1 rounded-full ${
                      aiAnalysis.risk_level === 'LOW'
                        ? 'bg-green-100 text-green-800'
                        : aiAnalysis.risk_level === 'MEDIUM'
                        ? 'bg-amber-100 text-amber-800'
                        : 'bg-red-100 text-red-800'
                    }`}
                  >
                    {aiAnalysis.risk_level} RISK
                  </span>
                  <span className="text-[11px] text-[#615d59]">under Section 36</span>
                </div>
              </div>

              {/* Applicable Legal Sections */}
              <div className="p-3.5 rounded-lg bg-white border border-[#e2e8f0] shadow-2xs md:col-span-2">
                <p className="text-[11px] font-bold uppercase text-[#615d59] mb-1">Applicable Legal Provisions</p>
                <div className="flex flex-wrap gap-1.5">
                  {(aiAnalysis.legal_sections || []).map((sec: string, idx: number) => (
                    <span key={idx} className="px-2 py-0.5 rounded-md bg-slate-100 text-slate-700 font-mono text-[10px]">
                      {sec}
                    </span>
                  ))}
                </div>
              </div>
            </div>

            {/* Officer Recommendations */}
            {aiAnalysis.recommendations && aiAnalysis.recommendations.length > 0 && (
              <div className="p-3.5 rounded-lg bg-amber-50/70 border border-amber-200/80">
                <p className="font-bold text-[#854D0E] mb-1.5 flex items-center gap-1.5">
                  <AlertOctagon className="w-4 h-4 text-[#dd5b00]" />
                  Inspector Actionable Recommendations
                </p>
                <ul className="space-y-1 pl-4 list-disc text-[#713f12]">
                  {aiAnalysis.recommendations.map((rec: string, idx: number) => (
                    <li key={idx}>{rec}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        ) : (
          <div className="py-4 text-center text-xs text-[#615d59]">
            Click <b>"Run Deep LLM Legal Analysis"</b> to generate structured statutory explanations, risk assessments, and non-delegated officer guidance.
          </div>
        )}
      </div>

      {/* Compliance Matrix Table */}
      <div>
        <ComplianceMatrix
          results={inspection.compliance_results || []}
          onSelectResult={(r) => setSelectedResult(r)}
          selectedResultId={selectedResult?.id}
          onOpenReviewModal={handleOpenReview}
        />
      </div>

      {/* Audit Timeline */}
      <div>
        <AuditTimeline events={inspection.audit_events || []} />
      </div>

      {/* Manual Review Modal */}
      <ReviewModal
        isOpen={reviewModalOpen}
        onClose={() => setReviewModalOpen(false)}
        result={reviewTargetResult}
        onSubmitAction={handleSubmitReviewAction}
      />
    </div>
  );
}
