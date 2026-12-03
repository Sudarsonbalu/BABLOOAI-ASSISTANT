import React, { useState } from 'react';
import { Copy, Mic, MicOff, Pause, Play, Send, Square, Volume2, VolumeX } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import { useBablooWebStore } from '../../stores/useBablooWebStore';
import type { WebVoiceLang } from '../../services/voice/webVoice';

export const CommandBarBottom: React.FC = () => {
  const {
    paired,
    messages,
    aiState,
    streaming,
    micActive,
    micMuted,
    micError: storeMicError,
    wsConnected,
    backendOnline,
    preferredLanguage,
    sendCommand,
    stopGeneration,
    toggleMicrophone,
    setVoiceLang,
    setPreferredLanguage,
    ttsPlaybackState,
    pauseSpeaking,
    resumeSpeaking,
    stopSpeaking,
    speakResponse,
  } = useBablooWebStore();

  const [input, setInput] = useState('');
  const [useStream, setUseStream] = useState(false);

  const handleSubmit = async (e?: React.FormEvent) => {
    e?.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || !paired) return;
    setInput('');
    await sendCommand(trimmed, useStream);
  };

  const handleMicToggle = async () => {
    await toggleMicrophone();
  };

  const latestMessages = messages.slice(-4);

  return (
    <footer className="hud-panel border-t border-cyan-500/20 p-3 flex flex-col gap-2">
      {/* Recent Conversation Strip */}
      {latestMessages.length > 0 && (
        <div className="max-h-36 overflow-y-auto space-y-1.5 pr-1">
          {latestMessages.map((m) => (
            <div
              key={m.id}
              className={`text-xs px-2.5 py-1.5 border ${
                m.role === 'user'
                  ? 'border-sky-500/30 bg-sky-950/30 text-slate-200 ml-8'
                  : 'border-cyan-500/25 bg-slate-950/70 text-cyan-100 mr-8'
              }`}
            >
              <div className="flex items-center justify-between text-[10px] mb-0.5 text-slate-400">
                <span className="font-semibold text-cyan-300">
                  {m.role === 'user' ? 'OPERATOR' : 'BABLOO'}
                </span>
                <div className="flex items-center gap-2">
                  {m.responseType && (
                    <span
                      className={
                        m.verified ? 'text-emerald-400 font-semibold' : 'text-slate-400'
                      }
                    >
                      {m.verified ? 'VERIFIED ACTION' : m.responseType.toUpperCase()}
                    </span>
                  )}
                  <button
                    onClick={() => speakResponse(m.text, m.language)}
                    className="hover:text-cyan-300"
                    title="Play voice response"
                  >
                    <Volume2 className="h-3 w-3" />
                  </button>
                  <button
                    onClick={() => navigator.clipboard?.writeText(m.text)}
                    className="hover:text-cyan-300"
                    title="Copy response"
                  >
                    <Copy className="h-3 w-3" />
                  </button>
                </div>
              </div>
              <div className="prose prose-invert prose-xs max-w-none">
                <ReactMarkdown>{m.text}</ReactMarkdown>
              </div>
            </div>
          ))}
        </div>
      )}

      {storeMicError && <div className="text-[11px] text-amber-300 px-1">{storeMicError}</div>}

      {/* Controls & Command Input */}
      <form onSubmit={handleSubmit} className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={handleMicToggle}
          disabled={!paired}
          className={`p-2 border transition ${
            !micMuted && micActive
              ? 'border-[#F6B93B] bg-[#FFB300]/20 text-[#F6B93B]'
              : 'border-[#FF2020]/50 bg-slate-950 text-[#FF5252] hover:bg-[#E00028]/15'
          } disabled:opacity-40`}
          title={!micMuted && micActive ? 'Mute microphone' : 'Unmute microphone'}
        >
          {!micMuted && micActive ? <Mic className="h-4 w-4" /> : <MicOff className="h-4 w-4" />}
        </button>

        <select
          value={preferredLanguage}
          onChange={(e) => {
            const val = e.target.value as 'auto' | 'ta' | 'ml' | 'te' | 'kn' | 'hi' | 'tanglish' | 'en';
            setPreferredLanguage(val);
            if (val !== 'auto') {
              const loc: WebVoiceLang =
                val === 'ta' || val === 'tanglish'
                  ? 'ta-IN'
                  : val === 'ml'
                    ? 'ml-IN'
                    : val === 'te'
                      ? 'te-IN'
                      : val === 'kn'
                        ? 'kn-IN'
                        : val === 'hi'
                          ? 'hi-IN'
                          : 'en-IN';
              setVoiceLang(loc);
            }
          }}
          className="bg-slate-950 border border-cyan-500/30 text-[11px] text-cyan-200 px-2 py-2"
          title="Voice Recognition Language"
        >
          <option value="auto">AUTO</option>
          <option value="en">EN</option>
          <option value="ta">தமிழ்</option>
          <option value="tanglish">Tanglish</option>
          <option value="ml">മലയാളം</option>
          <option value="te">తెలుగు</option>
          <option value="kn">ಕನ್ನಡ</option>
          <option value="hi">हिन्दी</option>
        </select>

        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          disabled={!paired}
          placeholder={
            paired
              ? 'Issue command to BABLOO (e.g. "Remember my workspace is BABLOO" or "Open WhatsApp")...'
              : 'Pair this Web HUD in Devices or the Pairing banner to issue commands...'
          }
          className="flex-1 min-w-[200px] bg-slate-950/90 border border-cyan-500/30 px-3 py-2 text-xs text-slate-100 placeholder:text-slate-500 focus:outline-none focus:border-cyan-400 disabled:opacity-50"
        />

        <label className="flex items-center gap-1 text-[11px] text-slate-400 cursor-pointer">
          <input
            type="checkbox"
            checked={useStream}
            onChange={(e) => setUseStream(e.target.checked)}
            className="accent-cyan-400"
          />
          Stream
        </label>

        {streaming ? (
          <button
            type="button"
            onClick={stopGeneration}
            className="px-3 py-2 border border-amber-400/60 bg-amber-500/15 text-amber-300 text-xs flex items-center gap-1"
          >
            <Square className="h-3.5 w-3.5" /> Stop
          </button>
        ) : (
          <button
            type="submit"
            disabled={!paired || !input.trim()}
            className="px-3.5 py-2 border border-cyan-400/60 bg-cyan-500/20 text-cyan-200 text-xs flex items-center gap-1.5 hover:bg-cyan-500/30 disabled:opacity-40"
          >
            <Send className="h-3.5 w-3.5" /> Execute
          </button>
        )}

        {ttsPlaybackState === 'playing' && (
          <button
            type="button"
            onClick={pauseSpeaking}
            className="p-2 border border-cyan-500/40 text-cyan-300 hover:bg-cyan-500/10"
            title="Pause Voice"
          >
            <Pause className="h-4 w-4" />
          </button>
        )}
        {ttsPlaybackState === 'paused' && (
          <button
            type="button"
            onClick={resumeSpeaking}
            className="p-2 border border-emerald-400/50 text-emerald-300 hover:bg-emerald-500/10"
            title="Resume Voice"
          >
            <Play className="h-4 w-4" />
          </button>
        )}
        <button
          type="button"
          onClick={stopSpeaking}
          className="p-2 border border-slate-700 text-slate-400 hover:text-cyan-300"
          title="Stop Speaking"
        >
          <VolumeX className="h-4 w-4" />
        </button>

        <div className="text-[10px] tracking-wider text-slate-400 ml-auto">
          STATE: <span className="text-cyan-300 uppercase">{aiState}</span> ·{' '}
          {wsConnected ? 'WS' : backendOnline ? 'HTTP' : 'OFFLINE'}
        </div>
      </form>
    </footer>
  );
};
