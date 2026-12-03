import { Platform } from 'react-native';
import {
  CommandResponse,
  ConfirmationItem,
  DeviceItem,
  MemoryItem,
  NotificationItem,
  PermissionItem,
} from '../types/babloo';
import { NativeBridge } from './nativeBridge';

export interface PairInitPayload {
  code: string;
  expires_at: string;
  requested_scopes: string[];
}

export interface PairCompletePayload {
  device_id: string;
  name: string;
  platform: string;
  granted_scopes: string[];
  access_token: string;
}

type WsStatusHandler = (connected: boolean) => void;
type ConfirmationPushHandler = () => void;

/**
 * Connects BABLOO Mobile (Android / iOS) to the shared FastAPI backend
 * via authenticated REST and auto-reconnecting WebSocket.
 */
export class BablooClient {
  private baseUrl: string;
  private token: string | null = null;
  private ws: WebSocket | null = null;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private heartbeatTimer: ReturnType<typeof setInterval> | null = null;
  private reconnectAttempt = 0;
  private manuallyDisconnected = false;

  public onStatusChange: WsStatusHandler | null = null;
  public onConfirmationRequired: ConfirmationPushHandler | null = null;

  constructor(baseUrl: string = 'http://10.0.2.2:8000') {
    this.baseUrl = baseUrl.replace(/\/+$/, '');
  }

  setBaseUrl(url: string) {
    this.baseUrl = url.replace(/\/+$/, '');
  }

  setToken(token: string | null) {
    this.token = token;
  }

  private headers(): Record<string, string> {
    const h: Record<string, string> = { 'Content-Type': 'application/json' };
    if (this.token) {
      h['Authorization'] = `Bearer ${this.token}`;
    }
    return h;
  }

  async checkHealth(): Promise<{ ok: boolean; ollamaAvailable: boolean; db?: string }> {
    try {
      const resp = await fetch(`${this.baseUrl}/api/v1/health`);
      if (!resp.ok) return { ok: false, ollamaAvailable: false };
      const data = await resp.json();
      return {
        ok: data.status === 'ok',
        ollamaAvailable: Boolean(data.providers?.ollama?.available),
        db: data.db,
      };
    } catch {
      return { ok: false, ollamaAvailable: false };
    }
  }

  async initPairing(
    deviceName: string,
    platform: 'android' | 'ios',
    scopes: string[]
  ): Promise<PairInitPayload> {
    const resp = await fetch(`${this.baseUrl}/api/v1/auth/pair/init`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        device_name: deviceName,
        platform,
        requested_scopes: scopes,
      }),
    });
    if (!resp.ok) throw new Error(`Pairing init failed (${resp.status})`);
    return resp.json();
  }

  async completePairing(code: string, capabilities: string[]): Promise<PairCompletePayload> {
    const resp = await fetch(`${this.baseUrl}/api/v1/auth/pair/complete`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ code, capabilities }),
    });
    if (!resp.ok) throw new Error(`Pairing complete failed (${resp.status})`);
    return resp.json();
  }

  async submitCommand(
    text: string,
    targetDeviceId?: string,
    preferredLanguage: string = 'auto'
  ): Promise<CommandResponse> {
    const resp = await fetch(`${this.baseUrl}/api/v1/commands`, {
      method: 'POST',
      headers: this.headers(),
      body: JSON.stringify({
        text,
        session_id: 'mobile-primary',
        target_device_id: targetDeviceId || null,
        preferred_language: preferredLanguage,
      }),
    });
    if (!resp.ok) throw new Error(`Command failed (${resp.status})`);
    return resp.json();
  }

  async getPendingConfirmations(): Promise<ConfirmationItem[]> {
    const resp = await fetch(`${this.baseUrl}/api/v1/confirmations/pending`, {
      headers: this.headers(),
    });
    if (!resp.ok) return [];
    return resp.json();
  }

  async resolveConfirmation(
    confirmationId: string,
    decision: 'approve' | 'deny',
    reason?: string
  ): Promise<Record<string, unknown>> {
    const resp = await fetch(`${this.baseUrl}/api/v1/confirmations/${confirmationId}/resolve`, {
      method: 'POST',
      headers: this.headers(),
      body: JSON.stringify({ decision, reason }),
    });
    if (!resp.ok) throw new Error(`Confirmation resolve failed (${resp.status})`);
    return resp.json();
  }

  async listDevices(): Promise<DeviceItem[]> {
    const resp = await fetch(`${this.baseUrl}/api/v1/devices`, { headers: this.headers() });
    if (!resp.ok) return [];
    return resp.json();
  }

  async revokeDevice(deviceId: string): Promise<boolean> {
    const resp = await fetch(`${this.baseUrl}/api/v1/devices/${deviceId}`, {
      method: 'DELETE',
      headers: this.headers(),
    });
    return resp.ok;
  }

  async listMemories(q?: string): Promise<MemoryItem[]> {
    const qs = q ? `?q=${encodeURIComponent(q)}` : '';
    const resp = await fetch(`${this.baseUrl}/api/v1/memory${qs}`, { headers: this.headers() });
    if (!resp.ok) return [];
    return resp.json();
  }

  async deleteMemory(memoryId: string): Promise<boolean> {
    const resp = await fetch(`${this.baseUrl}/api/v1/memory/${memoryId}`, {
      method: 'DELETE',
      headers: this.headers(),
    });
    return resp.ok;
  }

  async syncPermissions(deviceId: string, permissions: PermissionItem[]): Promise<void> {
    await fetch(`${this.baseUrl}/api/v1/devices/${deviceId}/permissions/sync`, {
      method: 'POST',
      headers: this.headers(),
      body: JSON.stringify({ permissions }),
    });
  }

  async syncNotifications(notifications: NotificationItem[]): Promise<void> {
    await fetch(`${this.baseUrl}/api/v1/mobile/notifications/sync`, {
      method: 'POST',
      headers: this.headers(),
      body: JSON.stringify({ notifications }),
    });
  }

  async syncApps(apps: { package_name: string; label: string; platform: string }[]): Promise<void> {
    await fetch(`${this.baseUrl}/api/v1/mobile/apps/sync`, {
      method: 'POST',
      headers: this.headers(),
      body: JSON.stringify({ apps }),
    });
  }

  connectWebSocket() {
    if (!this.token) return;
    this.manuallyDisconnected = false;
    const wsBase = this.baseUrl.replace(/^http/, 'ws');
    const url = `${wsBase}/ws/v1/connect?token=${encodeURIComponent(this.token)}`;

    try {
      this.ws?.close();
    } catch {
      // ignore
    }

    const socket = new WebSocket(url);
    this.ws = socket;

    socket.onopen = () => {
      this.reconnectAttempt = 0;
      this.onStatusChange?.(true);
      const sendHeartbeat = async () => {
        try {
          const telemetry = await NativeBridge.executeDeviceAction('mobile.battery.read');
          const battery = telemetry.evidence?.battery_percent ?? null;
          this.sendWsEvent('device.heartbeat', {
            platform: Platform.OS,
            battery_percent: typeof battery === 'number' ? battery : null,
          });
        } catch {
          this.sendWsEvent('device.heartbeat', { platform: Platform.OS });
        }
      };
      void sendHeartbeat();
      if (this.heartbeatTimer) clearInterval(this.heartbeatTimer);
      this.heartbeatTimer = setInterval(() => {
        void sendHeartbeat();
      }, 15000);
    };

    socket.onmessage = async (event) => {
      try {
        const envelope = JSON.parse(String(event.data));
        if (envelope.type === 'action.execute') {
          const { action_id, action_name, parameters } = envelope.payload || {};
          const result = await NativeBridge.executeDeviceAction(action_name, parameters || {});
          this.sendWsEvent('action.result', { action_id, ...result });
        } else if (envelope.type === 'action.request_confirmation') {
          this.onConfirmationRequired?.();
        }
      } catch {
        // ignore malformed frame
      }
    };

    socket.onclose = () => {
      if (this.heartbeatTimer) {
        clearInterval(this.heartbeatTimer);
        this.heartbeatTimer = null;
      }
      this.onStatusChange?.(false);
      if (!this.manuallyDisconnected && this.token) {
        const delayMs = Math.min(15000, 1000 * Math.pow(2, this.reconnectAttempt));
        this.reconnectAttempt += 1;
        this.reconnectTimer = setTimeout(() => this.connectWebSocket(), delayMs);
      }
    };
  }

  disconnectWebSocket() {
    this.manuallyDisconnected = true;
    if (this.heartbeatTimer) {
      clearInterval(this.heartbeatTimer);
      this.heartbeatTimer = null;
    }
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    this.ws?.close();
    this.ws = null;
    this.onStatusChange?.(false);
  }

  sendWsEvent(type: string, payload: Record<string, unknown>) {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(
        JSON.stringify({
          event_id: `mob_${Date.now()}`,
          type,
          timestamp: new Date().toISOString(),
          payload,
        })
      );
    }
  }
}
