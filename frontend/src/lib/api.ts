import {
  DashboardSummary,
  Inspection,
  PackageImage,
  ComplianceResult,
  DefectInspection,
  DefectAnalyzeResult,
  DefectVideoSummary,
  DefectDetection,
  DefectAnalytics,
  DefectLogItem,
  DefectDetectorStatus,
  LiveFrameResult,
  EdgeBenchmarkReport,
  ParetoAnalysis,
  ReferenceComparisonResult,
  JetsonProfile,
  AnomalyPrediction,
  PLCStatus
} from './types';

export const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:8000/api/v1';
export const BACKEND_BASE = API_BASE.replace(/\/api\/v1\/?$/, '');

const DEFAULT_TIMEOUT_MS = 25000;
const LONG_SCAN_TIMEOUT_MS = 120000;
let activeApiBase = API_BASE;

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

export function getApiBase(): string {
  return activeApiBase || API_BASE;
}

export function getBackendBase(): string {
  const base = getApiBase();
  if (base.startsWith('/')) {
    return typeof window !== 'undefined' ? window.location.origin : BACKEND_BASE;
  }
  return base.replace(/\/api\/v1\/?$/, '');
}

function getCandidateApiBases(): string[] {
  const candidates: string[] = [];
  if (activeApiBase) candidates.push(activeApiBase);
  if (process.env.NEXT_PUBLIC_API_URL) candidates.push(process.env.NEXT_PUBLIC_API_URL);
  if (typeof window !== 'undefined' && window.location?.hostname) {
    const proto = window.location.protocol === 'https:' ? 'https:' : 'http:';
    const host = window.location.hostname;
    candidates.push(`${proto}//${host}:8000/api/v1`);
    candidates.push(`${proto}//${host}:8080/api/v1`);
  }
  candidates.push('http://127.0.0.1:8000/api/v1');
  candidates.push('http://localhost:8000/api/v1');
  candidates.push('http://127.0.0.1:8080/api/v1');
  candidates.push('http://localhost:8080/api/v1');
  if (typeof window !== 'undefined') candidates.push('/api/v1');
  return Array.from(new Set(candidates));
}

function extractApiEndpoint(url: string): { isApiCall: boolean; endpoint: string } {
  for (const prefix of [
    activeApiBase,
    API_BASE,
    'http://localhost:8000/api/v1',
    'http://127.0.0.1:8000/api/v1',
    'http://localhost:8080/api/v1',
    'http://127.0.0.1:8080/api/v1',
    '/api/v1',
  ]) {
    if (prefix && url.startsWith(prefix)) {
      return { isApiCall: true, endpoint: url.substring(prefix.length) };
    }
  }
  return { isApiCall: false, endpoint: url };
}

async function parseErrorDetail(res: Response): Promise<string> {
  let errorDetail = `HTTP Error ${res.status}: ${res.statusText}`;
  try {
    const errJson = await res.json();
    if (errJson?.detail) {
      errorDetail = typeof errJson.detail === 'string' ? errJson.detail : JSON.stringify(errJson.detail);
    }
  } catch {
    // ignore non-JSON body
  }
  if (
    res.status === 401 ||
    /missing bearer token|could not validate credentials|not authenticated|token.*expired/i.test(errorDetail)
  ) {
    if (typeof window !== 'undefined') {
      localStorage.removeItem('token');
      localStorage.removeItem('user');
      window.dispatchEvent(new Event('parakhmaan-auth-changed'));
    }
    return 'Please sign in again.';
  }
  return errorDetail;
}

async function fetchWithTimeout(
  targetUrl: string,
  init: RequestInit,
  timeoutMs: number
): Promise<Response> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(targetUrl, { ...init, signal: controller.signal });
  } catch (err: any) {
    if (err?.name === 'AbortError') {
      throw new ApiError(408, `Request timed out after ${Math.round(timeoutMs / 1000)}s while waiting for server response.`);
    }
    throw err;
  } finally {
    clearTimeout(timer);
  }
}

function getAuthHeaders(): Record<string, string> {
  if (typeof window === 'undefined') return {};
  const token = localStorage.getItem('token');
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export function getStorageUrl(filePath?: string): string {
  if (!filePath) return '';
  if (filePath.startsWith('http') || filePath.startsWith('data:')) return filePath;
  const norm = filePath.replace(/\\/g, '/');
  const idx = norm.indexOf('storage');
  return idx !== -1 ? `${getBackendBase()}/${norm.substring(idx)}` : filePath;
}

async function postForm<T>(
  url: string,
  formData: FormData,
  timeoutMs: number = LONG_SCAN_TIMEOUT_MS
): Promise<T> {
  const { isApiCall, endpoint } = extractApiEndpoint(url);

  if (!isApiCall) {
    const res = await fetchWithTimeout(url, { method: 'POST', headers: getAuthHeaders(), body: formData }, timeoutMs);
    if (!res.ok) throw new ApiError(res.status, await parseErrorDetail(res));
    return res.json() as Promise<T>;
  }

  let lastError: any = null;
  for (const base of getCandidateApiBases()) {
    const targetUrl = `${base}${endpoint}`;
    try {
      const res = await fetchWithTimeout(
        targetUrl,
        { method: 'POST', headers: getAuthHeaders(), body: formData },
        timeoutMs
      );
      activeApiBase = base;
      if (!res.ok) {
        throw new ApiError(res.status, await parseErrorDetail(res));
      }
      return (await res.json()) as Promise<T>;
    } catch (err: any) {
      lastError = err;
      if (err instanceof ApiError) throw err;
      continue;
    }
  }
  throw lastError || new Error(`Failed to connect to Legal Metrology Backend API (${API_BASE})`);
}

async function fetchJson<T>(
  url: string,
  init?: RequestInit,
  timeoutMs: number = DEFAULT_TIMEOUT_MS
): Promise<T> {
  const headers = {
    Accept: 'application/json',
    ...getAuthHeaders(),
    ...init?.headers,
  };

  const { isApiCall, endpoint } = extractApiEndpoint(url);

  if (!isApiCall) {
    const res = await fetchWithTimeout(url, { ...init, headers }, timeoutMs);
    if (!res.ok) throw new ApiError(res.status, await parseErrorDetail(res));
    return res.json() as Promise<T>;
  }

  let lastError: any = null;
  for (const base of getCandidateApiBases()) {
    const targetUrl = `${base}${endpoint}`;
    try {
      const res = await fetchWithTimeout(targetUrl, { ...init, headers }, timeoutMs);
      activeApiBase = base;
      if (!res.ok) {
        throw new ApiError(res.status, await parseErrorDetail(res));
      }
      return (await res.json()) as Promise<T>;
    } catch (err: any) {
      lastError = err;
      if (err instanceof ApiError) {
        throw err;
      }
      continue;
    }
  }

  throw lastError || new Error(`Failed to connect to Legal Metrology Backend API (${API_BASE})`);
}

export const api = {
  // Auth
  async login(email: string, password: string = 'demo'): Promise<any> {
    const data = await fetchJson<any>(`${API_BASE}/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    });
    if (typeof window !== 'undefined' && data?.access_token) {
      localStorage.setItem('token', data.access_token);
      localStorage.setItem('user', JSON.stringify(data.user));
      window.dispatchEvent(new Event('parakhmaan-auth-changed'));
    }
    return data;
  },

  async getMe(): Promise<any> {
    return fetchJson<any>(`${API_BASE}/auth/me`);
  },

  // Demo Seeding
  async seedDemoData(): Promise<any> {
    return fetchJson(`${API_BASE}/demo/seed`, {
      method: 'POST',
    });
  },

  // RAG Question Answering
  async askRuleBook(query: string): Promise<{
    answer: string;
    citations: Array<{ source: string; page: number; text_snippet: string }>;
  }> {
    return fetchJson(`${API_BASE}/rag/ask`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query }),
    });
  },

  // Dashboard
  async getDashboardSummary(): Promise<DashboardSummary> {
    return fetchJson<DashboardSummary>(`${API_BASE}/dashboard/summary`);
  },

  // Inspections CRUD & Lifecycle
  async listInspections(params?: { outcome?: string; search?: string }): Promise<Inspection[]> {
    const url = new URL(`${API_BASE}/inspections`);
    if (params?.outcome) url.searchParams.set('outcome', params.outcome);
    if (params?.search) url.searchParams.set('search', params.search);
    return fetchJson<Inspection[]>(url.toString());
  },

  async createInspection(data: {
    product_name?: string;
    brand_name?: string;
    category?: string;
    location?: string;
    notes?: string;
    pack_height_mm?: number;
    pack_width_mm?: number;
    pack_depth_mm?: number;
    package_shape?: string;
  }): Promise<Inspection> {
    return fetchJson<Inspection>(`${API_BASE}/inspections`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
  },

  async updateInspection(
    id: string,
    data: {
      product_name?: string;
      brand_name?: string;
      category?: string;
      location?: string;
      notes?: string;
      pack_height_mm?: number | null;
      pack_width_mm?: number | null;
      pack_depth_mm?: number | null;
      package_shape?: string;
    }
  ): Promise<Inspection> {
    return fetchJson<Inspection>(`${API_BASE}/inspections/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
  },

  async getInspection(id: string): Promise<Inspection> {
    return fetchJson<Inspection>(`${API_BASE}/inspections/${id}`);
  },

  async getImagePreviewUrl(file: File): Promise<string> {
    const isHeif = /\.(heic|heif)$/i.test(file.name) || /image\/hei[cf]/i.test(file.type);
    if (!isHeif) {
      return URL.createObjectURL(file);
    }
    const formData = new FormData();
    formData.append('file', file);
    const res = await postForm<{ preview_data_url: string }>(
      `${getApiBase()}/inspections/preview`,
      formData,
      DEFAULT_TIMEOUT_MS
    );
    if (!res.preview_data_url) {
      throw new Error('Server returned empty preview for HEIC/HEIF file.');
    }
    return res.preview_data_url;
  },

  async uploadImage(
    inspectionId: string,
    file: File,
    surfaceType: string,
    ocrMode: 'quick' | 'accurate' = 'accurate'
  ): Promise<PackageImage> {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('surface_type', surfaceType);
    formData.append('ocr_mode', ocrMode);
    return postForm<PackageImage>(
      `${getApiBase()}/inspections/${inspectionId}/images`,
      formData,
      LONG_SCAN_TIMEOUT_MS
    );
  },

  async captureCameraImage(
    inspectionId: string,
    base64Data: string,
    surfaceType: string
  ): Promise<PackageImage> {
    return fetchJson<PackageImage>(
      `${getApiBase()}/inspections/${inspectionId}/images/capture`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          image_base64: base64Data,
          surface_type: surfaceType,
        }),
      },
      LONG_SCAN_TIMEOUT_MS
    );
  },

  async processInspection(id: string): Promise<Inspection> {
    return fetchJson<Inspection>(
      `${getApiBase()}/inspections/${id}/process`,
      { method: 'POST' },
      LONG_SCAN_TIMEOUT_MS
    );
  },

  async reprocessInspection(id: string, ocrMode: 'quick' | 'accurate' = 'accurate'): Promise<Inspection> {
    return fetchJson<Inspection>(
      `${getApiBase()}/inspections/${id}/reprocess?ocr_mode=${encodeURIComponent(ocrMode)}`,
      { method: 'POST' },
      LONG_SCAN_TIMEOUT_MS
    );
  },

  async finalizeInspection(
    id: string,
    data: { final_remarks?: string; override_status?: string }
  ): Promise<Inspection> {
    return fetchJson<Inspection>(`${API_BASE}/inspections/${id}/finalize`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
  },

  // Heatmap & Evidence
  async getImageHeatmap(
    inspectionId: string,
    imageId: string
  ): Promise<{ heatmap_data_url: string }> {
    return fetchJson<{ heatmap_data_url: string }>(
      `${API_BASE}/inspections/${inspectionId}/heatmap/${imageId}`
    );
  },

  // AI Deep Analysis & LLM Status
  async getDeepAiAnalysis(id: string): Promise<any> {
    return fetchJson(`${API_BASE}/inspections/${id}/ai-analysis`, {
      method: 'POST',
    });
  },

  async getLlmStatus(): Promise<any> {
    return fetchJson(`${API_BASE}/llm/status`);
  },

  // Review Actions
  async submitReviewAction(
    inspectionId: string,
    actionData: {
      target_field: string;
      action_type: string;
      previous_value?: string;
      new_value?: string;
      reason?: string;
    }
  ): Promise<any> {
    return fetchJson(`${API_BASE}/reviews/${inspectionId}/review`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(actionData),
    });
  },

  // Report URL helpers (PDF & Editable formats)
  getReportUrl(id: string): string {
    return `${getApiBase()}/reports/${id}/report`;
  },

  getDocxUrl(id: string): string {
    return `${getApiBase()}/reports/${id}/docx`;
  },

  getXlsxUrl(id: string): string {
    return `${getApiBase()}/reports/${id}/xlsx`;
  },

  getCsvUrl(id: string): string {
    return `${getApiBase()}/reports/${id}/csv`;
  },

  async verifyDocumentIntegrity(inspectionId: string, pdfSha256?: string): Promise<any> {
    const qs = pdfSha256 ? `?pdf_sha256=${encodeURIComponent(pdfSha256)}` : '';
    return fetchJson(`${getApiBase()}/audit/verify/document/${encodeURIComponent(inspectionId)}${qs}`);
  },

  async verifyAuditChain(): Promise<any> {
    return fetchJson(`${getApiBase()}/audit/verify`);
  },

  // Inspector Statutory Tools
  async getRulesDatabase(): Promise<any> {
    return fetchJson(`${API_BASE}/tools/rules-database`);
  },

  async getSchedules(): Promise<any> {
    return fetchJson(`${API_BASE}/tools/schedules`);
  },

  async calculateMPE(quantity: number, unit: string): Promise<any> {
    return fetchJson(`${API_BASE}/tools/mpe-calculate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ quantity, unit }),
    });
  },

  async evaluateLotSampling(data: {
    lot_size: number;
    declared_quantity: number;
    unit: string;
    measured_weights: number[];
  }): Promise<any> {
    return fetchJson(`${API_BASE}/tools/lot-sample-evaluate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
  },

  async calculatePDPFont(data: {
    package_shape: string;
    height_cm: number;
    width_cm: number;
    depth_or_diameter_cm: number;
  }): Promise<any> {
    return fetchJson(`${API_BASE}/tools/pdp-font-check`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
  },
};

export const defectApi = {
  async getStatus(): Promise<DefectDetectorStatus> {
    return fetchJson<DefectDetectorStatus>(`${API_BASE}/defects/status`);
  },

  async seedDemoData(): Promise<any> {
    return fetchJson(`${API_BASE}/defects/demo/seed`, { method: 'POST' });
  },

  async createInspection(data: {
    product_name?: string;
    brand_name?: string;
    category?: string;
    location?: string;
    notes?: string;
  }): Promise<DefectInspection> {
    return fetchJson<DefectInspection>(`${API_BASE}/defects/inspections`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
  },

  async listInspections(params?: { outcome?: string; search?: string }): Promise<DefectInspection[]> {
    const url = new URL(`${API_BASE}/defects/inspections`);
    if (params?.outcome) url.searchParams.set('outcome', params.outcome);
    if (params?.search) url.searchParams.set('search', params.search);
    return fetchJson<DefectInspection[]>(url.toString());
  },

  async getInspection(id: string): Promise<DefectInspection> {
    return fetchJson<DefectInspection>(`${API_BASE}/defects/inspections/${id}`);
  },

  async uploadReference(inspectionId: string, file: File): Promise<PackageImage> {
    const formData = new FormData();
    formData.append('file', file);
    return postForm<PackageImage>(`${API_BASE}/defects/inspections/${inspectionId}/reference`, formData);
  },

  async analyzeImage(inspectionId: string, file: File, surfaceType = 'SURFACE'): Promise<DefectAnalyzeResult> {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('surface_type', surfaceType);
    return postForm<DefectAnalyzeResult>(`${API_BASE}/defects/inspections/${inspectionId}/analyze`, formData);
  },

  async analyzeCapture(inspectionId: string, base64Data: string, surfaceType = 'SURFACE'): Promise<DefectAnalyzeResult> {
    return fetchJson<DefectAnalyzeResult>(`${API_BASE}/defects/inspections/${inspectionId}/capture`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ image_base64: base64Data, surface_type: surfaceType }),
    });
  },

  async analyzeVideo(
    inspectionId: string,
    file: File,
    options?: { sampleFps?: number; maxFrames?: number }
  ): Promise<DefectVideoSummary> {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('sample_fps', String(options?.sampleFps ?? 2));
    formData.append('max_frames', String(options?.maxFrames ?? 40));
    return postForm<DefectVideoSummary>(`${API_BASE}/defects/inspections/${inspectionId}/video`, formData);
  },

  async analyzeLiveFrame(base64Data: string, options?: { maxSide?: number; inspectionId?: string; productId?: string; sessionId?: string; enrolledOnly?: boolean }): Promise<LiveFrameResult> {
    return fetchJson<LiveFrameResult>(`${API_BASE}/defects/analyze-frame`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        image_base64: base64Data,
        max_side: options?.maxSide ?? 640,
        inspection_id: options?.inspectionId,
        product_id: options?.productId,
        session_id: options?.sessionId,
        enrolled_only: options?.enrolledOnly ?? true,
      }),
    });
  },

  async enrollAnomalyProduct(productId: string, imagesBase64: string[], kStd: number = 3.0): Promise<{ product_id: string; sample_count: number; threshold: number; coreset_size: number }> {
    return fetchJson(`${API_BASE}/defects/anomaly/enroll`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        product_id: productId,
        images_base64: imagesBase64,
        k_std: kStd,
      }),
    });
  },

  async listAnomalyModels(): Promise<{ models: Array<{ product_id: string; threshold: number; sample_count: number; enrolled_at: string; file_size_kb: number }> }> {
    return fetchJson(`${API_BASE}/defects/anomaly/models`);
  },

  async deleteImage(inspectionId: string, imageId: string): Promise<any> {
    return fetchJson(`${API_BASE}/defects/inspections/${inspectionId}/images/${imageId}`, { method: 'DELETE' });
  },

  async submitFeedback(
    detectionId: string,
    data: { action: 'CONFIRM' | 'REJECT' | 'RELABEL'; defect_type?: string; note?: string }
  ): Promise<{ detection: DefectDetection; overall_outcome: string; training_sample_saved: boolean }> {
    return fetchJson(`${API_BASE}/defects/detections/${detectionId}/feedback`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
  },

  async finalizeInspection(
    id: string,
    data: { final_remarks?: string; override_outcome?: string }
  ): Promise<DefectInspection> {
    return fetchJson<DefectInspection>(`${API_BASE}/defects/inspections/${id}/finalize`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
  },

  async getOverlay(inspectionId: string, imageId: string): Promise<{ overlay_data_url: string }> {
    return fetchJson(`${API_BASE}/defects/inspections/${inspectionId}/overlay/${imageId}`);
  },

  getReportUrl(id: string): string {
    return `${getApiBase()}/defects/inspections/${id}/report`;
  },

  async getAnalytics(params?: { days?: number; product?: string }): Promise<DefectAnalytics> {
    const url = new URL(`${API_BASE}/defects/analytics`);
    if (params?.days) url.searchParams.set('days', String(params.days));
    if (params?.product) url.searchParams.set('product', params.product);
    return fetchJson<DefectAnalytics>(url.toString());
  },

  async getLog(params?: {
    defect_type?: string;
    severity?: string;
    reviewer_status?: string;
    product?: string;
    limit?: number;
    offset?: number;
  }): Promise<{ total: number; items: DefectLogItem[] }> {
    const url = new URL(`${API_BASE}/defects/log`);
    Object.entries(params || {}).forEach(([k, v]) => {
      if (v !== undefined && v !== '') url.searchParams.set(k, String(v));
    });
    return fetchJson(url.toString());
  },

  async getBenchmarks(): Promise<{
    edge_benchmark: EdgeBenchmarkReport | null;
    comparative_evaluation: any | null;
    system_status: DefectDetectorStatus;
  }> {
    return fetchJson(`${API_BASE}/defects/benchmarks`);
  },

  async getModelStatus(): Promise<{
    detector_status: DefectDetectorStatus;
    metadata: any;
    classes: string[];
    supported_profiles: string[];
  }> {
    return fetchJson(`${API_BASE}/defects/models/status`);
  },

  async compareGoldenReference(data: {
    inspected_image_base64: string;
    reference_image_base64?: string;
    inspection_id?: string;
    profile_name?: string;
  }): Promise<ReferenceComparisonResult> {
    return fetchJson<ReferenceComparisonResult>(`${API_BASE}/defects/reference/compare`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
  },

  async getParetoAnalytics(days?: number): Promise<ParetoAnalysis> {
    const url = new URL(`${API_BASE}/defects/analytics/pareto`);
    if (days) url.searchParams.set('days', String(days));
    return fetchJson<ParetoAnalysis>(url.toString());
  },

  async exportReviewedDataset(): Promise<{
    status: string;
    total_samples: number;
    class_distribution: Record<string, number>;
    manifest_path: string;
    message: string;
  }> {
    return fetchJson(`${API_BASE}/defects/dataset/export`, { method: 'POST' });
  },

  async getJetsonProfile(): Promise<JetsonProfile> {
    return fetchJson<JetsonProfile>(`${API_BASE}/defects/models/jetson-profile`);
  },

  async quantizeModel(): Promise<any> {
    return fetchJson(`${API_BASE}/defects/models/quantize`, { method: 'POST' });
  },

  async switchPrecision(precision: 'FP32' | 'INT8'): Promise<DefectDetectorStatus> {
    return fetchJson<DefectDetectorStatus>(`${API_BASE}/defects/models/precision?precision=${precision}`, { method: 'POST' });
  },

  async predictAnomaly(data: { frame_base64?: string }): Promise<AnomalyPrediction> {
    const formData = new FormData();
    if (data.frame_base64) formData.append('frame_base64', data.frame_base64);
    return postForm<AnomalyPrediction>(`${API_BASE}/defects/anomaly/predict`, formData);
  },

  async getPLCStatus(): Promise<PLCStatus> {
    return fetchJson<PLCStatus>(`${API_BASE}/defects/plc/status`);
  },

  async triggerPLCReject(params?: {
    duration_ms?: number;
    defect_class?: string;
    confidence?: number;
  }): Promise<any> {
    const url = new URL(`${API_BASE}/defects/plc/trigger`);
    if (params?.duration_ms) url.searchParams.set('duration_ms', String(params.duration_ms));
    if (params?.defect_class) url.searchParams.set('defect_class', params.defect_class);
    if (params?.confidence) url.searchParams.set('confidence', String(params.confidence));
    return fetchJson(url.toString(), { method: 'POST' });
  },

  async configurePLC(config: {
    host?: string;
    port?: number;
    protocol?: string;
    simulation_mode?: boolean;
    default_pulse_ms?: number;
  }): Promise<PLCStatus> {
    return fetchJson<PLCStatus>(`${API_BASE}/defects/plc/config`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(config),
    });
  },
};
