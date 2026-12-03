import { create } from 'zustand';
import { bablooApi } from '../services/api/bablooApi';
import { bablooWs } from '../services/websocket/bablooWs';
import {
  detectMessageLanguage,
  mapLanguageToLocale,
  webVoice,
  type PlaybackState,
  type WebVoiceLang,
} from '../services/voice/webVoice';
import { geminiLiveClient, type LiveSessionStatus } from '../services/voice/geminiLiveClient';
import { logVoiceEvent } from '../services/voice/voiceLogger';
import type {
  AIState,
  AuditRecord,
  AutonomyConfig,
  ChatMessage,
  CommandResponse,
  ConfirmationRecord,
  DeviceRecord,
  HealthResponse,
  LiveTelemetry,
  MemoryRecord,
  MobileAppRecord,
  NavSection,
  ToolRecord,
  VoiceDiagnosticRecord,
} from '../types/babloo';

const STORAGE_TOKEN = 'babloo_web_jwt';
const STORAGE_DEVICE = 'babloo_web_device_id';
const STORAGE_URL = 'babloo_web_api_url';
const STORAGE_LANG = 'babloo_web_lang';

export type VoiceStage =
  | 'idle'
  | 'listening'
  | 'transcribing'
  | 'detecting_language'
  | 'thinking'
  | 'speaking'
  | 'muted'
  | 'error';

interface BablooWebState {
  activeSection: NavSection;
  introComplete: boolean;
  aiState: AIState;
  voiceStage: VoiceStage;
  interimTranscript: string;
  voiceDiagnostics: VoiceDiagnosticRecord[];
  latestVoiceDiagnostic: VoiceDiagnosticRecord | null;
  backendOnline: boolean;
  wsConnected: boolean;
  health: HealthResponse | null;
  paired: boolean;
  deviceId: string | null;
  apiUrl: string;
  preferredProvider: 'auto' | 'ollama' | 'cloud';
  preferredLanguage: 'auto' | 'ta' | 'ml' | 'te' | 'kn' | 'hi' | 'tanglish' | 'en';
  cloudTtsEnabled: boolean;
  ttsPlaybackState: PlaybackState;
  ttsRate: number;
  selectedVoiceUri: string | null;
  voiceLang: WebVoiceLang;
  detectedLanguage: string;
  selectedEdgeVoice: string;
  audioPlaybackStatus: string;
  liveSessionStatus: LiveSessionStatus;
  liveError: string | null;
  firstAudioLatencyMs: number | null;
  micActive: boolean;
  micMuted: boolean;
  micError: string | null;
  silenceTimeoutMs: number;
  streaming: boolean;
  reducedEffects: boolean;
  reducedMotion: boolean;
  privacyMode: boolean;
  soundEffects: boolean;

  messages: ChatMessage[];
  devices: DeviceRecord[];
  tools: ToolRecord[];
  confirmations: ConfirmationRecord[];
  memories: MemoryRecord[];
  auditLogs: AuditRecord[];
  mobileApps: MobileAppRecord[];
  telemetry: LiveTelemetry | null;
  autonomyConfig: AutonomyConfig | null;
  voiceStatus: Record<string, unknown> | null;
  lastError: string | null;
  executionToast: { kind: 'success' | 'error'; text: string } | null;
  dismissToast: () => void;

  setSection: (sec: NavSection) => void;
  skipIntro: () => void;
  setReducedEffects: (v: boolean) => void;
  setReducedMotion: (v: boolean) => void;
  setSoundEffects: (v: boolean) => void;
  setVoiceLang: (lang: WebVoiceLang) => void;
  setPreferredProvider: (p: 'auto' | 'ollama' | 'cloud') => void;
  setPreferredLanguage: (l: 'auto' | 'ta' | 'ml' | 'te' | 'kn' | 'hi' | 'tanglish' | 'en') => void;
  setCloudTtsEnabled: (v: boolean) => void;
  setTtsRate: (r: number) => void;
  setSelectedVoiceUri: (uri: string | null) => void;
  speakResponse: (text: string, language: string) => Promise<void>;
  startLiveVoice: () => Promise<void>;
  stopLiveVoice: () => void;
  interruptLiveVoice: () => void;
  toggleMicrophone: () => Promise<void>;
  muteMicrophone: () => void;
  setSilenceTimeoutMs: (ms: number) => void;
  pauseSpeaking: () => void;
  resumeSpeaking: () => void;
  stopSpeaking: () => void;
  togglePrivacyMode: () => void;
  emergencyStop: () => void;

  bootstrap: () => Promise<void>;
  refreshHealth: () => Promise<void>;
  refreshAllData: () => Promise<void>;
  pairWebClient: (deviceName: string, apiUrl?: string) => Promise<void>;
  unpairWebClient: () => Promise<void>;
  sendCommand: (text: string, useStream?: boolean, targetDeviceId?: string | null) => Promise<void>;
  stopGeneration: () => void;
  resolveConfirmation: (id: string, decision: 'approve' | 'deny') => Promise<void>;
  createMemoryEntry: (key: string, content: string) => Promise<void>;
  deleteMemoryEntry: (id: string) => Promise<void>;
  clearMessages: () => void;
}

let activeAbortController: AbortController | null = null;
let activeMultilingualCleanup: (() => void) | null = null;
let pendingVoiceDiag: Partial<VoiceDiagnosticRecord> | null = null;

export const useBablooWebStore = create<BablooWebState>((set, get) => {
  bablooApi.onUnauthorized = () => {
    bablooWs.disconnect();
    localStorage.removeItem(STORAGE_TOKEN);
    localStorage.removeItem(STORAGE_DEVICE);
    bablooApi.setToken(null);
    set({
      paired: false,
      deviceId: null,
      wsConnected: false,
      activeSection: 'devices',
      aiState: 'error',
      lastError: 'Session expired or missing authentication. Please pair this Web HUD.',
    });
  };

  bablooWs.onStatus = (connected) => {
    set({ wsConnected: connected });
  };

  bablooWs.onEvent = (eventType) => {
    if (eventType === 'action.request_confirmation' || eventType === 'system.state_sync') {
      get().refreshAllData();
    }
  };

  webVoice.onPlaybackStateChange = (state) => {
    set({
      ttsPlaybackState: state,
      audioPlaybackStatus: state === 'playing' ? 'Playing' : state === 'paused' ? 'Paused' : 'Idle',
    });
  };

  geminiLiveClient.setHandlers({
    onStatusChange: (status, error) => {
      logVoiceEvent('live.status', { status, hasError: Boolean(error) });
      set({
        liveSessionStatus: status,
        liveError: error ?? null,
        micActive: status === 'connected' ? get().micActive : false,
      });
    },
    onInputTranscript: (text, language) => {
      const trimmed = text.trim();
      if (!trimmed) return;
      logVoiceEvent('live.input_transcript', { language, chars: trimmed.length });
      set((s) => {
        const prev = s.messages[s.messages.length - 1];
        const isSameTurn = prev && prev.role === 'user' && prev.id.startsWith('live_in_');
        const nextMessages = isSameTurn
          ? s.messages.map((m, i) =>
              i === s.messages.length - 1
                ? { ...m, text: `${m.text} ${trimmed}`.trim(), language: language || m.language }
                : m
            )
          : [
              ...s.messages,
              {
                id: `live_in_${Date.now()}`,
                role: 'user' as const,
                text: trimmed,
                language,
                timestamp: new Date().toISOString(),
              },
            ];
        return {
          detectedLanguage: language || s.detectedLanguage,
          aiState: 'thinking',
          messages: nextMessages,
        };
      });
    },
    onOutputTranscript: (text, language) => {
      const trimmed = text.trim();
      if (!trimmed) return;
      logVoiceEvent('live.output_transcript', { language, chars: trimmed.length });
      set((s) => {
        const prev = s.messages[s.messages.length - 1];
        const isSameTurn = prev && prev.role === 'babloo' && prev.id.startsWith('live_out_');
        const nextMessages = isSameTurn
          ? s.messages.map((m, i) =>
              i === s.messages.length - 1
                ? { ...m, text: `${m.text} ${trimmed}`.trim(), language: language || m.language }
                : m
            )
          : [
              ...s.messages,
              {
                id: `live_out_${Date.now()}`,
                role: 'babloo' as const,
                text: trimmed,
                language,
                responseType: 'ai_generated' as const,
                provider: 'gemini-live',
                timestamp: new Date().toISOString(),
              },
            ];
        return {
          detectedLanguage: language || s.detectedLanguage,
          aiState: 'speaking',
          audioPlaybackStatus: 'Playing (Gemini Live)',
          messages: nextMessages,
        };
      });
    },
    onTurnComplete: () => {
      const stayListening = !get().micMuted && get().micActive;
      logVoiceEvent('live.turn_complete', { stayListening });
      set({
        aiState: stayListening ? 'listening' : 'idle',
        audioPlaybackStatus: 'Idle',
      });
    },
    onFirstAudioLatency: (ms) => {
      logVoiceEvent('live.first_audio_latency', { ms });
      set({ firstAudioLatencyMs: ms });
    },
    onMicDisconnect: (reason) => {
      logVoiceEvent('mic.disconnected', { reason }, 'warn');
      set({
        micMuted: true,
        micActive: false,
        micError: reason,
        aiState: get().ttsPlaybackState === 'playing' ? 'speaking' : 'error',
      });
    },
  });

  return {
    activeSection: 'command_center',
    introComplete: false,
    aiState: 'idle',
    voiceStage: 'muted',
    interimTranscript: '',
    voiceDiagnostics: [],
    latestVoiceDiagnostic: null,
    backendOnline: false,
    wsConnected: false,
    health: null,
    paired: false,
    deviceId: null,
    apiUrl: bablooApi.getBaseUrl(),
    preferredProvider: 'auto',
    preferredLanguage: 'auto',
    cloudTtsEnabled: true,
    ttsPlaybackState: 'idle',
    ttsRate: 1.0,
    selectedVoiceUri: null,
    voiceLang: 'en-IN',
    detectedLanguage: 'auto',
    selectedEdgeVoice: 'en-IN-PrabhatNeural',
    audioPlaybackStatus: 'Idle',
    liveSessionStatus: 'disconnected',
    liveError: null,
    firstAudioLatencyMs: null,
    micActive: false,
    micMuted: true,
    micError: null,
    silenceTimeoutMs: 450,
    streaming: false,
    reducedEffects: false,
    reducedMotion: false,
    privacyMode: false,
    soundEffects: true,

    messages: [],
    devices: [],
    tools: [],
    confirmations: [],
    memories: [],
    auditLogs: [],
    mobileApps: [],
    telemetry: null,
    autonomyConfig: null,
    voiceStatus: null,
    lastError: null,
    executionToast: null,

    dismissToast: () => set({ executionToast: null }),

    setSection: (sec) => set({ activeSection: sec }),
    skipIntro: () => set({ introComplete: true }),
    setReducedEffects: (v) => set({ reducedEffects: v }),
    setReducedMotion: (v) => set({ reducedMotion: v }),
    setSoundEffects: (v) => set({ soundEffects: v }),
    setVoiceLang: (lang) => set({ voiceLang: lang }),
    setPreferredProvider: (p) => set({ preferredProvider: p }),
    setPreferredLanguage: (l) => {
      localStorage.setItem(STORAGE_LANG, l);
      set({ preferredLanguage: l });
    },
    setCloudTtsEnabled: (v) => set({ cloudTtsEnabled: v }),
    setTtsRate: (r) => set({ ttsRate: r }),
    setSelectedVoiceUri: (uri) => set({ selectedVoiceUri: uri }),

    async speakResponse(text: string, language: string) {
      if (!get().soundEffects || get().privacyMode) return;

      const edgeVoiceForLang = (lang: string): string => {
        const l = lang.toLowerCase();
        if (l.startsWith('ta') || l === 'tanglish') return 'ta-IN-ValluvarNeural';
        if (l.startsWith('ml')) return 'ml-IN-MidhunNeural';
        if (l.startsWith('te')) return 'te-IN-MohanNeural';
        if (l.startsWith('kn')) return 'kn-IN-GaganNeural';
        if (l.startsWith('hi')) return 'hi-IN-MadhurNeural';
        return 'en-IN-PrabhatNeural';
      };

      const targetLang =
        !language || language === 'auto' ? detectMessageLanguage(text) : language;
      const edgeVoice = edgeVoiceForLang(targetLang);

      if (!get().paired) {
        set({
          aiState: 'idle',
          voiceStage: get().micMuted ? 'muted' : 'idle',
          audioPlaybackStatus: 'Error',
          executionToast: {
            kind: 'error',
            text: 'Pair Web HUD first to synthesize speech via Edge Neural TTS.',
          },
        });
        return;
      }

      // Prevent overlapping TTS playback
      webVoice.stopSpeaking();

      set({
        aiState: 'speaking',
        voiceStage: 'speaking',
        detectedLanguage: targetLang,
        selectedEdgeVoice: edgeVoice,
        audioPlaybackStatus: 'Synthesizing...',
      });
      const onDone = () => {
        const stayListening = !get().micMuted && get().micActive;
        set({
          aiState: stayListening ? 'listening' : 'idle',
          voiceStage: stayListening ? 'listening' : 'muted',
          audioPlaybackStatus: 'Idle',
        });
      };

      try {
        logVoiceEvent('TTS_STARTED', { source: 'edge_tts_request', targetLang, edgeVoice });
        const blob = await bablooApi.synthesizeVoice(
          text,
          targetLang,
          get().ttsRate,
          get().cloudTtsEnabled
        );
        await webVoice.playAudioBlob(blob, onDone);
      } catch (err) {
        const errText = err instanceof Error ? err.message : 'Edge Neural TTS playback failed.';
        logVoiceEvent('tts.edge_fallback_local', { error: errText }, 'warn');
        const localStarted = webVoice.speakLocal(text, targetLang, {
          rate: get().ttsRate,
          voiceURI: get().selectedVoiceUri,
          onEnd: onDone,
        });
        if (!localStarted) {
          const stayListening = !get().micMuted && get().micActive;
          set({
            aiState: stayListening ? 'listening' : 'idle',
            voiceStage: stayListening ? 'listening' : 'muted',
            audioPlaybackStatus: 'Text Only',
          });
        }
      }
    },

    async startLiveVoice() {
      const token = bablooApi.getToken();
      if (!get().paired || !token) {
        set({
          liveSessionStatus: 'error',
          liveError: 'Pair Web HUD first to start Gemini Live Voice.',
        });
        return;
      }
      try {
        set({ liveError: null, micError: null, aiState: 'listening' });
        if (!geminiLiveClient.isConnected()) {
          await geminiLiveClient.connect(bablooApi.getBaseUrl(), token);
        }
        await geminiLiveClient.startMicrophone();
        set({ micActive: true, micMuted: false, liveSessionStatus: 'connected' });
      } catch (err) {
        const msg = err instanceof Error ? err.message : 'Failed to start Gemini Live Voice.';
        geminiLiveClient.muteMicrophone();
        set({
          micActive: false,
          micMuted: true,
          liveSessionStatus: geminiLiveClient.isConnected() ? 'connected' : 'error',
          liveError: msg,
          micError: msg,
          aiState: 'error',
        });
      }
    },

    setSilenceTimeoutMs(ms: number) {
      const clamped = Math.max(300, Math.min(5000, ms));
      geminiLiveClient.setSilenceTimeoutMs(clamped);
      webVoice.setSilenceTimeoutMs(clamped);
      set({ silenceTimeoutMs: clamped });
      logVoiceEvent('vad.silence_timeout_updated', { silenceTimeoutMs: clamped });
    },

    muteMicrophone() {
      logVoiceEvent('mic.manual_mute');
      activeMultilingualCleanup?.();
      activeMultilingualCleanup = null;
      geminiLiveClient.muteMicrophone();
      webVoice.stopListening();
      set({
        micMuted: true,
        micActive: false,
        interimTranscript: '',
        voiceStage: get().ttsPlaybackState === 'playing' ? 'speaking' : 'muted',
        aiState: get().ttsPlaybackState === 'playing' ? 'speaking' : 'idle',
      });
    },

    async toggleMicrophone() {
      if (get().privacyMode) {
        set({
          micMuted: true,
          micActive: false,
          voiceStage: 'muted',
          micError: 'Privacy mode is active. Disable Privacy Mode in Activity to use microphone.',
        });
        return;
      }
      // If currently unmuted/active -> MUTE (keep Gemini Live session alive & do not stop speaker output)
      if (!get().micMuted && get().micActive) {
        get().muteMicrophone();
        return;
      }

      if (!get().paired || !bablooApi.getToken()) {
        if (get().backendOnline) {
          try {
            await get().pairWebClient('BABLOO Web HUD');
          } catch (pairErr) {
            const msg = pairErr instanceof Error ? pairErr.message : 'Failed to pair Web HUD.';
            set({ micMuted: true, micActive: false, voiceStage: 'error', micError: msg });
            return;
          }
        } else {
          set({
            micMuted: true,
            micActive: false,
            voiceStage: 'error',
            micError: 'Backend is offline. Start BABLOO backend on port 8000 and try again.',
          });
          return;
        }
      }

      const token = bablooApi.getToken();
      if (!token) {
        set({
          micMuted: true,
          micActive: false,
          voiceStage: 'error',
          micError: 'Pair Web HUD first to enable microphone.',
        });
        return;
      }

      logVoiceEvent('mic.manual_unmute');
      geminiLiveClient.setSilenceTimeoutMs(get().silenceTimeoutMs);
      webVoice.setSilenceTimeoutMs(get().silenceTimeoutMs);
      set({ micError: null, liveError: null, interimTranscript: '' });

      // Primary Voice Mode:
      // - When preferredLanguage is 'auto' (or 'tanglish') AND backend multilingual STT (faster-whisper or Gemini audio)
      //   is available + MediaRecorder is supported, capture utterance audio via VAD -> /api/v1/voice/transcribe
      //   so Chrome never locks STT to 'en-IN'.
      const lang = get().preferredLanguage;
      const sttCaps = (get().voiceStatus?.stt as Record<string, unknown> | undefined) || {};
      const backendMultilingualAvailable = Boolean(
        sttCaps.auto_multilingual_supported || sttCaps.gemini_stt_available || sttCaps.faster_whisper_installed
      );
      const useMultilingualBackendStt =
        (lang === 'auto' || lang === 'tanglish') &&
        backendMultilingualAvailable &&
        typeof MediaRecorder !== 'undefined';

      if (useMultilingualBackendStt) {
        try {
          await geminiLiveClient.startMicrophone({ streamToWs: false });
          const stream = geminiLiveClient.getMicStream();
          if (!stream) {
            throw new Error('Microphone stream unavailable.');
          }
          activeMultilingualCleanup?.();
          set({
            micMuted: false,
            micActive: true,
            voiceStage: 'listening',
            aiState: 'listening',
          });

          let recorder: MediaRecorder | null = null;
          let chunks: BlobPart[] = [];
          let speechStartedAt = 0;
          let lastVoiceAt = 0;
          let disposed = false;

          const pickMime = () => {
            for (const candidate of ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus']) {
              if (MediaRecorder.isTypeSupported(candidate)) return candidate;
            }
            return '';
          };

          let transcribingInFlight = false;
          const intervalId = window.setInterval(() => {
            if (disposed || get().micMuted || !get().micActive) return;
            // Do not self-trigger on TTS speaker playback or while previous STT/AI turn is in flight
            if (!recorder && (get().ttsPlaybackState === 'playing' || get().aiState === 'thinking' || transcribingInFlight)) {
              return;
            }
            const level = geminiLiveClient.getInputLevel();
            const now = performance.now();
            if (!recorder && level > 0.045) {
              const mime = pickMime();
              recorder = mime ? new MediaRecorder(stream, { mimeType: mime }) : new MediaRecorder(stream);
              chunks = [];
              speechStartedAt = now;
              lastVoiceAt = now;
              recorder.ondataavailable = (ev) => {
                if (ev.data && ev.data.size > 0) chunks.push(ev.data);
              };
              recorder.onstop = () => {
                const durMs = performance.now() - speechStartedAt;
                const recordedChunks = chunks;
                const mimeType = recorder?.mimeType || 'audio/webm';
                recorder = null;
                chunks = [];
                if (disposed || get().micMuted || durMs < 350 || recordedChunks.length === 0) {
                  if (!get().micMuted && get().micActive) {
                    set({ voiceStage: 'listening', aiState: 'listening' });
                  }
                  return;
                }
                const blob = new Blob(recordedChunks, { type: mimeType });
                transcribingInFlight = true;
                set({ voiceStage: 'transcribing' });
                void bablooApi
                  .transcribeVoice(blob, 'auto')
                  .then((sttRes) => {
                    transcribingInFlight = false;
                    const cleaned = (sttRes.text || '').trim();
                    if (!cleaned || get().micMuted) {
                      if (!get().micMuted && get().micActive) {
                        set({ voiceStage: 'listening', aiState: 'listening' });
                      }
                      return;
                    }
                    logVoiceEvent('TRANSCRIPTION_RECEIVED', {
                      sttProvider: sttRes.provider,
                      sttDetectedLang: sttRes.language,
                      confidence: sttRes.confidence,
                      transcriptPreview: cleaned.slice(0, 60),
                    });
                    pendingVoiceDiag = {
                      audioCaptureStatus: 'active (MediaRecorder + AnalyserNode VAD)',
                      sttProvider: sttRes.provider,
                      sttConfiguredLang: 'auto',
                      sttDetectedLang: sttRes.language,
                      transcript: cleaned,
                      languageConfidence: sttRes.confidence,
                    };
                    set({ voiceStage: 'detecting_language' });
                    void get().sendCommand(cleaned, true);
                  })
                  .catch((err) => {
                    transcribingInFlight = false;
                    logVoiceEvent('stt.transcribe_error', { err: String(err) }, 'warn');
                    if (!get().micMuted && get().micActive) {
                      set({ voiceStage: 'listening', aiState: 'listening' });
                    }
                  });
              };
              recorder.start(150);
              set({ voiceStage: 'listening' });
            } else if (recorder) {
              if (level > 0.038) {
                lastVoiceAt = now;
              }
              const silenceMs = get().silenceTimeoutMs;
              if (now - lastVoiceAt >= silenceMs || now - speechStartedAt >= 15000) {
                if (recorder.state === 'recording') {
                  recorder.stop();
                }
              }
            }
          }, 70);

          activeMultilingualCleanup = () => {
            disposed = true;
            window.clearInterval(intervalId);
            if (recorder && recorder.state === 'recording') {
              try {
                recorder.stop();
              } catch {
                // ignore
              }
            }
          };
          return;
        } catch (micErr) {
          const msg = micErr instanceof Error ? micErr.message : 'Microphone permission denied.';
          geminiLiveClient.muteMicrophone();
          set({ micMuted: true, micActive: false, voiceStage: 'error', micError: msg, aiState: 'error' });
          return;
        }
      }

      if (webVoice.isRecognitionSupported()) {
        try {
          await geminiLiveClient.startMicrophone({ streamToWs: false });
          const sttLocale: WebVoiceLang =
            lang === 'auto' || lang === 'tanglish' ? 'en-IN' : mapLanguageToLocale(lang);
          set({
            micMuted: false,
            micActive: true,
            voiceStage: 'listening',
            aiState: 'listening',
          });
          webVoice.startListening(
            sttLocale,
            {
              onInterim: (partial) => {
                if (!get().micMuted && partial.trim()) {
                  // Interrupt BABLOO if user starts speaking while TTS is playing
                  if (get().ttsPlaybackState === 'playing') {
                    webVoice.stopSpeaking();
                  }
                  set({ interimTranscript: partial.trim(), voiceStage: 'transcribing' });
                }
              },
              onFinal: (t) => {
                const cleaned = t.trim();
                set({ interimTranscript: '' });
                if (cleaned && get().paired && !get().micMuted) {
                  logVoiceEvent('TRANSCRIPTION_RECEIVED', {
                    sttProvider: 'web_speech_api',
                    sttLocale,
                    transcriptPreview: cleaned.slice(0, 60),
                    chars: cleaned.length,
                  });
                  pendingVoiceDiag = {
                    audioCaptureStatus: 'active (Web Speech API + AnalyserNode)',
                    sttProvider: 'web_speech_api',
                    sttConfiguredLang: lang === 'auto' ? `${sttLocale} (auto-fallback)` : sttLocale,
                    sttDetectedLang: sttLocale.split('-')[0],
                    transcript: cleaned,
                    languageConfidence: lang === 'auto' ? 0.65 : 0.9,
                  };
                  set({ voiceStage: 'detecting_language' });
                  void get().sendCommand(cleaned, true);
                } else if (!get().micMuted && get().micActive) {
                  set({ voiceStage: 'listening', aiState: 'listening' });
                }
              },
              onError: (err) => {
                // Only mute on fatal permission/hardware errors; never auto-mute on silence
                logVoiceEvent('stt.fatal_callback', { err }, 'error');
                geminiLiveClient.muteMicrophone();
                set({
                  micMuted: true,
                  micActive: false,
                  interimTranscript: '',
                  voiceStage: 'error',
                  micError: err,
                  aiState: 'error',
                });
              },
              onEnd: () => {
                // Do NOT auto-mute when recognition ends; webVoice restarts while keepAlive is true
                logVoiceEvent('stt.session_ended', { micMuted: get().micMuted });
              },
            },
            { silenceTimeoutMs: get().silenceTimeoutMs }
          );
          return;
        } catch (micErr) {
          const msg = micErr instanceof Error ? micErr.message : 'Microphone permission denied.';
          geminiLiveClient.muteMicrophone();
          set({ micMuted: true, micActive: false, voiceStage: 'error', micError: msg, aiState: 'error' });
          return;
        }
      }

      // Secondary fallback: Gemini Live WebSocket when browser Web Speech API is unavailable
      try {
        if (!geminiLiveClient.isConnected()) {
          await geminiLiveClient.connect(bablooApi.getBaseUrl(), token);
        }
        await geminiLiveClient.startMicrophone({ streamToWs: true });
        set({
          micMuted: false,
          micActive: true,
          liveSessionStatus: 'connected',
          voiceStage: 'listening',
          aiState: 'listening',
        });
      } catch (liveErr) {
        const msg = liveErr instanceof Error ? liveErr.message : 'Microphone permission denied.';
        geminiLiveClient.muteMicrophone();
        set({ micMuted: true, micActive: false, voiceStage: 'error', micError: msg, aiState: 'error' });
      }
    },

    stopLiveVoice() {
      geminiLiveClient.disconnect();
      webVoice.stopListening();
      set({
        micActive: false,
        micMuted: true,
        liveSessionStatus: 'disconnected',
        aiState: 'idle',
        audioPlaybackStatus: 'Idle',
      });
    },

    interruptLiveVoice() {
      geminiLiveClient.interrupt();
      set({ aiState: 'listening', audioPlaybackStatus: 'Interrupted' });
    },

    pauseSpeaking: () => webVoice.pauseSpeaking(),
    resumeSpeaking: () => webVoice.resumeSpeaking(),
    stopSpeaking: () => {
      webVoice.stopSpeaking();
      const stayListening = !get().micMuted && get().micActive;
      set({ aiState: stayListening ? 'listening' : 'idle', audioPlaybackStatus: 'Idle' });
    },

    togglePrivacyMode: () => {
      const next = !get().privacyMode;
      if (next) {
        webVoice.stopListening();
        webVoice.stopSpeaking();
      }
      set({ privacyMode: next, micActive: false, aiState: 'idle' });
    },

    emergencyStop: () => {
      activeAbortController?.abort();
      webVoice.stopListening();
      webVoice.stopSpeaking();
      bablooWs.disconnect();
      set({
        micActive: false,
        streaming: false,
        wsConnected: false,
        aiState: 'idle',
        lastError: 'Emergency stop activated. Voice, generation, and WebSocket halted.',
      });
    },

    async bootstrap() {
      const savedUrl = localStorage.getItem(STORAGE_URL);
      const savedToken = localStorage.getItem(STORAGE_TOKEN);
      const savedDevice = localStorage.getItem(STORAGE_DEVICE);
      const savedLang = localStorage.getItem(STORAGE_LANG) as
        | 'auto'
        | 'ta'
        | 'ml'
        | 'te'
        | 'kn'
        | 'hi'
        | 'tanglish'
        | 'en'
        | null;
      if (savedLang) {
        set({ preferredLanguage: savedLang });
      }
      if (savedUrl) {
        bablooApi.setBaseUrl(savedUrl);
        set({ apiUrl: savedUrl });
      }
      await get().refreshHealth();
      if (savedToken && savedDevice) {
        bablooApi.setToken(savedToken);
        set({ paired: true, deviceId: savedDevice });
        bablooWs.connect(bablooApi.getBaseUrl(), savedToken);
        await get().refreshAllData();
      } else if (get().backendOnline) {
        // Silent background session initialization so user sees one unified AI interface
        try {
          await get().pairWebClient('BABLOO Web HUD');
        } catch {
          // Non-fatal; will retry on first user interaction
        }
      }
    },

    async refreshHealth() {
      try {
        const [health, voiceStatus] = await Promise.all([
          bablooApi.health(),
          bablooApi.getVoiceStatus().catch(() => null),
        ]);
        const prevErr = get().lastError;
        const preserveAuthErr =
          !get().paired && prevErr && prevErr.toLowerCase().includes('session');
        set({
          health,
          voiceStatus,
          backendOnline: health.status === 'ok',
          lastError: preserveAuthErr ? prevErr : null,
        });
      } catch (err) {
        set({
          backendOnline: false,
          health: null,
          lastError: err instanceof Error ? err.message : 'Backend unreachable',
        });
      }
    },

    async refreshAllData() {
      if (!get().paired) return;
      try {
        const [devices, tools, confirmations, memories, auditLogs, mobileApps, telemetry, autonomyConfig] =
          await Promise.all([
            bablooApi.listDevices(),
            bablooApi.listTools(),
            bablooApi.listPendingConfirmations(),
            bablooApi.listMemories(),
            bablooApi.listAuditLogs(40),
            bablooApi.listMobileApps().catch(() => [] as MobileAppRecord[]),
            bablooApi.getTelemetry().catch(() => null),
            bablooApi.getAutonomy().catch(() => null),
          ]);
        set({
          devices,
          tools,
          confirmations,
          memories,
          auditLogs,
          mobileApps,
          telemetry,
          autonomyConfig,
        });
      } catch {
        // Handled by onUnauthorized or health indicator
      }
    },

    async pairWebClient(deviceName: string, apiUrl?: string) {
      if (apiUrl) {
        bablooApi.setBaseUrl(apiUrl);
        localStorage.setItem(STORAGE_URL, apiUrl);
        set({ apiUrl });
      }
      const scopes = [
        'command:execute',
        'device:read',
        'device:manage',
        'memory:read',
        'memory:write',
        'desktop:control',
        'desktop:admin',
        'android:control',
        'ios:control',
      ];
      const init = await bablooApi.initPair(deviceName, scopes);
      const complete = await bablooApi.completePair(init.code);
      localStorage.setItem(STORAGE_TOKEN, complete.access_token);
      localStorage.setItem(STORAGE_DEVICE, complete.device_id);
      bablooApi.setToken(complete.access_token);
      set({ paired: true, deviceId: complete.device_id, lastError: null });
      bablooWs.connect(bablooApi.getBaseUrl(), complete.access_token);
      await get().refreshHealth();
      await get().refreshAllData();
    },

    async unpairWebClient() {
      const devId = get().deviceId;
      if (devId) {
        await bablooApi.revokeDevice(devId).catch(() => {});
      }
      bablooWs.disconnect();
      bablooApi.setToken(null);
      localStorage.removeItem(STORAGE_TOKEN);
      localStorage.removeItem(STORAGE_DEVICE);
      set({ paired: false, deviceId: null, wsConnected: false, devices: [] });
    },

    async sendCommand(text: string, useStream = false, targetDeviceId?: string | null) {
      if (!get().paired || !bablooApi.getToken()) {
        if (get().backendOnline) {
          await get().pairWebClient('BABLOO Web HUD');
        }
      }
      const startedAt = performance.now();
      const inputDetectedLang =
        get().preferredLanguage !== 'auto'
          ? get().preferredLanguage
          : detectMessageLanguage(text);
      logVoiceEvent('REQUEST_SENT', {
        endpoint: useStream ? '/api/v1/commands/stream' : '/api/v1/commands',
        chars: text.length,
        detectedInputLang: inputDetectedLang,
        useStream,
      });
      const userMsg: ChatMessage = {
        id: `usr_${Date.now()}`,
        role: 'user',
        text,
        language: inputDetectedLang,
        timestamp: new Date().toISOString(),
      };
      // Cancel any outdated in-flight request safely
      activeAbortController?.abort();

      set((s) => ({
        messages: [...s.messages, userMsg],
        aiState: 'thinking',
        voiceStage: 'thinking',
        lastError: null,
      }));

      try {
        if (useStream) {
          const msgId = `ai_${Date.now()}`;
          activeAbortController = new AbortController();
          set((s) => ({
            streaming: true,
            messages: [
              ...s.messages,
              {
                id: msgId,
                role: 'babloo',
                text: '',
                language: get().voiceLang,
                responseType: 'ai_generated',
                timestamp: new Date().toISOString(),
              },
            ],
          }));

          let fullText = '';
          let streamedCmdResult: CommandResponse | undefined;
          let streamLang: string = inputDetectedLang;
          let ttsPending = '';
          let ttsEnqueuedCount = 0;
          const signal = activeAbortController.signal;
          const shouldSpeak = get().soundEffects && !get().privacyMode && get().paired;
          if (shouldSpeak) {
            webVoice.stopSpeaking();
          }
          const onTtsDone = () => {
            const stay = !get().micMuted && get().micActive;
            set({
              aiState: stay ? 'listening' : 'idle',
              voiceStage: stay ? 'listening' : 'muted',
              audioPlaybackStatus: 'Idle',
            });
          };
          let ttsChain: Promise<void> = Promise.resolve();
          const enqueueTtsChunk = (rawSentence: string) => {
            const clean = rawSentence.replace(/[*`#]+/g, '').trim();
            if (!clean || !shouldSpeak || signal.aborted) return;
            ttsEnqueuedCount++;
            ttsChain = ttsChain.then(async () => {
              if (signal.aborted) return;
              try {
                const targetLang = streamLang === 'auto' ? detectMessageLanguage(clean) : streamLang;
                const voiceName =
                  targetLang.startsWith('ta') || targetLang === 'tanglish'
                    ? 'ta-IN-ValluvarNeural'
                    : targetLang.startsWith('ml')
                      ? 'ml-IN-MidhunNeural'
                      : targetLang.startsWith('te')
                        ? 'te-IN-MohanNeural'
                        : targetLang.startsWith('kn')
                          ? 'kn-IN-GaganNeural'
                          : targetLang.startsWith('hi')
                            ? 'hi-IN-MadhurNeural'
                            : 'en-IN-PrabhatNeural';
                logVoiceEvent('TTS_CHUNK_SELECTED', {
                  detectedLanguage: targetLang,
                  ttsVoice: voiceName,
                  chars: clean.length,
                });
                set({
                  aiState: 'speaking',
                  voiceStage: 'speaking',
                  audioPlaybackStatus: 'Synthesizing...',
                });
                const blob = await bablooApi.synthesizeVoice(
                  clean,
                  targetLang,
                  get().ttsRate,
                  get().cloudTtsEnabled
                );
                if (!signal.aborted) {
                  await webVoice.enqueueAudioBlob(blob, onTtsDone);
                }
              } catch (err) {
                logVoiceEvent(
                  'tts.chunk_error',
                  { error: err instanceof Error ? err.message : 'chunk_tts_error' },
                  'warn'
                );
                if (get().ttsPlaybackState !== 'playing') {
                  onTtsDone();
                }
              }
            });
          };

          await bablooApi.streamChat(
            text,
            (token, commandResult, language) => {
              fullText += token;
              if (commandResult) streamedCmdResult = commandResult;
              if (commandResult?.language) streamLang = commandResult.language;
              else if (language) streamLang = language;

              if (shouldSpeak && token) {
                ttsPending += token;
                const match = ttsPending.match(/^([\s\S]{16,}?[.!?\u0964\n])\s+([\s\S]*)$/);
                if (match) {
                  enqueueTtsChunk(match[1]);
                  ttsPending = match[2];
                }
              }

              set((s) => ({
                detectedLanguage: streamLang !== 'auto' ? streamLang : s.detectedLanguage,
                voiceLang: streamLang !== 'auto' ? mapLanguageToLocale(streamLang) : s.voiceLang,
                messages: s.messages.map((m) =>
                  m.id === msgId
                    ? {
                        ...m,
                        text: fullText,
                        language: streamLang,
                        responseType: commandResult?.response_type ?? m.responseType,
                        verified: commandResult?.verified ?? m.verified,
                      }
                    : m
                ),
              }));
            },
            signal,
            get().preferredProvider,
            get().preferredLanguage
          );

          if (shouldSpeak && ttsPending.trim() && !signal.aborted) {
            enqueueTtsChunk(ttsPending.trim());
          }

          const stayListening = !get().micMuted && get().micActive;
          const latencyMs = Math.round(performance.now() - startedAt);
          logVoiceEvent('AI_RESPONSE_RECEIVED', {
            latencyMs,
            language: streamLang,
            chars: fullText.length,
            ttsChunks: ttsEnqueuedCount,
            stream: true,
          });
          const resolvedVoiceLang = mapLanguageToLocale(streamLang);
          const diagBase = pendingVoiceDiag;
          pendingVoiceDiag = null;
          const diagRecord: VoiceDiagnosticRecord = {
            id: `vdiag_${Date.now()}`,
            timestamp: new Date().toISOString(),
            audioCaptureStatus: diagBase?.audioCaptureStatus || (useStream ? 'text_stream' : 'text_input'),
            sttProvider: diagBase?.sttProvider || 'text_chat',
            sttConfiguredLang: diagBase?.sttConfiguredLang || get().preferredLanguage,
            sttDetectedLang: diagBase?.sttDetectedLang || inputDetectedLang,
            transcript: diagBase?.transcript || text,
            centralDetectedLang: inputDetectedLang,
            languageConfidence: diagBase?.languageConfidence ?? 0.9,
            orchestratorLang: streamLang,
            responseLang: streamLang,
            ttsVoice: get().selectedEdgeVoice,
            ttsLocale: resolvedVoiceLang,
            latencyMs,
          };
          set((s) => ({
            streaming: false,
            aiState: ttsEnqueuedCount > 0 ? 'speaking' : stayListening ? 'listening' : 'idle',
            voiceStage: ttsEnqueuedCount > 0 ? 'speaking' : stayListening ? 'listening' : 'muted',
            latestVoiceDiagnostic: diagRecord,
            voiceDiagnostics: [diagRecord, ...s.voiceDiagnostics].slice(0, 15),
          }));
          if (streamedCmdResult) {
            await get().refreshAllData();
          }
          return;
        }

        const res = await bablooApi.submitCommand(text, {
          targetDeviceId,
          preferredProvider: get().preferredProvider,
          preferredLanguage: get().preferredLanguage,
          requestId: `req_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`,
        });
        const latencyMs = Math.round(performance.now() - startedAt);
        logVoiceEvent('AI_RESPONSE_RECEIVED', {
          latencyMs,
          language: res.language,
          provider: res.provider,
          status: res.status,
          chars: res.reply_text.length,
        });
        if (res.language) {
          set({
            detectedLanguage: res.language,
            voiceLang: mapLanguageToLocale(res.language),
          });
        }
        const diagBase2 = pendingVoiceDiag;
        pendingVoiceDiag = null;
        const diagRecord2: VoiceDiagnosticRecord = {
          id: `vdiag_${Date.now()}`,
          timestamp: new Date().toISOString(),
          audioCaptureStatus: diagBase2?.audioCaptureStatus || 'text_input',
          sttProvider: diagBase2?.sttProvider || 'text_chat',
          sttConfiguredLang: diagBase2?.sttConfiguredLang || get().preferredLanguage,
          sttDetectedLang: diagBase2?.sttDetectedLang || inputDetectedLang,
          transcript: diagBase2?.transcript || text,
          centralDetectedLang: inputDetectedLang,
          languageConfidence: diagBase2?.languageConfidence ?? 0.9,
          orchestratorLang: res.language,
          responseLang: res.language,
          ttsVoice: get().selectedEdgeVoice,
          ttsLocale: mapLanguageToLocale(res.language),
          latencyMs,
        };
        set((s) => ({
          latestVoiceDiagnostic: diagRecord2,
          voiceDiagnostics: [diagRecord2, ...s.voiceDiagnostics].slice(0, 15),
        }));
        const aiMsg: ChatMessage = {
          id: res.command_id,
          role: 'babloo',
          text: res.reply_text,
          language: res.language,
          responseType: res.response_type,
          verified: res.verified,
          provider: res.provider,
          timestamp: new Date().toISOString(),
        };
        set((s) => ({
          messages: [...s.messages, aiMsg],
          aiState: res.status === 'denied' || res.status === 'failed' ? 'error' : 'speaking',
        }));

        if (get().soundEffects && !get().privacyMode) {
          void get().speakResponse(res.reply_text, res.language);
        } else {
          const stayListening = !get().micMuted && get().micActive;
          setTimeout(() => set({ aiState: stayListening ? 'listening' : 'idle' }), 900);
        }

        await get().refreshAllData();
      } catch (err) {
        if (
          activeAbortController?.signal.aborted === false ||
          (err instanceof DOMException && err.name === 'AbortError')
        ) {
          return;
        }
        const msg = err instanceof Error ? err.message : 'Command failed';
        logVoiceEvent('api.command_error', { error: msg }, 'error');
        set({
          streaming: false,
          aiState: 'error',
          lastError: msg,
        });
        // Never leave BABLOO stuck in error/processing if mic is still active
        setTimeout(() => {
          if (get().aiState === 'error') {
            const stayListening = !get().micMuted && get().micActive;
            set({ aiState: stayListening ? 'listening' : 'idle' });
          }
        }, 2500);
      }
    },

    stopGeneration() {
      activeAbortController?.abort();
      webVoice.stopSpeaking();
      set({ streaming: false, aiState: 'idle' });
    },

    async resolveConfirmation(id: string, decision: 'approve' | 'deny') {
      set({ aiState: 'executing', executionToast: null });
      try {
        const res = (await bablooApi.resolveConfirmation(id, decision)) as {
          status?: string;
          execution?: {
            status?: string;
            verified?: boolean;
            reply_text?: string;
            language?: string;
          };
        };

        if (decision === 'deny') {
          set((s) => ({
            aiState: 'idle',
            executionToast: { kind: 'error', text: 'Action rejected by operator.' },
            messages: [
              ...s.messages,
              {
                id: `deny_${Date.now()}`,
                role: 'babloo',
                text: 'Action rejected. Nothing was executed.',
                language: get().voiceLang,
                responseType: 'security_denied',
                verified: false,
                timestamp: new Date().toISOString(),
              },
            ],
          }));
          await get().refreshAllData();
          return;
        }

        const exec = res.execution;
        const verified = res.status === 'executed' && Boolean(exec?.verified);
        const replyText =
          res.status === 'expired'
            ? 'Confirmation expired. Nothing was executed.'
            : res.status === 'denied'
              ? 'Action rejected. Nothing was executed.'
              : exec?.reply_text ||
                (verified ? 'Action verified and completed.' : 'Action failed or Windows agent is offline.');

        set((s) => ({
          confirmations: s.confirmations.filter((c) => c.id !== id),
          aiState: verified ? 'speaking' : 'error',
          executionToast: {
            kind: verified ? 'success' : 'error',
            text: replyText,
          },
          messages: [
            ...s.messages,
            {
              id: `exec_${Date.now()}`,
              role: 'babloo',
              text: replyText,
              language: exec?.language || get().voiceLang,
              responseType: verified ? 'verified_action' : 'security_denied',
              verified,
              timestamp: new Date().toISOString(),
            },
          ],
        }));

        if (get().soundEffects && !get().privacyMode) {
          void get().speakResponse(replyText, exec?.language || get().voiceLang);
        } else {
          setTimeout(() => set({ aiState: 'idle' }), 1000);
        }

        await get().refreshAllData();
      } catch (err) {
        const msg = err instanceof Error ? err.message : 'Confirmation failed';
        set({
          aiState: 'error',
          lastError: msg,
          executionToast: { kind: 'error', text: msg },
        });
      }
    },

    async createMemoryEntry(key: string, content: string) {
      await bablooApi.createMemory(key, content);
      await get().refreshAllData();
    },

    async deleteMemoryEntry(id: string) {
      await bablooApi.deleteMemory(id);
      set((s) => ({ memories: s.memories.filter((m) => m.id !== id) }));
    },

    clearMessages() {
      set({ messages: [] });
    },
  };
});
