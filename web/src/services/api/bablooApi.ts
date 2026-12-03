import type {
  AgentTaskRecord,
  AuditRecord,
  AutonomyConfig,
  CommandResponse,
  ConfirmationRecord,
  DeviceRecord,
  FilesystemApiResponse,
  FilesystemEntry,
  FilesystemRoot,
  HealthResponse,
  KnowledgeCategoryRecord,
  KnowledgeItemRecord,
  KnowledgeStatusResponse,
  KnowledgeTaskRecord,
  LiveTelemetry,
  MemoryRecord,
  MobileAppRecord,
  PairCompleteResponse,
  PairInitResponse,
  PersonalKnowledgeProfileRecord,
  ReasoningAnalysisResponse,
  ReasoningDecisionRecord,
  ReasoningPlanRecord,
  ToolRecord,
} from '../../types/babloo';

const DEFAULT_API_URL = import.meta.env.VITE_BABLOO_API_URL || 'http://127.0.0.1:8000';
const REQUEST_TIMEOUT_MS = 15000;
const STORAGE_TOKEN = 'babloo_web_jwt';

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

class BablooApiClient {
  private baseUrl: string = DEFAULT_API_URL.replace(/\/+$/, '');
  private token: string | null = null;
  public onUnauthorized: (() => void) | null = null;

  constructor() {
    if (typeof window !== 'undefined') {
      this.token = window.localStorage.getItem(STORAGE_TOKEN);
    }
  }

  setBaseUrl(url: string) {
    this.baseUrl = url.replace(/\/+$/, '');
  }

  getBaseUrl(): string {
    return this.baseUrl;
  }

  setToken(token: string | null) {
    this.token = token;
    if (typeof window !== 'undefined') {
      if (token) {
        window.localStorage.setItem(STORAGE_TOKEN, token);
      } else {
        window.localStorage.removeItem(STORAGE_TOKEN);
      }
    }
  }

  getToken(): string | null {
    if (!this.token && typeof window !== 'undefined') {
      this.token = window.localStorage.getItem(STORAGE_TOKEN);
    }
    return this.token;
  }

  hasToken(): boolean {
    return Boolean(this.getToken());
  }

  private buildHeaders(extra?: Record<string, string>): Record<string, string> {
    const headers: Record<string, string> = {
      'Content-Type': 'application/json',
      ...(extra ?? {}),
    };
    const token = this.getToken();
    if (token) {
      headers['Authorization'] = `Bearer ${token}`;
    }
    return headers;
  }

  private async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);

    const headers = this.buildHeaders(init.headers as Record<string, string> | undefined);

    try {
      const resp = await fetch(`${this.baseUrl}${path}`, {
        ...init,
        headers,
        signal: controller.signal,
      });
      if (resp.status === 401) {
        this.setToken(null);
        this.onUnauthorized?.();
      }
      if (!resp.ok) {
        const text = await resp.text().catch(() => '');
        throw new ApiError(resp.status, text || `HTTP ${resp.status}`);
      }
      return (await resp.json()) as T;
    } finally {
      clearTimeout(timer);
    }
  }

  health(): Promise<HealthResponse> {
    return this.request<HealthResponse>('/api/v1/health');
  }

  initPair(deviceName: string, scopes: string[]): Promise<PairInitResponse> {
    return this.request<PairInitResponse>('/api/v1/auth/pair/init', {
      method: 'POST',
      body: JSON.stringify({
        device_name: deviceName,
        platform: 'web',
        requested_scopes: scopes,
      }),
    });
  }

  completePair(code: string): Promise<PairCompleteResponse> {
    return this.request<PairCompleteResponse>('/api/v1/auth/pair/complete', {
      method: 'POST',
      body: JSON.stringify({
        code,
        capabilities: ['hologram_hud', 'voice_web', 'command_center'],
      }),
    });
  }

  listDevices(): Promise<DeviceRecord[]> {
    return this.request<DeviceRecord[]>('/api/v1/devices');
  }

  disconnectDevice(deviceId: string): Promise<{ disconnected: boolean }> {
    return this.request(`/api/v1/devices/${encodeURIComponent(deviceId)}/disconnect`, {
      method: 'POST',
    });
  }

  revokeDevice(deviceId: string): Promise<{ revoked: boolean }> {
    return this.request(`/api/v1/devices/${encodeURIComponent(deviceId)}`, {
      method: 'DELETE',
    });
  }

  listTools(): Promise<ToolRecord[]> {
    return this.request<ToolRecord[]>('/api/v1/tools');
  }

  submitCommand(
    text: string,
    options: {
      sessionId?: string;
      targetDeviceId?: string | null;
      preferredProvider?: 'auto' | 'ollama' | 'cloud';
      preferredLanguage?: 'auto' | 'ta' | 'ml' | 'te' | 'kn' | 'hi' | 'tanglish' | 'en';
      requestId?: string;
    } = {}
  ): Promise<CommandResponse> {
    return this.request<CommandResponse>('/api/v1/commands', {
      method: 'POST',
      body: JSON.stringify({
        text,
        session_id: options.sessionId || 'web-hud',
        target_device_id: options.targetDeviceId || null,
        preferred_provider: options.preferredProvider || 'auto',
        preferred_language: options.preferredLanguage || 'auto',
        request_id: options.requestId || null,
      }),
    });
  }

  async streamChat(
    text: string,
    onToken: (token: string, commandResult?: CommandResponse, language?: string) => void,
    signal?: AbortSignal,
    preferredProvider: 'auto' | 'ollama' | 'cloud' = 'auto',
    preferredLanguage: 'auto' | 'ta' | 'ml' | 'te' | 'kn' | 'hi' | 'tanglish' | 'en' = 'auto',
    sessionId: string = 'web-hud'
  ): Promise<void> {
    const headers: Record<string, string> = { 'Content-Type': 'application/json' };
    const token = this.getToken();
    if (token) {
      headers['Authorization'] = `Bearer ${token}`;
    }
    const resp = await fetch(`${this.baseUrl}/api/v1/commands/stream`, {
      method: 'POST',
      headers,
      body: JSON.stringify({
        text,
        session_id: sessionId,
        preferred_provider: preferredProvider,
        preferred_language: preferredLanguage,
      }),
      signal,
    });
    if (resp.status === 401) {
      this.setToken(null);
      this.onUnauthorized?.();
    }
    if (!resp.ok || !resp.body) {
      throw new ApiError(resp.status, `Stream failed (${resp.status})`);
    }
    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop() ?? '';
      for (const line of lines) {
        if (!line.startsWith('data: ')) continue;
        const payload = line.slice(6).trim();
        if (payload === '[DONE]') return;
        try {
          const parsed = JSON.parse(payload) as {
            token?: string;
            command_result?: CommandResponse;
            language?: string;
          };
          if (parsed.token !== undefined || parsed.command_result || parsed.language) {
            onToken(parsed.token ?? '', parsed.command_result, parsed.language);
          }
        } catch {
          // ignore malformed SSE line
        }
      }
    }
  }

  listPendingConfirmations(): Promise<ConfirmationRecord[]> {
    return this.request<ConfirmationRecord[]>('/api/v1/confirmations/pending');
  }

  resolveConfirmation(
    confirmationId: string,
    decision: 'approve' | 'deny',
    reason?: string
  ): Promise<Record<string, unknown>> {
    return this.request(`/api/v1/confirmations/${encodeURIComponent(confirmationId)}/resolve`, {
      method: 'POST',
      body: JSON.stringify({ decision, reason }),
    });
  }

  listMemories(q?: string): Promise<MemoryRecord[]> {
    const qs = q ? `?q=${encodeURIComponent(q)}` : '';
    return this.request<MemoryRecord[]>(`/api/v1/memory${qs}`);
  }

  createMemory(key: string, content: string, category = 'fact'): Promise<MemoryRecord> {
    return this.request<MemoryRecord>('/api/v1/memory', {
      method: 'POST',
      body: JSON.stringify({ key, content, scope: 'global', category }),
    });
  }

  deleteMemory(memoryId: string): Promise<{ deleted: boolean }> {
    return this.request(`/api/v1/memory/${encodeURIComponent(memoryId)}`, {
      method: 'DELETE',
    });
  }

  exportMemories(): Promise<{ count: number; items: MemoryRecord[] }> {
    return this.request('/api/v1/memory/export', { method: 'POST' });
  }

  listAuditLogs(limit = 50): Promise<AuditRecord[]> {
    return this.request<AuditRecord[]>(`/api/v1/audit?limit=${limit}`);
  }

  listMobileApps(): Promise<MobileAppRecord[]> {
    return this.request<MobileAppRecord[]>('/api/v1/mobile/apps');
  }

  getVoiceStatus(): Promise<Record<string, unknown>> {
    return this.request('/api/v1/voice/status');
  }

  getTelemetry(): Promise<LiveTelemetry> {
    return this.request<LiveTelemetry>('/api/v1/telemetry');
  }

  getAutonomy(): Promise<AutonomyConfig> {
    return this.request<AutonomyConfig>('/api/v1/security/autonomy');
  }

  updateAutonomy(payload: Partial<AutonomyConfig>): Promise<AutonomyConfig> {
    return this.request<AutonomyConfig>('/api/v1/security/autonomy', {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  }

  triggerEmergencyStop(): Promise<AutonomyConfig> {
    return this.request<AutonomyConfig>('/api/v1/security/emergency-stop', { method: 'POST' });
  }

  resumeEmergencyStop(): Promise<AutonomyConfig> {
    return this.request<AutonomyConfig>('/api/v1/security/emergency-resume', { method: 'POST' });
  }

  createAgentTask(
    goal: string,
    targetDeviceId?: string,
    allowDuplicate = false
  ): Promise<AgentTaskRecord> {
    return this.request<AgentTaskRecord>('/api/v1/agent/tasks', {
      method: 'POST',
      body: JSON.stringify({
        goal,
        target_device_id: targetDeviceId || null,
        allow_duplicate: allowDuplicate,
        execute: true,
      }),
    });
  }

  listAgentTasks(limit = 25): Promise<AgentTaskRecord[]> {
    return this.request<AgentTaskRecord[]>(`/api/v1/agent/tasks?limit=${limit}`);
  }

  getAgentTask(taskId: string): Promise<AgentTaskRecord> {
    return this.request<AgentTaskRecord>(`/api/v1/agent/tasks/${taskId}`);
  }

  stopAgentTask(taskId: string): Promise<AgentTaskRecord> {
    return this.request<AgentTaskRecord>(`/api/v1/agent/tasks/${taskId}/stop`, {
      method: 'POST',
    });
  }

  getFileRoots(): Promise<FilesystemApiResponse<{ roots: FilesystemRoot[] }>> {
    return this.request('/api/v1/files/roots');
  }

  listFiles(
    path?: string
  ): Promise<FilesystemApiResponse<{ path: string; parent: string | null; entries: FilesystemEntry[] }>> {
    const qs = path ? `?path=${encodeURIComponent(path)}` : '';
    return this.request(`/api/v1/files/list${qs}`);
  }

  searchFiles(
    query: string,
    path?: string
  ): Promise<FilesystemApiResponse<{ query: string; root: string; results: FilesystemEntry[] }>> {
    const params = new URLSearchParams({ query });
    if (path) params.set('path', path);
    return this.request(`/api/v1/files/search?${params.toString()}`);
  }

  mkdirFile(path: string): Promise<FilesystemApiResponse<{ path: string }>> {
    return this.request('/api/v1/files/mkdir', {
      method: 'POST',
      body: JSON.stringify({ path }),
    });
  }

  openFile(path: string): Promise<FilesystemApiResponse<{ path: string }>> {
    return this.request('/api/v1/files/open', {
      method: 'POST',
      body: JSON.stringify({ path }),
    });
  }

  deleteFile(
    path: string,
    confirmationId?: string,
    recursive = false
  ): Promise<
    FilesystemApiResponse<{
      requires_confirmation?: boolean;
      confirmation_id?: string;
      path?: string;
      deleted_path?: string;
    }>
  > {
    return this.request('/api/v1/files/delete', {
      method: 'DELETE',
      body: JSON.stringify({ path, recursive, confirmation_id: confirmationId || null }),
    });
  }

  async synthesizeVoice(
    text: string,
    language: string,
    rate = 1.0,
    useCloud?: boolean
  ): Promise<Blob> {
    const headers = this.buildHeaders();
    const resp = await fetch(`${this.baseUrl}/api/v1/voice/speak`, {
      method: 'POST',
      headers,
      body: JSON.stringify({ text, language, rate, use_cloud: useCloud }),
    });
    if (resp.status === 401) {
      this.setToken(null);
      this.onUnauthorized?.();
    }
    if (!resp.ok) {
      const msg = await resp.text().catch(() => '');
      throw new ApiError(resp.status, msg || `TTS failed (${resp.status})`);
    }
    return resp.blob();
  }

  async transcribeVoice(
    audioBlob: Blob,
    language = 'auto'
  ): Promise<{ text: string; language: string; confidence: number; provider: string }> {
    const form = new FormData();
    const ext = audioBlob.type.includes('ogg') ? 'ogg' : audioBlob.type.includes('wav') ? 'wav' : 'webm';
    form.append('file', audioBlob, `voice_utterance.${ext}`);
    form.append('language', language);

    const headers: Record<string, string> = {};
    if (this.token) {
      headers.Authorization = `Bearer ${this.token}`;
    }
    const resp = await fetch(`${this.baseUrl}/api/v1/voice/transcribe`, {
      method: 'POST',
      headers,
      body: form,
    });
    if (resp.status === 401) {
      this.setToken(null);
      this.onUnauthorized?.();
    }
    if (!resp.ok) {
      const msg = await resp.text().catch(() => '');
      throw new ApiError(resp.status, msg || `Transcription failed (${resp.status})`);
    }
    return resp.json();
  }

  // --- Autonomous Knowledge Intelligence ---
  getKnowledgeStatus(): Promise<KnowledgeStatusResponse> {
    return this.request<KnowledgeStatusResponse>('/api/v1/knowledge/status');
  }

  listKnowledgeCategories(): Promise<KnowledgeCategoryRecord[]> {
    return this.request<KnowledgeCategoryRecord[]>('/api/v1/knowledge/categories');
  }

  listKnowledgeItems(limit = 30, categorySlug?: string): Promise<KnowledgeItemRecord[]> {
    const q = new URLSearchParams({ limit: String(limit) });
    if (categorySlug) q.set('category_slug', categorySlug);
    return this.request<KnowledgeItemRecord[]>(`/api/v1/knowledge/items?${q.toString()}`);
  }

  searchKnowledge(query: string, categorySlug?: string): Promise<KnowledgeItemRecord[]> {
    const q = new URLSearchParams({ q: query });
    if (categorySlug) q.set('category_slug', categorySlug);
    return this.request<KnowledgeItemRecord[]>(`/api/v1/knowledge/search?${q.toString()}`);
  }

  learnKnowledgeTopic(topic: string): Promise<Record<string, unknown>> {
    return this.request('/api/v1/knowledge/learn', {
      method: 'POST',
      body: JSON.stringify({ topic }),
    });
  }

  updateKnowledgeTopic(topic: string): Promise<Record<string, unknown>> {
    return this.request('/api/v1/knowledge/update', {
      method: 'POST',
      body: JSON.stringify({ topic }),
    });
  }

  deleteKnowledgeItem(id: string): Promise<{ deleted: boolean; id: string }> {
    return this.request(`/api/v1/knowledge/items/${encodeURIComponent(id)}`, { method: 'DELETE' });
  }

  exportKnowledge(): Promise<{ count: number; items: KnowledgeItemRecord[] }> {
    return this.request('/api/v1/knowledge/export');
  }

  listKnowledgeTasks(): Promise<KnowledgeTaskRecord[]> {
    return this.request<KnowledgeTaskRecord[]>('/api/v1/knowledge/tasks');
  }

  controlKnowledgeScheduler(action: 'start' | 'pause' | 'resume' | 'stop' | 'run-now', topic?: string) {
    return this.request(`/api/v1/knowledge/scheduler/${action}`, {
      method: 'POST',
      body: topic ? JSON.stringify({ topic }) : undefined,
    });
  }

  setKnowledgeScheduleMode(scheduleMode: 'manual' | 'daily' | 'weekly' | 'topic') {
    return this.request('/api/v1/knowledge/scheduler/schedule', {
      method: 'POST',
      body: JSON.stringify({ schedule_mode: scheduleMode }),
    });
  }

  getPersonalProfile(): Promise<PersonalKnowledgeProfileRecord> {
    return this.request<PersonalKnowledgeProfileRecord>('/api/v1/knowledge/profile');
  }

  updatePersonalProfile(payload: Partial<PersonalKnowledgeProfileRecord>): Promise<PersonalKnowledgeProfileRecord> {
    return this.request<PersonalKnowledgeProfileRecord>('/api/v1/knowledge/profile', {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  }

  deletePersonalProfile(): Promise<{ deleted: boolean }> {
    return this.request('/api/v1/knowledge/profile', { method: 'DELETE' });
  }

  // --- Phase 2 Advanced Reasoning & Decision Intelligence ---
  analyzeReasoning(
    query: string,
    options?: { preferredProvider?: string; preferredLanguage?: string; mode?: string }
  ): Promise<ReasoningAnalysisResponse> {
    return this.request<ReasoningAnalysisResponse>('/api/v1/reasoning/analyze', {
      method: 'POST',
      body: JSON.stringify({
        query,
        preferred_provider: options?.preferredProvider || 'auto',
        preferred_language: options?.preferredLanguage || 'auto',
        mode: options?.mode || null,
      }),
    });
  }

  listReasoningDecisions(limit = 20): Promise<ReasoningDecisionRecord[]> {
    return this.request<ReasoningDecisionRecord[]>(`/api/v1/reasoning/decisions?limit=${limit}`);
  }

  listReasoningPlans(limit = 20): Promise<ReasoningPlanRecord[]> {
    return this.request<ReasoningPlanRecord[]>(`/api/v1/reasoning/plans?limit=${limit}`);
  }

  executeReasoningPlan(planId: string): Promise<Record<string, unknown>> {
    return this.request(`/api/v1/reasoning/plans/${encodeURIComponent(planId)}/execute`, {
      method: 'POST',
    });
  }

  cancelReasoningPlan(planId: string): Promise<Record<string, unknown>> {
    return this.request(`/api/v1/reasoning/plans/${encodeURIComponent(planId)}/cancel`, {
      method: 'POST',
    });
  }

  retryReasoningPlan(planId: string): Promise<Record<string, unknown>> {
    return this.request(`/api/v1/reasoning/plans/${encodeURIComponent(planId)}/retry`, {
      method: 'POST',
    });
  }

  emergencyStopReasoning(): Promise<{ emergency_stopped: boolean }> {
    return this.request('/api/v1/reasoning/emergency-stop', { method: 'POST' });
  }

  resumeReasoning(): Promise<{ emergency_stopped: boolean }> {
    return this.request('/api/v1/reasoning/resume', { method: 'POST' });
  }
}

export const bablooApi = new BablooApiClient();
