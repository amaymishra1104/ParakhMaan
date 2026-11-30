'use client';

import React, { useRef, useState, useEffect } from 'react';
import { Camera, X, Check, AlertTriangle, Layers, Sparkles, Upload, Loader2, Play } from 'lucide-react';
import { defectApi } from '@/lib/api';

interface EnrollProductModalProps {
  isOpen: boolean;
  onClose: () => void;
  onEnrolled: (productId: string) => void;
}

export default function EnrollProductModal({
  isOpen,
  onClose,
  onEnrolled,
}: EnrollProductModalProps) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [stream, setStream] = useState<MediaStream | null>(null);

  const [productId, setProductId] = useState('');
  const [frames, setFrames] = useState<string[]>([]);
  const [isCapturingBurst, setIsCapturingBurst] = useState(false);
  const [targetBurstCount, setTargetBurstCount] = useState(15);
  const [isEnrolling, setIsEnrolling] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<{
    product_id: string;
    sample_count: number;
    threshold: number;
    coreset_size: number;
  } | null>(null);

  useEffect(() => {
    if (isOpen) {
      startCamera();
      setError(null);
      setSuccess(null);
    } else {
      stopCamera();
      setFrames([]);
      setIsCapturingBurst(false);
    }
    return () => {
      stopCamera();
    };
  }, [isOpen]);

  const startCamera = async () => {
    try {
      if (!navigator.mediaDevices?.getUserMedia) return;
      const ms = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'environment', width: { ideal: 640 }, height: { ideal: 480 } },
        audio: false,
      });
      setStream(ms);
      if (videoRef.current) {
        videoRef.current.srcObject = ms;
      }
    } catch (err: any) {
      console.warn('Webcam not accessible for enrollment:', err);
    }
  };

  const stopCamera = () => {
    if (stream) {
      stream.getTracks().forEach((t) => t.stop());
      setStream(null);
    }
  };

  const grabFrame = (): string | null => {
    if (!videoRef.current || !canvasRef.current) return null;
    const v = videoRef.current;
    const c = canvasRef.current;
    if (v.readyState < 2 || !v.videoWidth) return null;
    c.width = v.videoWidth;
    c.height = v.videoHeight;
    const ctx = c.getContext('2d');
    if (!ctx) return null;
    ctx.drawImage(v, 0, 0, c.width, c.height);
    return c.toDataURL('image/jpeg', 0.85);
  };

  const handleBurstCapture = async () => {
    if (isCapturingBurst) return;
    setIsCapturingBurst(true);
    setError(null);
    const collected: string[] = [...frames];

    for (let i = 0; i < targetBurstCount; i++) {
      const f = grabFrame();
      if (f) {
        collected.push(f);
        setFrames([...collected]);
      }
      await new Promise((r) => setTimeout(r, 280));
    }
    setIsCapturingBurst(false);
  };

  const handleFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (!files) return;
    Array.from(files).forEach((file) => {
      const reader = new FileReader();
      reader.onload = (ev) => {
        if (ev.target?.result && typeof ev.target.result === 'string') {
          setFrames((prev) => [...prev, ev.target!.result as string]);
        }
      };
      reader.readAsDataURL(file);
    });
  };

  const handleEnroll = async () => {
    const cleanId = productId.trim().replace(/\s+/g, '_').toLowerCase();
    if (!cleanId) {
      setError('Please provide a Product ID / Name.');
      return;
    }
    if (frames.length < 2) {
      setError('At least 2 clean frames are required (10-30 recommended).');
      return;
    }
    setIsEnrolling(true);
    setError(null);
    try {
      const res = await defectApi.enrollAnomalyProduct(cleanId, frames, 3.0);
      setSuccess(res);
      onEnrolled(cleanId);
    } catch (err: any) {
      setError(err?.message || 'Failed to enroll PatchCore memory bank.');
    } finally {
      setIsEnrolling(false);
    }
  };

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-xs p-4">
      <div className="bg-white rounded-xl max-w-2xl w-full overflow-hidden elevation-2 flex flex-col max-h-[90vh]">
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-[#e6e6e6] bg-[#f6f5f4]">
          <div className="flex items-center gap-2">
            <Sparkles className="w-5 h-5 text-[#0075de]" />
            <div>
              <h3 className="font-bold text-sm text-[#000000]">Enroll Golden Product (PatchCore Memory Bank)</h3>
              <p className="text-[11px] text-[#615d59]">Few-shot anomaly detection without manual defect training</p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-1 rounded-md text-[#615d59] hover:bg-[#e6e6e6] hover:text-[#000000] transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Content */}
        <div className="p-5 space-y-4 overflow-y-auto">
          {/* Product ID input */}
          <div>
            <label className="block text-xs font-bold text-[#31302e] mb-1">
              Product ID / Reference Identifier <span className="text-red-500">*</span>
            </label>
            <input
              type="text"
              placeholder="e.g. milkymist_cheese_block or gear_shaft_a1"
              value={productId}
              onChange={(e) => setProductId(e.target.value)}
              className="w-full px-3 py-2 text-xs border border-[#e6e6e6] rounded-md focus:outline-none focus:border-[#0075de] bg-[#f6f5f4]"
            />
            <p className="text-[10px] text-[#615d59] mt-0.5">
              Unique key used to store the ResNet18 patch memory bank in storage/anomaly_models/
            </p>
          </div>

          {/* Camera preview & burst controls */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="relative bg-black rounded-lg aspect-4/3 overflow-hidden flex items-center justify-center">
              <video ref={videoRef} autoPlay playsInline muted className="w-full h-full object-cover" />
              <canvas ref={canvasRef} className="hidden" />
              {isCapturingBurst && (
                <div className="absolute inset-0 bg-black/60 flex flex-col items-center justify-center text-white">
                  <Loader2 className="w-8 h-8 animate-spin text-[#0075de] mb-2" />
                  <span className="text-xs font-bold font-mono">
                    CAPTURING {frames.length} / {targetBurstCount} FRAMES
                  </span>
                </div>
              )}
            </div>

            <div className="flex flex-col justify-between space-y-3">
              <div className="space-y-2">
                <span className="text-xs font-bold text-[#31302e]">1. Acquire Clean Samples (10–30 frames):</span>
                <p className="text-[11px] text-[#615d59]">
                  Slowly tilt and rotate the defect-free product under normal inspection lighting.
                </p>

                <div className="flex items-center gap-2 pt-2">
                  <button
                    type="button"
                    disabled={isCapturingBurst || !stream}
                    onClick={handleBurstCapture}
                    className="flex-1 flex items-center justify-center gap-1.5 px-3 py-2 bg-[#0075de] text-white rounded-md text-xs font-bold hover:bg-[#005bab] disabled:opacity-50 transition-colors shadow-xs"
                  >
                    <Play className="w-3.5 h-3.5" />
                    Burst Capture ({targetBurstCount})
                  </button>
                  <label className="flex items-center justify-center gap-1.5 px-3 py-2 bg-[#f6f5f4] text-[#31302e] border border-[#e6e6e6] rounded-md text-xs font-medium hover:bg-[#e6e6e6] cursor-pointer">
                    <Upload className="w-3.5 h-3.5 text-[#615d59]" />
                    Upload Files
                    <input type="file" multiple accept="image/*" onChange={handleFileUpload} className="hidden" />
                  </label>
                </div>
              </div>

              {/* Frames count badge */}
              <div className="p-3 bg-[#f6f5f4] rounded-lg border border-[#e6e6e6] flex items-center justify-between">
                <div>
                  <span className="text-xs font-bold text-[#31302e]">{frames.length} Frames Collected</span>
                  <p className="text-[10px] text-[#615d59]">
                    {frames.length >= 10 ? 'Ready for optimal PatchCore coreset' : 'Add at least 10 frames for robust detection'}
                  </p>
                </div>
                {frames.length > 0 && (
                  <button
                    type="button"
                    onClick={() => setFrames([])}
                    className="text-[11px] text-[#991B1B] font-semibold hover:underline"
                  >
                    Clear All
                  </button>
                )}
              </div>
            </div>
          </div>

          {/* Frames preview gallery */}
          {frames.length > 0 && (
            <div>
              <span className="block text-[11px] font-bold text-[#31302e] mb-1.5">Collected Sample Frames:</span>
              <div className="flex gap-2 overflow-x-auto pb-2">
                {frames.map((src, idx) => (
                  <div key={idx} className="relative w-16 h-16 shrink-0 rounded border border-[#e6e6e6] overflow-hidden">
                    <img src={src} alt={`Sample ${idx + 1}`} className="w-full h-full object-cover" />
                    <span className="absolute bottom-0 right-0 bg-black/70 text-[9px] text-white px-1 font-mono">
                      #{idx + 1}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Error notification */}
          {error && (
            <div className="p-3 bg-red-50 border border-red-200 rounded-lg flex items-center gap-2 text-xs text-[#991B1B]">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {/* Success notification */}
          {success && (
            <div className="p-3 bg-green-50 border border-green-200 rounded-lg text-xs text-green-900 space-y-1">
              <div className="flex items-center gap-1.5 font-bold text-green-800">
                <Check className="w-4 h-4 text-green-600" />
                <span>Memory Bank Enrolled Successfully!</span>
              </div>
              <p className="text-[11px]">
                Product: <code className="font-mono bg-white px-1 rounded">{success.product_id}</code> · Samples: {success.sample_count} · Coreset: {success.coreset_size} patches · Calibrated Threshold: {success.threshold.toFixed(3)}
              </p>
            </div>
          )}
        </div>

        {/* Footer actions */}
        <div className="px-5 py-4 bg-[#f6f5f4] border-t border-[#e6e6e6] flex items-center justify-between">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 text-xs font-semibold text-[#615d59] hover:text-[#000000]"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={isEnrolling || frames.length < 2 || !productId.trim()}
            onClick={handleEnroll}
            className="flex items-center gap-2 px-6 py-2.5 rounded-full text-xs font-bold bg-[#0075de] text-white hover:bg-[#005bab] disabled:opacity-50 transition-all shadow-sm"
          >
            {isEnrolling ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                <span>Computing Coreset Memory Bank...</span>
              </>
            ) : success ? (
              <>
                <Check className="w-4 h-4" />
                <span>Enrolled! Done</span>
              </>
            ) : (
              <>
                <Sparkles className="w-4 h-4" />
                <span>Build Memory Bank ({frames.length} frames)</span>
              </>
            )}
          </button>
        </div>
      </div>
    </div>
  );
}
