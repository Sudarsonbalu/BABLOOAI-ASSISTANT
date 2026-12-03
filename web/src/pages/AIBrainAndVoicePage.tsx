import React, { useEffect, useState } from 'react';
import { RefreshCw, Volume2 } from 'lucide-react';
import { bablooApi } from '../services/api/bablooApi';
import { useBablooWebStore } from '../stores/useBablooWebStore';

interface LanguageVoiceInfo {
  label: string;
  bcp47: string;
  voice: string;
  status: string;
}

interface VoiceStatusPayload {
  tts?: {
    engine?: string;
    mode?: string;
    supported_languages?: Record<string, LanguageVoiceInfo>;
  };
}

const TEST_VOICE_SAMPLES: {
  key: string;
  label: string;
  bcp47: string;
  sampleText: string;
}[] = [
  { key: 'ta-IN', label: 'Tamil (ta-IN)', bcp47: 'ta-IN', sampleText: 'வணக்கம்! நான் பாப்லூ.' },
  {
    key: 'en-IN',
    label: 'English India (en-IN)',
    bcp47: 'en-IN',
    sampleText: 'Hello! BABLOO Indian English voice online.',
  },
  {
    key: 'tanglish',
    label: 'Tanglish (ta-IN)',
    bcp47: 'tanglish',
    sampleText: 'Vanakkam! Naan BABLOO, unga personal AI OS.',
  },
  {
    key: 'ml-IN',
    label: 'Malayalam (ml-IN)',
    bcp47: 'ml-IN',
    sampleText: 'നമസ്കാരം! ഞാൻ ബാബ്ലൂ ആണ്.',
  },
  {
    key: 'te-IN',
    label: 'Telugu (te-IN)',
    bcp47: 'te-IN',
    sampleText: 'నమస్కారం! నేను బాబ్లూని.',
  },
  {
    key: 'kn-IN',
    label: 'Kannada (kn-IN)',
    bcp47: 'kn-IN',
    sampleText: 'ನಮಸ್ಕಾರ! ನಾನು ಬಾಬ್ಲೂ.',
  },
];

export const AIBrainAndVoicePage: React.FC<{ mode: 'ai' | 'voice' }> = ({ mode }) => {
  const {
    health,
    tools,
    aiState,
    micActive,
    detectedLanguage,
    selectedEdgeVoice,
    audioPlaybackStatus,
    liveSessionStatus,
    liveError,
    firstAudioLatencyMs,
    startLiveVoice,
    stopLiveVoice,
    interruptLiveVoice,
    speakResponse,
    pauseSpeaking,
    resumeSpeaking,
    stopSpeaking,
    ttsPlaybackState,
  } = useBablooWebStore();

  const [voiceStatus, setVoiceStatus] = useState<VoiceStatusPayload | null>(null);
  const [statusError, setStatusError] = useState<string | null>(null);

  const loadVoiceStatus = async () => {
    try {
      const data = (await bablooApi.getVoiceStatus()) as VoiceStatusPayload;
      setVoiceStatus(data);
      setStatusError(null);
    } catch (err) {
      setStatusError(err instanceof Error ? err.message : 'Unable to fetch voice status');
    }
  };

  useEffect(() => {
    if (mode === 'voice') {
      void loadVoiceStatus();
    }
  }, [mode]);

  const ttsInfo = voiceStatus?.tts;
  const langMap = ttsInfo?.supported_languages || {};

  return (
    <div className="p-5 space-y-5 overflow-y-auto h-full">
      <div className="flex items-center justify-between border-b border-cyan-500/20 pb-3">
        <div>
          <h2 className="text-sm font-semibold tracking-[0.25em] text-cyan-300">
            {mode === 'ai' ? 'AI BRAIN & TOOL ALLOWLIST' : 'BABLOO VOICE CENTER'}
          </h2>
          <p className="text-xs text-slate-400 mt-0.5">
            {mode === 'ai'
              ? 'Live LLMRouter status (/api/v1/health) and allowlisted tools (/api/v1/tools)'
              : 'Automatic Multilingual Detection + Edge Neural TTS (Indian Male Voices)'}
          </p>
        </div>
        {mode === 'voice' && (
          <button
            onClick={loadVoiceStatus}
            className="px-3 py-1.5 border border-cyan-500/40 text-xs text-cyan-300 flex items-center gap-1.5 hover:bg-cyan-500/10"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
        )}
      </div>

      {mode === 'ai' ? (
        <>
          <div className="hud-panel p-4 space-y-3 text-xs">
            <div className="flex justify-between">
              <span className="text-slate-400">Active Failover Status</span>
              <span
                className={
                  health?.providers.router_state === 'OLLAMA_ACTIVE'
                    ? 'text-amber-300 font-semibold'
                    : health?.providers.router_state === 'OLLAMA_UNAVAILABLE'
                      ? 'text-rose-300 font-semibold'
                      : 'text-emerald-400 font-semibold'
                }
              >
                {health?.providers.status_label ||
                  (health?.providers.gemini?.connected ? 'GEMINI – CONNECTED' : 'Checking...')}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-400">Serving Model</span>
              <span className="text-cyan-200 font-semibold">
                {health?.providers.active_model || health?.providers.gemini?.model || 'gemini-2.5-flash'}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-400">Primary (Gemini)</span>
              <span
                className={
                  health?.providers.gemini?.connected ? 'text-emerald-400 font-semibold' : 'text-rose-300 font-semibold'
                }
              >
                {health?.providers.gemini?.connected
                  ? 'Connected'
                  : health?.providers.router_state === 'GEMINI_QUOTA_EXHAUSTED'
                    ? `Quota Exhausted (${health?.providers.cooldown_remaining_seconds ?? 0}s cooldown)`
                    : 'Disconnected'}
              </span>
            </div>
            {health?.providers.gemini?.error ? (
              <div className="text-[11px] text-rose-300 border border-rose-500/30 bg-rose-500/10 px-2.5 py-1.5 rounded">
                {health.providers.gemini.error}
              </div>
            ) : null}
            <div className="flex justify-between">
              <span className="text-slate-400">Local Failover (Ollama)</span>
              <span
                className={
                  health?.providers.ollama.available ? 'text-emerald-400' : 'text-slate-400'
                }
              >
                {health?.providers.ollama.available
                  ? `${health?.providers.active_provider === 'ollama' ? 'ACTIVE' : 'Standby Ready'} (${health.providers.ollama.model})`
                  : health?.providers.ollama.error || 'Offline'}
              </span>
            </div>
          </div>

          <div className="space-y-2">
            <div className="text-xs font-semibold text-cyan-300">
              ALLOWLISTED ACTION REGISTRY ({tools.length})
            </div>
            {tools.map((t) => (
              <div key={t.action_name} className="hud-panel p-3 text-xs">
                <div className="flex justify-between">
                  <span className="text-cyan-200 font-semibold">{t.action_name}</span>
                  <span className="text-[10px] text-amber-300 uppercase">
                    {t.risk_level} · {t.requires_confirmation ? 'CONFIRM' : 'AUTO'}
                  </span>
                </div>
                <div className="text-[11px] text-slate-400 mt-1">{t.description}</div>
              </div>
            ))}
          </div>
        </>
      ) : (
        <div className="space-y-4">
          {statusError && (
            <div className="border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-200">
              {statusError}
            </div>
          )}

          {/* Automatic Voice & Gemini Live Status */}
          <div className="hud-panel p-4 space-y-2.5 text-xs">
            <div className="flex items-center justify-between">
              <div className="text-cyan-300 font-semibold tracking-wider">GEMINI LIVE VOICE & MULTILINGUAL STATUS</div>
              <div className="flex items-center gap-2">
                {liveSessionStatus === 'connected' ? (
                  <>
                    <button
                      type="button"
                      onClick={interruptLiveVoice}
                      className="px-2.5 py-1 border border-amber-400/50 text-amber-200 hover:bg-amber-500/10"
                    >
                      Interrupt
                    </button>
                    <button
                      type="button"
                      onClick={stopLiveVoice}
                      className="px-2.5 py-1 border border-rose-400/50 text-rose-200 hover:bg-rose-500/10"
                    >
                      Disconnect Live
                    </button>
                  </>
                ) : (
                  <button
                    type="button"
                    onClick={() => void startLiveVoice()}
                    className="px-2.5 py-1 border border-cyan-400/60 bg-cyan-500/15 text-cyan-100 hover:bg-cyan-500/25"
                  >
                    {liveSessionStatus === 'connecting' ? 'Connecting...' : 'Start Gemini Live'}
                  </button>
                )}
              </div>
            </div>

            <div className="flex justify-between">
              <span className="text-slate-400">Voice Engine</span>
              <span className={liveSessionStatus === 'connected' ? 'text-emerald-400 font-semibold' : 'text-cyan-200'}>
                {liveSessionStatus === 'connected'
                  ? 'Connected (Gemini Live)'
                  : 'Disconnected (Edge TTS Fallback Ready)'}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-400">Live Session Status</span>
              <span className="text-cyan-200 uppercase">{liveSessionStatus}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-400">Microphone Status</span>
              <span className={micActive ? 'text-emerald-400' : 'text-slate-300'}>
                {micActive ? 'Streaming 16 kHz PCM' : 'Idle'}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-400">Response Generation Status</span>
              <span className="text-cyan-200 uppercase">{aiState}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-400">Language Detection Mode</span>
              <span className="text-emerald-400 font-semibold">Automatic (6 Languages)</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-400">Detected Language</span>
              <span className="text-cyan-200 font-medium">
                {detectedLanguage === 'auto' ? 'Waiting for utterance (Auto)' : detectedLanguage}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-400">Selected Edge Fallback Voice</span>
              <span className="text-cyan-200 font-mono">{selectedEdgeVoice}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-400">Audio Playback Status</span>
              <span className="text-cyan-300">
                {audioPlaybackStatus}
                {firstAudioLatencyMs !== null ? ` • First audio: ${firstAudioLatencyMs} ms` : ''}
              </span>
            </div>
            {liveError ? (
              <div className="text-[11px] text-rose-300 border border-rose-500/30 bg-rose-500/10 px-2.5 py-1.5 rounded">
                {liveError}
              </div>
            ) : null}
          </div>

          {/* Edge Neural Voice Map & Test Voice Buttons */}
          <div className="hud-panel p-4 space-y-3 text-xs">
            <div className="text-cyan-300 font-semibold tracking-wider">
              EDGE NEURAL VOICE MATRIX & TEST PLAYBACK
            </div>
            <div className="space-y-2">
              {TEST_VOICE_SAMPLES.map((item) => {
                const lookupKey = item.bcp47 === 'tanglish' ? 'tanglish' : item.bcp47;
                const info = langMap[lookupKey];
                return (
                  <div
                    key={item.key}
                    className="border border-cyan-500/20 bg-slate-950/60 p-3 flex flex-wrap items-center justify-between gap-2"
                  >
                    <div>
                      <div className="font-semibold text-slate-100">{item.label}</div>
                      <div className="text-[11px] text-slate-400 mt-0.5">
                        Edge Neural Voice:{' '}
                        <span className="text-cyan-300 font-mono">
                          {info?.voice || 'ta-IN-ValluvarNeural'}
                        </span>
                      </div>
                    </div>
                    <button
                      onClick={() => speakResponse(item.sampleText, item.bcp47)}
                      className="px-3 py-1.5 border border-cyan-400/50 text-cyan-200 flex items-center gap-1.5 hover:bg-cyan-500/10"
                    >
                      <Volume2 className="h-3.5 w-3.5" /> Test Voice
                    </button>
                  </div>
                );
              })}
            </div>

            <div className="flex gap-2 pt-2 border-t border-cyan-500/15">
              <button onClick={pauseSpeaking} className="px-3 py-1 border border-slate-600 text-slate-300">
                Pause
              </button>
              <button onClick={resumeSpeaking} className="px-3 py-1 border border-slate-600 text-slate-300">
                Resume
              </button>
              <button onClick={stopSpeaking} className="px-3 py-1 border border-red-500/40 text-red-300">
                Stop ({ttsPlaybackState})
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
