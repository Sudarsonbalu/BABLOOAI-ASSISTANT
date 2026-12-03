import React from 'react';
import { Mic, MicOff, Pause, Play, Settings, Square } from 'lucide-react';
import { useBablooWebStore } from '../../stores/useBablooWebStore';

export const VoiceSettingsPanel: React.FC = () => {
  const {
    preferredLanguage,
    detectedLanguage,
    selectedEdgeVoice,
    micActive,
    micMuted,
    ttsRate,
    ttsPlaybackState,
    audioPlaybackStatus,
    setTtsRate,
    speakResponse,
    toggleMicrophone,
    pauseSpeaking,
    resumeSpeaking,
    stopSpeaking,
  } = useBablooWebStore();
  const isUnmuted = !micMuted && micActive;

  const handleTest = () => {
    const lang =
      preferredLanguage === 'auto'
        ? detectedLanguage && detectedLanguage !== 'auto'
          ? detectedLanguage
          : 'en-IN'
        : preferredLanguage;
    const sample =
      lang.startsWith('ta')
        ? 'வணக்கம்! நான் பாப்லூ.'
        : lang.startsWith('ml')
          ? 'നമസ്കാരം! ഞാൻ ബാബ്ലൂ ആണ്.'
          : lang.startsWith('te')
            ? 'నమస్కారం! నేను బాబ్లూని.'
            : lang.startsWith('kn')
              ? 'ನಮಸ್ಕಾರ! ನಾನು ಬಾಬ್ಲೂ.'
              : lang === 'tanglish'
                ? 'Vanakkam! Naan BABLOO.'
                : 'Hello! BABLOO voice system ready.';
    void speakResponse(sample, lang);
  };

  return (
    <div className="sci-frame px-4 py-2.5 flex flex-col gap-2">
      <div className="flex items-center justify-between text-xs font-semibold text-white border-b border-cyan-400/20 pb-1.5">
        <span className="flex items-center gap-2">
          <Settings className="h-4 w-4 text-cyan-300" /> Voice Settings
        </span>
        <button
          type="button"
          onClick={() => void toggleMicrophone()}
          title={isUnmuted ? 'Mute microphone' : 'Unmute microphone'}
          aria-label={isUnmuted ? 'Mute microphone' : 'Unmute microphone'}
          aria-pressed={isUnmuted}
          className={`text-[10px] px-2 py-0.5 rounded border flex items-center gap-1 transition-colors duration-500 ${
            isUnmuted
              ? 'border-[#F6B93B]/65 bg-[#FFB300]/15 text-[#FFD580]'
              : 'border-[#FF2020]/70 bg-[#E00028]/20 text-[#FF5252]'
          }`}
        >
          {isUnmuted ? <Mic className="h-2.5 w-2.5" /> : <MicOff className="h-2.5 w-2.5" />}
          {isUnmuted ? 'Mic: ON' : 'Mic: MUTED'}
        </button>
      </div>

      <div className="flex items-center gap-3">
        <div className="flex-1 space-y-1.5 text-[11px]">
          <div className="grid grid-cols-[74px_1fr] items-center gap-2">
            <span className="text-slate-300">Detected :</span>
            <span className="text-cyan-200 truncate font-medium">
              {detectedLanguage === 'auto' ? 'Automatic' : detectedLanguage} ({selectedEdgeVoice})
            </span>
          </div>

          <div className="grid grid-cols-[74px_1fr] items-center gap-2">
            <span className="text-slate-300">Speed :</span>
            <select
              value={String(ttsRate)}
              onChange={(e) => setTtsRate(Number(e.target.value))}
              className="rounded bg-slate-950/85 border border-cyan-400/35 px-2 py-1 text-cyan-100"
            >
              <option value="0.85">0.85x</option>
              <option value="1">1.0x</option>
              <option value="1.15">1.15x</option>
              <option value="1.3">1.3x</option>
            </select>
          </div>

          <div className="grid grid-cols-[74px_1fr] items-center gap-2">
            <span className="text-slate-300">Playback :</span>
            <div className="flex items-center gap-1.5">
              <span className="text-cyan-300 text-[10px] min-w-[54px]">{audioPlaybackStatus}</span>
              <button
                type="button"
                onClick={ttsPlaybackState === 'paused' ? resumeSpeaking : pauseSpeaking}
                disabled={ttsPlaybackState === 'idle'}
                className="px-1.5 py-0.5 rounded border border-cyan-400/35 text-[10px] text-cyan-200 disabled:opacity-40 flex items-center gap-1"
              >
                <Pause className="h-2.5 w-2.5" />
                {ttsPlaybackState === 'paused' ? 'Resume' : 'Pause'}
              </button>
              <button
                type="button"
                onClick={stopSpeaking}
                disabled={ttsPlaybackState === 'idle'}
                className="px-1.5 py-0.5 rounded border border-rose-400/40 text-[10px] text-rose-200 disabled:opacity-40 flex items-center gap-1"
              >
                <Square className="h-2.5 w-2.5" />
                Stop
              </button>
            </div>
          </div>
        </div>

        <button
          onClick={handleTest}
          className="px-3.5 py-2.5 rounded-md border border-cyan-300/70 bg-gradient-to-b from-cyan-500/35 to-sky-700/35 text-xs font-semibold text-white flex items-center gap-1.5 hover:from-cyan-500/50 hover:to-sky-600/50 shadow-[0_0_16px_rgba(0,212,255,0.3)] shrink-0"
        >
          Test Voice <Play className="h-3.5 w-3.5 fill-current" />
        </button>
      </div>
    </div>
  );
};
