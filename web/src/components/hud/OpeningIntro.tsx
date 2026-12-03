import React, { useEffect } from 'react';
import { motion } from 'framer-motion';

interface OpeningIntroProps {
  onComplete: () => void;
}

export const OpeningIntro: React.FC<OpeningIntroProps> = ({ onComplete }) => {
  useEffect(() => {
    const timer = setTimeout(onComplete, 2200);
    return () => clearTimeout(timer);
  }, [onComplete]);

  return (
    <div className="fixed inset-0 z-50 flex flex-col items-center justify-center bg-[#02050a] scanline-bg">
      <motion.div
        initial={{ opacity: 0, scale: 0.85 }}
        animate={{ opacity: 1, scale: 1 }}
        transition={{ duration: 0.7 }}
        className="relative flex flex-col items-center"
      >
        <div className="h-28 w-28 rounded-full border border-cyan-400/60 flex items-center justify-center hud-border-glow">
          <div className="h-20 w-20 rounded-full border border-sky-400/40 animate-spin" />
          <span className="absolute text-cyan-300 font-bold tracking-[0.35em] text-sm">OS</span>
        </div>
        <h1 className="mt-6 text-3xl font-semibold tracking-[0.45em] text-cyan-300">BABLOO</h1>
        <p className="mt-2 text-xs tracking-[0.28em] text-slate-400 uppercase">
          Just A Really Versatile Intelligent System
        </p>
        <motion.div
          initial={{ width: 0 }}
          animate={{ width: 220 }}
          transition={{ duration: 1.6, ease: 'easeInOut' }}
          className="mt-6 h-[2px] bg-gradient-to-r from-transparent via-cyan-400 to-transparent"
        />
      </motion.div>

      <button
        onClick={onComplete}
        className="mt-10 border border-cyan-500/40 px-4 py-1.5 text-[11px] tracking-[0.2em] text-cyan-300 hover:bg-cyan-500/10 transition"
      >
        SKIP INTRO
      </button>
    </div>
  );
};
