import React from 'react';
import { Globe } from 'lucide-react';
import { useBablooWebStore } from '../../stores/useBablooWebStore';
import { mapLanguageToLocale } from '../../services/voice/webVoice';

const LANGUAGES: {
  id: 'ta' | 'en' | 'tanglish' | 'ml' | 'te' | 'kn' | 'hi';
  title: string;
  sub: string;
  badge: string;
  ringColor: string;
}[] = [
  { id: 'ta', title: 'Tamil', sub: '(ta-IN)', badge: 'த', ringColor: 'border-amber-400 text-amber-300' },
  { id: 'en', title: 'English', sub: '(en-IN)', badge: 'EN', ringColor: 'border-sky-400 text-sky-200' },
  { id: 'tanglish', title: 'Tanglish', sub: '', badge: 'T', ringColor: 'border-white text-white' },
  { id: 'ml', title: 'Malayalam', sub: '(ml-IN)', badge: 'മ', ringColor: 'border-emerald-400 text-emerald-300' },
  { id: 'te', title: 'Telugu', sub: '(te-IN)', badge: 'తె', ringColor: 'border-orange-400 text-orange-300' },
  { id: 'kn', title: 'Kannada', sub: '(kn-IN)', badge: 'ಕ', ringColor: 'border-cyan-400 text-cyan-200' },
  { id: 'hi', title: 'Hindi', sub: '(hi-IN)', badge: 'हि', ringColor: 'border-rose-400 text-rose-300' },
];

export const LanguageSelectorPanel: React.FC = () => {
  const { preferredLanguage, setPreferredLanguage, setVoiceLang } = useBablooWebStore();

  const handleSelect = (id: 'ta' | 'en' | 'tanglish' | 'ml' | 'te' | 'kn' | 'hi') => {
    setPreferredLanguage(id);
    setVoiceLang(mapLanguageToLocale(id));
  };

  return (
    <div className="sci-frame px-4 py-2.5 flex flex-col gap-2">
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold text-white flex items-center gap-2">
          <Globe className="h-4 w-4 text-cyan-300" /> Select Language
        </span>
        <button
          onClick={() => setPreferredLanguage('auto')}
          className={`text-[10px] px-2 py-0.5 rounded border ${
            preferredLanguage === 'auto'
              ? 'border-cyan-400 bg-cyan-500/20 text-cyan-200'
              : 'border-slate-700 text-slate-400'
          }`}
        >
          Auto
        </button>
      </div>

      <div className="grid grid-cols-3 sm:grid-cols-6 gap-2">
        {LANGUAGES.map((lang) => {
          const active = preferredLanguage === lang.id;
          return (
            <button
              key={lang.id}
              onClick={() => handleSelect(lang.id)}
              className={`rounded-md px-1.5 py-2 border transition flex flex-col items-center text-center gap-1 ${
                active
                  ? 'border-cyan-300 bg-cyan-500/20 shadow-[0_0_14px_rgba(0,212,255,0.3)]'
                  : 'border-cyan-500/25 bg-slate-950/60 hover:border-cyan-400/60'
              }`}
            >
              <span
                className={`h-8 w-8 rounded-full border-2 flex items-center justify-center text-xs font-bold bg-[#051226] ${lang.ringColor}`}
              >
                {lang.badge}
              </span>
              <div className="leading-tight">
                <div className="text-[11px] font-medium text-white">{lang.title}</div>
                {lang.sub ? <div className="text-[9px] text-slate-300">{lang.sub}</div> : null}
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
};
