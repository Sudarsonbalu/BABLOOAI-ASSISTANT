import React, { useEffect, useRef, useState } from 'react';
import { MessageSquare, Mic, MicOff, Send, Square, X } from 'lucide-react';
import { useBablooWebStore } from '../../stores/useBablooWebStore';
import { geminiLiveClient } from '../../services/voice/geminiLiveClient';
import { GoldenParticleCore } from './GoldenParticleCore';

export const CentralAICoreStage: React.FC = () => {
  const {
    aiState,
    voiceStage,
    interimTranscript,
    paired,
    backendOnline,
    micActive,
    micMuted,
    micError,
    streaming,
    reducedMotion,
    liveError,
    messages,
    lastError,
    sendCommand,
    toggleMicrophone,
    stopSpeaking,
  } = useBablooWebStore();

  const waveCanvasRef = useRef<HTMLCanvasElement>(null);
  const aiStateRef = useRef(aiState);
  const micMutedRef = useRef(micMuted);
  const micActiveRef = useRef(micActive);

  useEffect(() => {
    aiStateRef.current = aiState;
    micMutedRef.current = micMuted;
    micActiveRef.current = micActive;
  }, [aiState, micMuted, micActive]);

  const [input, setInput] = useState('');
  const [showTextInput, setShowTextInput] = useState(true);
  const [showConversation, setShowConversation] = useState(false);

  // Smooth Canvas audio waveform matching the reference
  useEffect(() => {
    const wc = waveCanvasRef.current;
    if (!wc) return;
    const wx = wc.getContext('2d');
    if (!wx) return;

    let W = 0;
    let H = 0;
    let D = 1;
    let amp = 0.38;

    const resize = () => {
      const rect = wc.parentElement?.getBoundingClientRect();
      W = rect?.width || window.innerWidth;
      H = rect?.height || window.innerHeight;
      D = Math.min(window.devicePixelRatio || 1, 2);
      wc.width = Math.max(1, Math.floor(W * D));
      wc.height = Math.max(1, Math.floor(H * D));
    };

    resize();
    window.addEventListener('resize', resize);

    let raf = 0;
    const t0 = performance.now();
    let prev = t0;
    let colorMix = !micMutedRef.current && micActiveRef.current ? 1 : 0;
    // 0 = Red (#FF2020 / #FF5252), 1 = Rich JARVIS Gold (#F6B93B / #FFB300)
    const M = (redVal: number, goldVal: number) => (redVal + (goldVal - redVal) * colorMix) | 0;

    const drawWave = (now: number) => {
      const dt = Math.min(0.05, (now - prev) / 1000);
      prev = now;
      const t = (now - t0) / 1000;
      const st = aiStateRef.current;
      const isUnmuted = !micMutedRef.current && micActiveRef.current;
      const isSpeakingOut = st === 'speaking';

      colorMix += ((isUnmuted ? 1 : 0) - colorMix) * (1 - Math.exp(-dt * 7));

      let targetAmp = 0;
      if (isUnmuted) {
        const realLevel = geminiLiveClient.getInputLevel();
        // Dynamic reaction to real AnalyserNode mic volume; subtle idle wave when silent
        targetAmp = realLevel > 0.04 ? 0.38 + realLevel * 1.25 : 0.24;
      } else if (isSpeakingOut) {
        targetAmp = 0.85;
      } else {
        targetAmp = 0;
      }
      amp += (targetAmp - amp) * 0.16;

      const active = isUnmuted || isSpeakingOut;

      wx.setTransform(D, 0, 0, D, 0, 0);
      wx.clearRect(0, 0, W, H);

      const x0 = W * 0.16;
      const x1 = W * 0.84;
      const y = H * (W < 820 ? 0.66 : 0.76);
      const n = Math.max(1, Math.floor((x1 - x0) / 4));
      const mh = H * 0.085;

      wx.lineCap = 'round';
      wx.lineWidth = 1.8;

      // Muted & not speaking -> stop waveform animation completely (red resting baseline)
      if (!active && amp < 0.02) {
        wx.strokeStyle = `rgba(${M(255, 246)},${M(32, 185)},${M(32, 59)},0.42)`;
        wx.beginPath();
        wx.moveTo(x0, y);
        wx.lineTo(x1, y);
        wx.stroke();
        raf = requestAnimationFrame(drawWave);
        return;
      }

      for (let i = 0; i < n; i++) {
        const u = i / Math.max(1, n - 1);
        const env =
          (0.2 +
            0.8 *
              Math.abs(
                Math.sin(u * Math.PI * 5 + t * 1.4) * Math.sin(u * Math.PI * 2.3 - t * 0.8)
              )) *
          Math.pow(Math.sin(u * Math.PI), 0.6);
        const nz = 0.5 + 0.5 * Math.abs(Math.sin(i * 12.9898 + t * 7));
        const h = mh * amp * env * nz + 1;
        const x = x0 + i * 4;
        wx.strokeStyle = `rgba(${M(224 + env * 31, 255)},${M(env * 82, 155 + env * 40)},${M(
          23 + env * 29,
          20 + env * 45
        )},${0.35 + 0.65 * env})`;
        wx.beginPath();
        wx.moveTo(x, y - h);
        wx.lineTo(x, y + h);
        wx.stroke();
      }
      raf = requestAnimationFrame(drawWave);
    };

    raf = requestAnimationFrame(drawWave);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener('resize', resize);
    };
  }, []);

  const handleMicClick = () => {
    void toggleMicrophone();
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = input.trim();
    if (!trimmed) return;
    setInput('');
    await sendCommand(trimmed, false);
  };

  const handleStopSpeaking = () => {
    stopSpeaking();
  };

  const latestReply = [...messages].reverse().find((m) => m.role === 'babloo');
  const isUnmuted = !micMuted && micActive;
  const hudGlow = isUnmuted
    ? '0 0 8px rgba(255,155,20,0.52)'
    : '0 0 8px rgba(255,32,32,0.52)';

  return (
    <div
      className="relative h-full w-full overflow-hidden select-none font-rajdhani transition-all duration-500"
      style={{
        background: isUnmuted
          ? 'radial-gradient(ellipse 34% 44% at 50% 47%, rgba(255,150,20,0.14), transparent 72%), #050608'
          : 'radial-gradient(ellipse 34% 44% at 50% 47%, rgba(224,0,40,0.16), transparent 72%), #050608',
      }}
    >
      {/* Subtle blurred room-depth shapes behind HUD */}
      <i
        className={`pointer-events-none absolute left-[1%] top-[36%] w-[5%] h-[20%] rounded-2xl blur-[18px] transition-colors duration-500 ${
          isUnmuted ? 'bg-[#C9972E]/35' : 'bg-[#7D0017]/50'
        }`}
      />
      <i
        className={`pointer-events-none absolute left-[7%] top-[34%] w-[8%] h-[24%] rounded-2xl blur-[18px] transition-colors duration-500 ${
          isUnmuted ? 'bg-[#FFC94A]/20' : 'bg-[#E00028]/30'
        }`}
      />
      <i
        className={`pointer-events-none absolute left-[15%] top-[30%] w-[6%] h-[26%] rounded-2xl blur-[18px] transition-colors duration-500 ${
          isUnmuted ? 'bg-[#C9972E]/25' : 'bg-[#7D0017]/40'
        }`}
      />
      <i
        className={`pointer-events-none absolute left-[82%] top-[34%] w-[14%] h-[14%] rounded-2xl blur-[18px] transition-colors duration-500 ${
          isUnmuted ? 'bg-[#C9972E]/25' : 'bg-[#7D0017]/40'
        }`}
      />

      {/* 3D Fibonacci Holographic Sphere & Rotating Concentric SVG Rings */}
      <GoldenParticleCore
        aiState={aiState}
        micMuted={micMuted}
        micActive={micActive}
        reducedMotion={reducedMotion}
      />

      {/* Full-Width Live Audio Waveform Canvas */}
      <canvas ref={waveCanvasRef} className="pointer-events-none absolute inset-0 h-full w-full" />

      {/* Top-Left Minimal Orbitron Branding */}
      <div
        className={`pointer-events-none absolute left-[5%] top-[4.5%] font-orbitron text-[clamp(16px,2vw,28px)] tracking-[0.16em] transition-colors duration-500 ${
          isUnmuted ? 'text-[#FFE9A6]' : 'text-[#FF5252]'
        }`}
        style={{ textShadow: hudGlow }}
      >
        B.A.B.L.O.O.
      </div>

      {/* Minimal Real-Time State Indicator */}
      <div className="absolute right-[5%] top-[4.5%] z-20 flex items-center gap-2">
        <span
          className={`px-3 py-1 rounded-full border text-[11px] uppercase tracking-[0.18em] font-semibold backdrop-blur-md transition-colors duration-300 ${
            aiState === 'error'
              ? 'border-[#FF2020]/60 bg-[#180206]/85 text-[#FF5252]'
              : isUnmuted || aiState === 'speaking' || aiState === 'executing' || aiState === 'thinking'
                ? 'border-[#F6B93B]/60 bg-[#140e02]/85 text-[#FFD580]'
                : 'border-white/15 bg-[#050608]/75 text-slate-300'
          }`}
        >
          {aiState === 'listening' || voiceStage === 'listening'
            ? 'Listening'
            : aiState === 'thinking' || voiceStage === 'thinking' || voiceStage === 'transcribing' || voiceStage === 'detecting_language'
              ? 'Thinking'
              : aiState === 'speaking' || streaming
                ? 'Responding'
                : aiState === 'executing'
                  ? 'Executing'
                  : aiState === 'error'
                    ? 'Error'
                    : backendOnline
                      ? 'Ready'
                      : 'Offline'}
        </span>

        {messages.length > 0 && (
          <button
            type="button"
            onClick={() => setShowConversation((v) => !v)}
            className="px-2.5 py-1 rounded-full border border-white/15 bg-[#050608]/80 text-[11px] text-slate-200 hover:border-[#F6B93B]/50 flex items-center gap-1.5"
          >
            <MessageSquare className="h-3 w-3 text-[#F6B93B]" />
            <span>Chat ({messages.length})</span>
          </button>
        )}
      </div>

      {/* Live Caption / Interim Transcript / AI Response */}
      {(interimTranscript || latestReply || micError || liveError || lastError) && (
        <div
          aria-live="polite"
          className={`absolute left-1/2 -translate-x-1/2 bottom-[20%] z-20 max-w-[78%] text-center text-sm sm:text-base px-4 py-1.5 rounded-full bg-[#050608]/85 border backdrop-blur-sm truncate transition-colors duration-500 ${
            isUnmuted
              ? 'border-[#F6B93B]/45 text-[#FFD580]'
              : 'border-[#FF2020]/50 text-[#FF5252]'
          }`}
        >
          {micError || liveError || lastError ? (
            <span className="text-[#FF5252]">{micError || liveError || lastError}</span>
          ) : interimTranscript ? (
            <span className="opacity-90">🎙 {interimTranscript}</span>
          ) : (
            <span>{latestReply?.text}</span>
          )}
        </div>
      )}

      {showConversation && messages.length > 0 && (
        <div className="absolute right-4 top-16 z-30 w-96 max-w-[92vw] max-h-[58vh] flex flex-col rounded-xl border border-white/15 bg-[#050608]/95 p-3 text-xs text-slate-200 shadow-2xl backdrop-blur-md">
          <div className="flex items-center justify-between border-b border-white/10 pb-2 mb-2">
            <span className="font-semibold tracking-wide text-[#F6B93B]">Conversation</span>
            <button
              type="button"
              onClick={() => setShowConversation(false)}
              className="text-slate-400 hover:text-white"
              aria-label="Close conversation"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
          <div className="flex-1 overflow-y-auto space-y-2 pr-1">
            {messages.slice(-14).map((m) => (
              <div
                key={m.id}
                className={`rounded-lg px-2.5 py-1.5 ${
                  m.role === 'user'
                    ? 'bg-white/5 border border-white/10 text-slate-100 ml-6'
                    : 'bg-[#F6B93B]/10 border border-[#F6B93B]/25 text-[#FFE9A6] mr-6'
                }`}
              >
                <div className="text-[10px] uppercase tracking-wider opacity-65 mb-0.5">
                  {m.role === 'user' ? 'You' : 'BABLOO'}
                </div>
                <div className="whitespace-pre-wrap leading-relaxed">{m.text || '...'}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Bottom Center Circular Mic (Gold Unmuted / Red Muted) */}
      <button
        type="button"
        onClick={handleMicClick}
        title={isUnmuted ? 'Mute microphone' : 'Unmute microphone'}
        aria-label={isUnmuted ? 'Mute microphone' : 'Unmute microphone'}
        aria-pressed={isUnmuted}
        className={`absolute left-1/2 bottom-[3%] -translate-x-1/2 z-20 h-16 w-16 sm:h-[76px] sm:w-[76px] rounded-full border-2 grid place-items-center cursor-pointer transition-all duration-500 hover:scale-105 focus-visible:outline-2 focus-visible:outline-[#F6B93B] focus-visible:outline-offset-4 ${
          isUnmuted ? 'animate-pulse' : ''
        }`}
        style={{
          borderColor: isUnmuted ? '#F6B93B' : '#FF2020',
          background: isUnmuted
            ? 'radial-gradient(circle, rgba(201,120,18,0.34), #0d0802 72%)'
            : 'radial-gradient(circle, #7D0017, #0d0305 72%)',
          boxShadow: isUnmuted
            ? '0 0 38px rgba(255,160,25,0.75), inset 0 0 22px rgba(246,185,59,0.45)'
            : '0 0 28px rgba(255,32,32,0.58), inset 0 0 18px rgba(224,0,40,0.38)',
        }}
      >
        <span
          className="pointer-events-none absolute -inset-[7px] rounded-full border transition-colors duration-500"
          style={{ borderColor: isUnmuted ? 'rgba(246,185,59,0.5)' : 'rgba(255,32,32,0.5)' }}
        />
        {isUnmuted ? (
          <Mic className="h-6 w-6 text-[#F6B93B] transition-colors duration-500" />
        ) : (
          <MicOff className="h-6 w-6 text-[#FF5252] transition-colors duration-500" />
        )}
      </button>

      <div className="absolute left-[calc(50%+52px)] bottom-[calc(3%+22px)] z-20 flex items-center gap-2.5">
        <button
          type="button"
          onClick={() => setShowTextInput((v) => !v)}
          className="text-sm sm:text-base tracking-[0.03em] font-medium transition flex items-center gap-2"
        >
          <span
            className={`px-2 py-0.5 rounded text-[10px] uppercase tracking-wider border transition-colors duration-500 ${
              isUnmuted
                ? 'border-[#F6B93B]/65 bg-[#FFB300]/15 text-[#FFD580]'
                : 'border-[#FF2020]/70 bg-[#E00028]/20 text-[#FF5252]'
            }`}
          >
            {isUnmuted ? 'MIC ON' : 'MUTED'}
          </span>
          <span
            className={`transition-colors duration-500 ${
              isUnmuted ? 'text-[#FFD580]/85 hover:text-[#F6B93B]' : 'text-[#FF5252]/85 hover:text-[#FF2020]'
            }`}
          >
            {isUnmuted ? 'Tap to mute' : 'Tap to speak'}
          </span>
        </button>

        {(aiState === 'speaking' || streaming) && (
          <button
            type="button"
            onClick={handleStopSpeaking}
            title="Stop speaking"
            aria-label="Stop speaking"
            className="h-7 w-7 rounded-full border border-[#FF2020]/70 bg-[#E00028]/20 text-[#FF5252] grid place-items-center hover:bg-[#E00028]/35"
          >
            <Square className="h-3 w-3 fill-current" />
          </button>
        )}
      </div>

      {showTextInput && (
        <form
          onSubmit={handleSubmit}
          className={`absolute left-1/2 -translate-x-1/2 bottom-[14%] z-30 flex items-center gap-2 rounded-full border bg-[#050608]/90 px-4 py-1.5 backdrop-blur-md transition-colors duration-500 ${
            isUnmuted ? 'border-[#FFD700]/45' : 'border-[#FF2020]/50'
          }`}
        >
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask BABLOO anything or give a command..."
            disabled={!backendOnline && !paired}
            className={`w-64 sm:w-80 bg-transparent text-xs focus:outline-none ${
              isUnmuted
                ? 'text-[#FFE9A6] placeholder:text-[#FFE9A6]/45'
                : 'text-[#FF5252] placeholder:text-[#FF5252]/45'
            }`}
          />
          <button
            type="submit"
            disabled={(!backendOnline && !paired) || !input.trim()}
            className={`p-1 disabled:opacity-35 ${
              isUnmuted ? 'text-[#FFD700] hover:text-[#FFE9A6]' : 'text-[#FF2020] hover:text-[#FF5252]'
            }`}
          >
            <Send className="h-3.5 w-3.5" />
          </button>
        </form>
      )}
    </div>
  );
};
