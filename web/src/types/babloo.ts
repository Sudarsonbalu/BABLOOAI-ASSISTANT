export type AIState = 'idle' | 'listening' | 'thinking' | 'speaking' | 'executing' | 'error';

export type NavSection =
  | 'command_center'
  | 'ai_brain'
  | 'voice_center'
  | 'devices'
  | 'applications'
  | 'files'
  | 'automation'
  | 'memory'
  | 'knowledge'
  | 'reasoning'
  | 'security'
  | 'settings';

export interface HealthResponse {
  status: string;
  version: string;
  db: string;
  providers: {
    ai_provider?: string;
    voice_provider?: string;
    router_state?: string;
    active_provider?: string;
    active_model?: string;
    status_label?: string;
    cooldown_remaining_seconds?: number;
    failover_count?: number;
    gemini?: {
      enabled: boolean;
      connected: boolean;
      model: string;
      live_model?: string;
      error?: string | null;
    };
    ollama: {
      enabled: boolean;
      available: boolean;
      model: string;
      model_installed?: boolean;
      error?: string | null;
    };
    cloud: { enabled: boolean; connected?: boolean; provider: string; model: string; error?: string | null };
  };
  connected_devices: string[];
  windows_agent_online?: boolean;
}

export interface PairInitResponse {
  code: string;
  expires_at: string;
  requested_scopes: string[];
}

export interface PairCompleteResponse {
  device_id: string;
  name: string;
  platform: string;
  granted_scopes: string[];
  access_token: string;
  token_type: string;
}

export interface DeviceRecord {
  id: string;
  name: string;
  platform: string;
  capabilities: string[];
  granted_scopes: string[];
  is_active: boolean;
  online: boolean;
  last_seen_at: string | null;
}

export interface ToolRecord {
  action_name: string;
  required_scope: string;
  risk_level: 'low' | 'medium' | 'high' | 'critical';
  requires_confirmation: boolean;
  allowed_platforms: string[];
  description: string;
}

export interface CommandResponse {
  command_id: string;
  status: 'completed' | 'awaiting_confirmation' | 'denied' | 'failed';
  response_type: 'ai_generated' | 'verified_action' | 'confirmation_required' | 'security_denied';
  action_executed: boolean;
  verified: boolean;
  requires_confirmation: boolean;
  confirmation_id: string | null;
  reply_text: string;
  language: string;
  provider?: string | null;
  model?: string | null;
  plan?: Record<string, unknown>;
  evidence?: Record<string, unknown>;
}

export interface ConfirmationRecord {
  id: string;
  command_id: string;
  source_device_id: string;
  target_device_id: string;
  action_name: string;
  parameters: Record<string, unknown>;
  risk_level: 'low' | 'medium' | 'high' | 'critical';
  status: string;
  expires_at: string;
}

export interface MemoryRecord {
  id: string;
  scope: string;
  category: string;
  key: string;
  content: string;
  tags: string[];
  retention_policy: string;
  created_at: string;
  updated_at: string;
}

export interface AuditRecord {
  id: string;
  event_type: string;
  actor_device_id: string;
  target_device_id: string | null;
  action_name: string | null;
  risk_level: string | null;
  outcome: string;
  details: Record<string, unknown>;
  created_at: string;
}

export interface MobileAppRecord {
  package_or_scheme: string;
  display_name: string;
  is_supported_priority: boolean;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'babloo';
  text: string;
  language: string;
  responseType?: CommandResponse['response_type'];
  verified?: boolean;
  provider?: string | null;
  timestamp: string;
}

export type AutonomyMode = 'supervised' | 'trusted_autonomy' | 'full_autonomy';

export interface AutonomyConfig {
  mode: AutonomyMode;
  no_prompt_mode?: boolean;
  allow_low_risk_auto: boolean;
  allow_medium_risk_auto: boolean;
  allow_high_risk_auto: boolean;
  trusted_actions: string[];
  trusted_apps: string[];
  emergency_halted: boolean;
}

export interface LiveTelemetry {
  available: boolean;
  device_id?: string;
  platform?: string;
  cpu_percent?: number | null;
  ram_percent?: number | null;
  gpu_percent?: number | null;
  battery_percent?: number | null;
  net_up_kbps?: number | null;
  net_down_kbps?: number | null;
  temperature_c?: number | null;
  reason?: string;
}

export interface AgentStepRecord {
  step_id: string;
  index: number;
  title: string;
  action_name: string;
  parameters: Record<string, unknown>;
  depends_on: number[];
  idempotent: boolean;
  status: string;
  attempts: number;
  result: Record<string, unknown>;
  verified?: boolean;
  result_message?: string | null;
  evidence?: Record<string, unknown>;
  error: string | null;
  confirmation_id: string | null;
  started_at: string | null;
  completed_at: string | null;
}

export interface AgentLogRecord {
  timestamp: string;
  level: string;
  message: string;
  step_index: number | null;
}

export interface AgentTaskRecord {
  task_id: string;
  goal: string;
  language: string;
  target_device_id: string | null;
  status: string;
  cancel_requested: boolean;
  steps: AgentStepRecord[];
  logs: AgentLogRecord[];
  error: string | null;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
  duplicate_prevented?: boolean;
}

export interface FilesystemRoot {
  name: string;
  path: string;
  kind: 'folder' | 'drive';
  drive_letter?: string;
  total_bytes?: number;
  free_bytes?: number;
}

export interface FilesystemEntry {
  name: string;
  path: string;
  is_dir: boolean;
  size_bytes: number;
  modified_at: string;
  extension: string;
}

export interface FilesystemApiResponse<T = Record<string, unknown>> {
  success: boolean;
  data: T | null;
  error: string | null;
  operation_id: string;
}

export interface KnowledgeCategoryRecord {
  id: string;
  name: string;
  slug: string;
  parent_id: string | null;
  description: string;
  auto_suggested: boolean;
}

export interface KnowledgeItemRecord {
  id: string;
  title: string;
  topic: string;
  category_slug: string;
  summary: string;
  facts: string[];
  source_url: string;
  publisher: string;
  published_at: string | null;
  collected_at: string | null;
  verified_at: string | null;
  reliability_status: string;
  related_ids: string[];
  status: string;
  score?: number;
}

export interface KnowledgeStatusResponse {
  total_documents: number;
  total_facts: number;
  verified_documents: number;
  categories_count: number;
  failed_tasks_count: number;
  scheduler: {
    state: string;
    schedule_mode: string;
    current_topic: string | null;
    last_run_at: string | null;
    system_under_load: boolean;
    budget: {
      date: string;
      requests_today: number;
      daily_budget: number;
      remaining: number;
    };
  };
}

export interface KnowledgeTaskRecord {
  id: string;
  topic: string;
  task_type: string;
  schedule_mode: string;
  status: string;
  attempts: number;
  last_error: string | null;
  result_summary: string | null;
  updated_at: string | null;
}

export interface PersonalKnowledgeProfileRecord {
  id: string | null;
  owner_device_id: string;
  name: string;
  preferred_language: string;
  skills: string[];
  interests: string[];
  professional_profile: string;
  projects: string[];
  learning_goals: string[];
  preferences: Record<string, unknown>;
  user_facts: string[];
  consent_granted: boolean;
  updated_at: string | null;
}

export interface ReasoningOptionRecord {
  name: string;
  pros: string[];
  cons: string[];
  risk_level: string;
  estimated_cost: string;
  estimated_time: string;
  priority_score: number;
}

export interface ReasoningStepRecord {
  step_number: number;
  title: string;
  description: string;
  depends_on: number[];
  priority: string;
  action_name: string | null;
  parameters: Record<string, unknown>;
  status: string;
  error?: string;
  result?: string;
}

export interface ReasoningAnalysisResponse {
  decision_id: string;
  plan_id: string | null;
  mode: string;
  provider: string;
  model: string;
  objective: string;
  category: string;
  options: ReasoningOptionRecord[];
  recommended_option: string;
  rationale: string;
  missing_information: string[];
  verified_facts: string[];
  assumptions: string[];
  uncertainties: string[];
  citations: { id?: string; title: string; url: string; publisher?: string }[];
  plan_steps: ReasoningStepRecord[];
  user_reply: string;
}

export interface ReasoningDecisionRecord {
  id: string;
  objective: string;
  category: string;
  options: ReasoningOptionRecord[];
  recommended_option: string;
  rationale: string;
  verified_facts: string[];
  assumptions: string[];
  uncertainties: string[];
  status: string;
  created_at: string | null;
}

export interface ReasoningPlanRecord {
  id: string;
  decision_id: string | null;
  goal: string;
  steps: ReasoningStepRecord[];
  status: string;
  current_step: number;
  emergency_stopped: boolean;
  updated_at: string | null;
}

export interface VoiceDiagnosticRecord {
  id: string;
  timestamp: string;
  audioCaptureStatus: string;
  sttProvider: string;
  sttConfiguredLang: string;
  sttDetectedLang: string;
  transcript: string;
  centralDetectedLang: string;
  languageConfidence: number;
  orchestratorLang: string;
  responseLang: string;
  ttsVoice: string;
  ttsLocale: string;
  latencyMs?: number;
  note?: string;
}
