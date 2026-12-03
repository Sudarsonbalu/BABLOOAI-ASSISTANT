import { Platform } from 'react-native';
import * as SecureStore from 'expo-secure-store';
import { create } from 'zustand';
import { BablooClient } from '../services/bablooClient';
import { NativeBridge } from '../services/nativeBridge';
import { VoiceLanguage, VoiceService } from '../services/voiceService';
import {
  CommandResponse,
  ConfirmationItem,
  ConversationEntry,
  DeviceItem,
  MemoryItem,
  NotificationItem,
  PermissionItem,
} from '../types/babloo';

const TOKEN_KEY = 'babloo_jwt_token';
const DEVICE_ID_KEY = 'babloo_device_id';
const SERVER_URL_KEY = 'babloo_server_url';

export const bablooClient = new BablooClient(
  Platform.OS === 'android' ? 'http://10.0.2.2:8000' : 'http://127.0.0.1:8000'
);

interface BablooState {
  initialized: boolean;
  serverUrl: string;
  deviceId: string | null;
  deviceName: string;
  paired: boolean;
  wsConnected: boolean;
  backendOnline: boolean;
  ollamaAvailable: boolean;
  privacyMode: boolean;
  micActive: boolean;
  isSpeaking: boolean;
  voiceLanguage: VoiceLanguage;
  voiceRms: number;
  history: ConversationEntry[];
  pendingConfirmations: ConfirmationItem[];
  devices: DeviceItem[];
  memories: MemoryItem[];
  notifications: NotificationItem[];
  permissions: PermissionItem[];

  bootstrap: () => Promise<void>;
  setServerUrl: (url: string) => Promise<void>;
  setVoiceLanguage: (lang: VoiceLanguage) => void;
  togglePrivacyMode: () => void;
  emergencyStop: () => void;
  pairWithCode: (code: string, deviceName: string) => Promise<void>;
  disconnectAndUnpair: () => Promise<void>;
  sendCommand: (text: string, targetDeviceId?: string) => Promise<CommandResponse | null>;
  resolveConfirmation: (id: string, decision: 'approve' | 'deny') => Promise<void>;
  refreshDashboard: () => Promise<void>;
  deleteMemoryItem: (id: string) => Promise<void>;
}

export const useBablooStore = create<BablooState>((set, get) => {
  bablooClient.onStatusChange = (connected) => {
    set({ wsConnected: connected });
  };
  bablooClient.onConfirmationRequired = () => {
    get().refreshDashboard();
  };

  return {
    initialized: false,
    serverUrl: Platform.OS === 'android' ? 'http://10.0.2.2:8000' : 'http://127.0.0.1:8000',
    deviceId: null,
    deviceName: Platform.OS === 'ios' ? 'BABLOO iPhone' : 'BABLOO Android',
    paired: false,
    wsConnected: false,
    backendOnline: false,
    ollamaAvailable: false,
    privacyMode: false,
    micActive: false,
    isSpeaking: false,
    voiceLanguage: 'en-IN',
    voiceRms: 0,
    history: [],
    pendingConfirmations: [],
    devices: [],
    memories: [],
    notifications: [],
    permissions: [],

    async bootstrap() {
      try {
        const savedUrl = await SecureStore.getItemAsync(SERVER_URL_KEY);
        const savedToken = await SecureStore.getItemAsync(TOKEN_KEY);
        const savedDeviceId = await SecureStore.getItemAsync(DEVICE_ID_KEY);
        if (savedUrl) {
          bablooClient.setBaseUrl(savedUrl);
          set({ serverUrl: savedUrl });
        }
        const health = await bablooClient.checkHealth();
        set({
          backendOnline: health.ok,
          ollamaAvailable: health.ollamaAvailable,
        });

        if (savedToken && savedDeviceId) {
          bablooClient.setToken(savedToken);
          set({ paired: true, deviceId: savedDeviceId });
          bablooClient.connectWebSocket();
          await get().refreshDashboard();
        }
      } finally {
        set({ initialized: true });
      }
    },

    async setServerUrl(url: string) {
      bablooClient.setBaseUrl(url);
      await SecureStore.setItemAsync(SERVER_URL_KEY, url);
      const health = await bablooClient.checkHealth();
      set({
        serverUrl: url,
        backendOnline: health.ok,
        ollamaAvailable: health.ollamaAvailable,
      });
    },

    setVoiceLanguage(lang: VoiceLanguage) {
      set({ voiceLanguage: lang });
    },

    togglePrivacyMode() {
      const next = !get().privacyMode;
      if (next) {
        VoiceService.stopSpeaking();
        VoiceService.stopListening();
      }
      set({ privacyMode: next, micActive: false, isSpeaking: false });
    },

    emergencyStop() {
      VoiceService.stopSpeaking();
      VoiceService.stopListening();
      bablooClient.disconnectWebSocket();
      set({ micActive: false, isSpeaking: false, wsConnected: false });
    },

    async pairWithCode(code: string, deviceName: string) {
      const data = await bablooClient.completePairing(code, [
        'voice',
        'telemetry',
        Platform.OS === 'ios' ? 'ios_url_schemes' : 'android_native_modules',
      ]);
      await SecureStore.setItemAsync(TOKEN_KEY, data.access_token);
      await SecureStore.setItemAsync(DEVICE_ID_KEY, data.device_id);
      bablooClient.setToken(data.access_token);
      set({
        paired: true,
        deviceId: data.device_id,
        deviceName: deviceName || data.name,
      });
      bablooClient.connectWebSocket();
      await get().refreshDashboard();
    },

    async disconnectAndUnpair() {
      const devId = get().deviceId;
      if (devId) {
        await bablooClient.revokeDevice(devId).catch(() => false);
      }
      bablooClient.disconnectWebSocket();
      bablooClient.setToken(null);
      await SecureStore.deleteItemAsync(TOKEN_KEY);
      await SecureStore.deleteItemAsync(DEVICE_ID_KEY);
      set({ paired: false, deviceId: null, wsConnected: false, devices: [] });
    },

    async sendCommand(text: string, targetDeviceId?: string) {
      const userEntry: ConversationEntry = {
        id: `u_${Date.now()}`,
        role: 'user',
        text,
        language: get().voiceLanguage,
        timestamp: new Date().toISOString(),
      };
      set((s) => ({ history: [userEntry, ...s.history] }));

      // Offline local telemetry fallback if backend is unreachable
      if (!get().backendOnline) {
        const lower = text.toLowerCase();
        if (lower.includes('battery')) {
          const res = await NativeBridge.executeDeviceAction('mobile.battery.read');
          const replyEntry: ConversationEntry = {
            id: `b_${Date.now()}`,
            role: 'babloo',
            text: res.message,
            language: 'en',
            responseType: 'verified_action',
            verified: res.verified,
            timestamp: new Date().toISOString(),
          };
          set((s) => ({ history: [replyEntry, ...s.history] }));
          VoiceService.speak(res.message, 'en');
          return null;
        }
        const offlineMsg = 'Backend is disconnected. Only local offline device telemetry is available.';
        set((s) => ({
          history: [
            {
              id: `b_${Date.now()}`,
              role: 'babloo',
              text: offlineMsg,
              language: 'en',
              timestamp: new Date().toISOString(),
            },
            ...s.history,
          ],
        }));
        return null;
      }

      const prefLang = get().voiceLanguage === 'ta-IN' ? 'ta' : 'en';
      try {
        const res = await bablooClient.submitCommand(
          text,
          targetDeviceId || get().deviceId || undefined,
          prefLang
        );
        const replyEntry: ConversationEntry = {
          id: res.command_id,
          role: 'babloo',
          text: res.reply_text,
          language: res.language,
          responseType: res.response_type,
          verified: res.verified,
          timestamp: new Date().toISOString(),
        };
        set((s) => ({ history: [replyEntry, ...s.history], isSpeaking: true }));
        VoiceService.speak(res.reply_text, res.language, () => set({ isSpeaking: false }));
        await get().refreshDashboard();
        return res;
      } catch (err) {
        const errMsg = err instanceof Error ? err.message : 'Command request failed.';
        const errEntry: ConversationEntry = {
          id: `err_${Date.now()}`,
          role: 'babloo',
          text: `Error: ${errMsg}`,
          language: prefLang,
          responseType: 'ai_generated',
          verified: false,
          timestamp: new Date().toISOString(),
        };
        set((s) => ({ history: [errEntry, ...s.history], isSpeaking: false }));
        return null;
      }
    },

    async resolveConfirmation(id: string, decision: 'approve' | 'deny') {
      if (decision === 'approve') {
        const authed = await NativeBridge.authenticateBiometric('Confirm BABLOO device action');
        if (!authed) return;
      }
      try {
        const res = (await bablooClient.resolveConfirmation(id, decision)) as {
          status?: string;
          execution?: { reply_text?: string; language?: string; verified?: boolean };
        };
        const replyText =
          res.execution?.reply_text ||
          (decision === 'approve' ? `Confirmation ${res.status || 'resolved'}.` : 'Action denied.');
        const replyLang = res.execution?.language || 'en';
        const entry: ConversationEntry = {
          id: `conf_${id}_${Date.now()}`,
          role: 'babloo',
          text: replyText,
          language: replyLang,
          responseType: res.execution?.verified ? 'verified_action' : 'ai_generated',
          verified: Boolean(res.execution?.verified),
          timestamp: new Date().toISOString(),
        };
        set((s) => ({ history: [entry, ...s.history], isSpeaking: true }));
        VoiceService.speak(replyText, replyLang, () => set({ isSpeaking: false }));
      } catch (err) {
        const errMsg = err instanceof Error ? err.message : 'Confirmation failed.';
        const entry: ConversationEntry = {
          id: `conf_err_${Date.now()}`,
          role: 'babloo',
          text: `Error: ${errMsg}`,
          language: 'en',
          responseType: 'ai_generated',
          verified: false,
          timestamp: new Date().toISOString(),
        };
        set((s) => ({ history: [entry, ...s.history], isSpeaking: false }));
      }
      await get().refreshDashboard();
    },

    async refreshDashboard() {
      const [perms, notifs] = await Promise.all([
        NativeBridge.getPermissions(),
        NativeBridge.getNotifications(),
      ]);
      set({ permissions: perms, notifications: notifs });

      if (!get().paired) return;
      const devId = get().deviceId;
      const [confirmations, devices, memories] = await Promise.all([
        bablooClient.getPendingConfirmations(),
        bablooClient.listDevices(),
        bablooClient.listMemories(),
      ]);
      if (devId) {
        bablooClient.syncPermissions(devId, perms).catch(() => {});
      }
      if (notifs.length > 0) {
        bablooClient.syncNotifications(notifs).catch(() => {});
      }
      const appsRes = await NativeBridge.executeDeviceAction('mobile.app.list').catch(() => null);
      const appsList = Array.isArray(appsRes?.evidence?.apps)
        ? (appsRes.evidence.apps as { package_name: string; label: string; platform: string }[])
        : [];
      if (appsList.length > 0) {
        bablooClient.syncApps(appsList).catch(() => {});
      }
      set({
        pendingConfirmations: confirmations,
        devices,
        memories,
      });
    },

    async deleteMemoryItem(id: string) {
      const ok = await bablooClient.deleteMemory(id);
      if (ok) {
        set((s) => ({ memories: s.memories.filter((m) => m.id !== id) }));
      }
    },
  };
});
