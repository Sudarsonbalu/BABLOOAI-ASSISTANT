import React from 'react';
import { Maximize2 } from 'lucide-react';
import { webVoice } from '../services/voice/webVoice';
import { useBablooWebStore } from '../stores/useBablooWebStore';

export const SettingsPage: React.FC = () => {
  const {
    reducedEffects,
    reducedMotion,
    soundEffects,
    preferredLanguage,
    ttsRate,
    selectedVoiceUri,
    setReducedEffects,
    setReducedMotion,
    setSoundEffects,
    setPreferredLanguage,
    setTtsRate,
    setSelectedVoiceUri,
  } = useBablooWebStore();

  const voices = webVoice.getAvailableVoices();
  const hasTamil = webVoice.hasLocalVoiceFor('ta-IN');

  const toggleFullscreen = () => {
    if (!document.fullscreenElement) {
      document.documentElement.requestFullscreen?.();
    } else {
      document.exitFullscreen?.();
    }
  };

  return (
    <div className="p-5 space-y-4 overflow-y-auto h-full">
      <div className="border-b border-cyan-500/20 pb-3">
        <h2 className="text-sm font-semibold tracking-[0.25em] text-cyan-300">HUD & LANGUAGE SETTINGS</h2>
      </div>

      {/* Language & Voice Settings */}
      <div className="hud-panel p-4 space-y-3 text-xs">
        <div className="text-cyan-300 font-semibold tracking-wider">LANGUAGE & VOICE</div>
        <div className="flex items-center justify-between">
          <span>Response Language Mode</span>
          <select
            value={preferredLanguage}
            onChange={(e) =>
              setPreferredLanguage(
                e.target.value as 'auto' | 'ta' | 'ml' | 'te' | 'kn' | 'hi' | 'tanglish' | 'en'
              )
            }
            className="bg-slate-950 border border-cyan-500/30 px-2.5 py-1 text-cyan-200"
          >
            <option value="auto">Auto Detect</option>
            <option value="ta">தமிழ் (ta-IN)</option>
            <option value="ml">മലയാളം (ml-IN)</option>
            <option value="te">తెలుగు (te-IN)</option>
            <option value="kn">ಕನ್ನಡ (kn-IN)</option>
            <option value="hi">हिन्दी (hi-IN)</option>
            <option value="tanglish">Tanglish</option>
            <option value="en">English (en-IN)</option>
          </select>
        </div>

        <div className="flex items-center justify-between">
          <span>TTS Speaking Speed ({ttsRate.toFixed(2)}x)</span>
          <input
            type="range"
            min={0.7}
            max={1.4}
            step={0.05}
            value={ttsRate}
            onChange={(e) => setTtsRate(Number(e.target.value))}
            className="accent-cyan-400 w-36"
          />
        </div>

        <div className="flex items-center justify-between gap-2">
          <span>Installed TTS Voice</span>
          <select
            value={selectedVoiceUri || ''}
            onChange={(e) => setSelectedVoiceUri(e.target.value || null)}
            className="bg-slate-950 border border-cyan-500/30 px-2 py-1 text-cyan-200 max-w-[220px]"
          >
            <option value="">System Default</option>
            {voices.map((v) => (
              <option key={v.voiceURI} value={v.voiceURI}>
                {v.name} ({v.lang})
              </option>
            ))}
          </select>
        </div>

        {!hasTamil && (
          <div className="text-[11px] text-amber-300 border border-amber-500/30 bg-amber-500/10 p-2">
            Tamil TTS voice (ta-IN) is not installed on this Windows host. BABLOO will display Tamil
            text instead of silently falling back to an English voice.
          </div>
        )}
      </div>

      {/* Visual & Performance Settings */}
      <div className="hud-panel p-4 space-y-3 text-xs">
        <label className="flex items-center justify-between cursor-pointer">
          <span>Reduced 3D Effects (4 GB VRAM Optimization)</span>
          <input
            type="checkbox"
            checked={reducedEffects}
            onChange={(e) => setReducedEffects(e.target.checked)}
            className="accent-cyan-400"
          />
        </label>
        <label className="flex items-center justify-between cursor-pointer">
          <span>Reduced Motion</span>
          <input
            type="checkbox"
            checked={reducedMotion}
            onChange={(e) => setReducedMotion(e.target.checked)}
            className="accent-cyan-400"
          />
        </label>
        <label className="flex items-center justify-between cursor-pointer">
          <span>Voice Output (TTS Playback)</span>
          <input
            type="checkbox"
            checked={soundEffects}
            onChange={(e) => setSoundEffects(e.target.checked)}
            className="accent-cyan-400"
          />
        </label>
        <button
          onClick={toggleFullscreen}
          className="px-3 py-1.5 border border-cyan-500/40 text-cyan-200 flex items-center gap-1.5"
        >
          <Maximize2 className="h-3.5 w-3.5" /> Toggle Fullscreen Mode
        </button>
      </div>
    </div>
  );
};
