export type PlatformKind = 'android' | 'ios';

export interface NativeActionResult {
  action_name: string;
  executed: boolean;
  verified: boolean;
  message: string;
  evidence?: Record<string, unknown>;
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
  evidence?: Record<string, unknown>;
}

export interface ConfirmationItem {
  id: string;
  command_id: string;
  target_device_id: string;
  action_name: string;
  parameters: Record<string, unknown>;
  risk_level: 'low' | 'medium' | 'high' | 'critical';
  status: string;
  expires_at: string;
}

export interface DeviceItem {
  id: string;
  name: string;
  platform: string;
  granted_scopes: string[];
  is_active: boolean;
  online: boolean;
  last_seen_at: string | null;
}

export interface MemoryItem {
  id: string;
  scope: string;
  category: string;
  key: string;
  content: string;
  tags: string[];
}

export interface NotificationItem {
  notification_key: string;
  package_name: string;
  app_name: string;
  sender: string;
  preview: string;
  can_reply: boolean;
}

export interface PermissionItem {
  permission_key: string;
  status: 'granted' | 'denied' | 'restricted' | 'not_applicable';
  rationale: string;
}

export interface ConversationEntry {
  id: string;
  role: 'user' | 'babloo';
  text: string;
  language: string;
  responseType?: CommandResponse['response_type'];
  verified?: boolean;
  timestamp: string;
}
