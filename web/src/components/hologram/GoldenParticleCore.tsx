import React, { useEffect, useMemo, useRef } from 'react';
import { geminiLiveClient } from '../../services/voice/geminiLiveClient';
import type { AIState } from '../../types/babloo';

interface CoreProps {
  aiState: AIState;
  micMuted: boolean;
  micActive: boolean;
  reducedMotion: boolean;
}

interface SphereParticle {
  x: number;
  y: number;
  z: number;
  s: number;
  b: number;
}

interface GreatCircle {
  a: [number, number, number];
  b: [number, number, number];
  o: number;
}

function buildSvgRingsMarkup(): string {
  const pt = (r: number, a: number): [number, number] => [
    500 + r * Math.cos((a * Math.PI) / 180),
    500 + r * Math.sin((a * Math.PI) / 180),
  ];
  const arc = (r: number, a0: number, a1: number, w: number, o: number, d = '') => {
    const s = pt(r, a0);
    const e = pt(r, a1);
    const large = (a1 - a0) % 360 > 180 ? 1 : 0;
    return `<path d="M${s[0]} ${s[1]}A${r} ${r} 0 ${large} 1 ${e[0]} ${e[1]}" stroke-width="${w}" opacity="${o}" ${d ? `stroke-dasharray="${d}"` : ''
      }/>`;
  };
  const ring = (r: number, w: number, o: number, d = '') =>
    `<circle cx="500" cy="500" r="${r}" stroke-width="${w}" opacity="${o}" ${d ? `stroke-dasharray="${d}"` : ''
    }/>`;

  let ticks = '';
  for (let i = 0; i < 120; i++) {
    const a = i * 3;
    const l = i % 5 ? 6 : 13;
    const p = pt(476, a);
    const q = pt(476 - l, a);
    ticks += `<line x1="${p[0]}" y1="${p[1]}" x2="${q[0]}" y2="${q[1]}" stroke-width="1" opacity=".38"/>`;
  }

  return (
    `<g class="jarvis-ring-d">${ring(494, 1, 0.3)}${ring(462, 1, 0.2)}${ticks}${arc(440, 155, 205, 5, 0.85)}${arc(440, -28, 28, 5, 0.85)}${arc(440, 60, 75, 2, 0.6)}${arc(440, 255, 270, 2, 0.6)}</g>` +
    `<g class="jarvis-ring-a">${ring(405, 1, 0.35, '1 6')}${arc(405, 10, 70, 2, 0.7)}${arc(
      405,
      190,
      250,
      2,
      0.7
    )}</g>` +
    `<g class="jarvis-ring-b">${ring(345, 1, 0.3)}${arc(345, 200, 330, 3, 0.75)}${arc(
      345,
      40,
      70,
      3,
      0.75
    )}${ring(330, 1, 0.2, '3 9')}</g>` +
    `<g class="jarvis-ring-c">${arc(292, 15, 165, 11, 0.9)}${arc(292, 200, 225, 11, 0.9)}${arc(
      262,
      0,
      300,
      2,
      0.55,
      '4 10'
    )}</g>` +
    ring(228, 1.6, 0.85) +
    ring(196, 1, 0.5) +
    ring(150, 1, 0.35, '2 5') +
    ring(104, 1.6, 0.8) +
    ring(70, 2.5, 0.9)
  );
}

export const GoldenParticleCore: React.FC<CoreProps> = ({
  aiState,
  micMuted,
  micActive,
  reducedMotion,
}) => {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const ringsRef = useRef<SVGSVGElement>(null);
  const aiStateRef = useRef<AIState>(aiState);
  const micMutedRef = useRef<boolean>(micMuted);
  const micActiveRef = useRef<boolean>(micActive);

  useEffect(() => {
    aiStateRef.current = aiState;
    micMutedRef.current = micMuted;
    micActiveRef.current = micActive;
  }, [aiState, micMuted, micActive]);

  const ringsMarkup = useMemo(() => buildSvgRingsMarkup(), []);

  useEffect(() => {
    const canvas = canvasRef.current;
    const rings = ringsRef.current;
    if (!canvas || !rings) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    // Deterministic seeded PRNG for reproducible Fibonacci sphere & great circles
    let seed = 4219;
    const rand = () => {
      seed = (seed * 1664525 + 1013904223) % 4294967296;
      return seed / 4294967296;
    };

    const count = reducedMotion ? 900 : 2600;
    const ga = Math.PI * (3 - Math.sqrt(5));
    const particles: SphereParticle[] = [];
    for (let i = 0; i < count; i++) {
      const y = 1 - (2 * (i + 0.5)) / count;
      const r = Math.sqrt(1 - y * y);
      const th = ga * i;
      particles.push({
        x: Math.cos(th) * r,
        y,
        z: Math.sin(th) * r,
        s: rand() * 1.7 + 0.5,
        b: rand(),
      });
    }

    const circles: GreatCircle[] = [];
    for (let i = 0; i < 16; i++) {
      let a: [number, number, number] = [rand() - 0.5, rand() - 0.5, rand() - 0.5];
      let m = Math.hypot(...a);
      a = [a[0] / m, a[1] / m, a[2] / m];
      let b: [number, number, number] = [rand() - 0.5, rand() - 0.5, rand() - 0.5];
      const dot = a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
      b = [b[0] - dot * a[0], b[1] - dot * a[1], b[2] - dot * a[2]];
      m = Math.hypot(...b);
      b = [b[0] / m, b[1] / m, b[2] / m];
      circles.push({ a, b, o: 0.1 + rand() * 0.22 });
    }

    let W = 0;
    let H = 0;
    let D = 1;
    let CX = 0;
    let CY = 0;
    let R = 0;

    const resize = () => {
      const rect = canvas.parentElement?.getBoundingClientRect();
      W = rect?.width || window.innerWidth;
      H = rect?.height || window.innerHeight;
      D = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.max(1, Math.floor(W * D));
      canvas.height = Math.max(1, Math.floor(H * D));

      CX = W / 2;
      CY = H * (W < 820 ? 0.42 : 0.46);
      R = W < 820 ? W * 0.34 : Math.min(H * 0.38, W * 0.24);

      const ringSize = W < 820 ? W * 1.15 : Math.min(H * 1.18, W * 0.72);
      rings.style.width = `${ringSize}px`;
      rings.style.height = `${ringSize}px`;
      rings.style.left = `${CX}px`;
      rings.style.top = `${CY}px`;
    };

    resize();
    window.addEventListener('resize', resize);

    const proj = (
      x: number,
      y: number,
      z: number,
      ca: number,
      sa: number,
      ct: number,
      st: number
    ): [number, number, number, number] => {
      const X = x * ca + z * sa;
      let Z = -x * sa + z * ca;
      const Y = y * ct - Z * st;
      Z = y * st + Z * ct;
      const f = 1.25 / (1.6 - Z * 0.35);
      return [CX + X * R * f, CY + Y * R * f, Z, X];
    };

    let rafId = 0;
    const t0 = performance.now();
    let angle = 0;
    let prev = t0;
    let mix = !micMutedRef.current && micActiveRef.current ? 1 : 0;
    let audioLevel = 0;

    // 0 = Full Red Mode (#FF2020, #E00028, #FF5252, #7D0017)
    // 1 = Golden Mode   (#FFD700, #FFC94A, #FFE9A6, #C9972E)
    const M = (redVal: number, goldVal: number) => (redVal + (goldVal - redVal) * mix) | 0;

    const draw = (now: number) => {
      const dt = Math.min(0.05, (now - prev) / 1000);
      prev = now;
      const t = (now - t0) / 1000;
      const state = aiStateRef.current;
      const isUnmuted = !micMutedRef.current && micActiveRef.current;

      // Smooth ~450-550ms transition between Red (0) and Gold (1)
      const targetMix = isUnmuted ? 1 : 0;
      mix += (targetMix - mix) * (1 - Math.exp(-dt * 7));

      // Real microphone audio reactivity when unmuted; zeroed when muted
      const rawLevel = isUnmuted ? geminiLiveClient.getInputLevel() : 0;
      audioLevel += (rawLevel - audioLevel) * (1 - Math.exp(-dt * 14));

      const baseSpeed =
        state === 'thinking'
          ? 0.68
          : state === 'speaking'
            ? 0.42
            : isUnmuted
              ? 0.34 + audioLevel * 0.45
              : 0.22;
      angle += dt * (reducedMotion ? 0.06 : baseSpeed);

      ctx.setTransform(D, 0, 0, D, 0, 0);
      ctx.clearRect(0, 0, W, H);
      ctx.globalCompositeOperation = 'lighter';

      const g = ctx.createRadialGradient(CX, CY, 0, CX, CY, R);
      g.addColorStop(0, `rgba(${M(255, 255)},${M(32, 165)},${M(32, 20)},${0.55 + audioLevel * 0.18})`);
      g.addColorStop(0.24, `rgba(${M(224, 240)},${M(0, 125)},${M(40, 10)},0.24)`);
      g.addColorStop(1, `rgba(${M(125, 190)},${M(0, 95)},${M(23, 0)},0)`);
      ctx.fillStyle = g;
      ctx.fillRect(CX - R, CY - R, 2 * R, 2 * R);

      const ca = Math.cos(angle);
      const sa = Math.sin(angle);
      const ct = Math.cos(0.38);
      const st = Math.sin(0.38);

      ctx.lineWidth = 0.8;
      for (const c of circles) {
        ctx.strokeStyle = `rgba(${M(255, 246)},${M(82, 165)},${M(82, 35)},${Math.min(
          0.95,
          c.o + audioLevel * 0.25
        )})`;
        ctx.beginPath();
        for (let k = 0; k <= 80; k++) {
          const u = (k / 80) * 6.2832;
          const cu = Math.cos(u);
          const su = Math.sin(u);
          const p = proj(
            c.a[0] * cu + c.b[0] * su,
            c.a[1] * cu + c.b[1] * su,
            c.a[2] * cu + c.b[2] * su,
            ca,
            sa,
            ct,
            st
          );
          if (k) ctx.lineTo(p[0], p[1]);
          else ctx.moveTo(p[0], p[1]);
        }
        ctx.stroke();
      }

      const radialPulse =
        state === 'speaking'
          ? 1 + Math.sin(t * 14) * 0.045 + audioLevel * 0.08
          : isUnmuted
            ? 1 + audioLevel * 0.11 + Math.sin(t * 4) * 0.015
            : 1;

      for (const p of particles) {
        const q = proj(
          p.x * radialPulse,
          p.y * radialPulse,
          p.z * radialPulse,
          ca,
          sa,
          ct,
          st
        );
        const side = (1 - q[3]) / 2;
        const a = Math.min(
          1,
          (0.2 + 0.85 * side * side) *
            (0.2 + 0.8 * p.b * p.b) *
            (q[2] > 0 ? 1 : 0.5) *
            (1.6 + audioLevel * 0.65)
        );
        ctx.fillStyle = `rgba(${M(224 + p.b * 31, 215 + p.b * 40)},${M(
          p.b * 82,
          120 + p.b * 68
        )},${M(23 + p.b * 29, 15 + p.b * 45)},${a})`;
        ctx.fillRect(q[0], q[1], p.s, p.s);
      }

      const pulseMult =
        state === 'speaking'
          ? 0.95 + Math.abs(Math.sin(t * 11)) * 0.35 + audioLevel * 0.3
          : isUnmuted
            ? 0.9 + audioLevel * 0.45 + Math.sin(t * 5) * 0.1
            : 0.85 + 0.12 * Math.sin(t * 2.2);
      const e = ctx.createRadialGradient(CX, CY, 0, CX, CY, R * 0.22 * pulseMult);
      e.addColorStop(
        0,
        `rgba(${M(255, 255)},${M(82, 210)},${M(82, 115)},${Math.min(1, 0.9 * pulseMult)})`
      );
      e.addColorStop(0.35, `rgba(${M(255, 255)},${M(32, 155)},${M(32, 20)},0.58)`);
      e.addColorStop(1, `rgba(${M(125, 200)},${M(0, 100)},${M(23, 0)},0)`);
      ctx.fillStyle = e;
      ctx.fillRect(CX - R * 0.25, CY - R * 0.25, R * 0.5, R * 0.5);
      ctx.globalCompositeOperation = 'source-over';

      rafId = requestAnimationFrame(draw);
    };

    rafId = requestAnimationFrame(draw);
    return () => {
      cancelAnimationFrame(rafId);
      window.removeEventListener('resize', resize);
    };
  }, [reducedMotion]);

  const isUnmuted = !micMuted && micActive;
  const isVoiceActive = isUnmuted || aiState === 'speaking';

  return (
    <div className={`absolute inset-0 pointer-events-none ${isVoiceActive ? 'jarvis-active' : ''}`}>
      <canvas ref={canvasRef} className="absolute inset-0 h-full w-full" />
      <svg
        ref={ringsRef}
        viewBox="0 0 1000 1000"
        aria-hidden="true"
        className="absolute -translate-x-1/2 -translate-y-1/2 fill-none pointer-events-none transition-all duration-500"
        style={{
          stroke: isUnmuted ? '#F6B93B' : '#FF2020',
          filter: isUnmuted
            ? 'drop-shadow(0 0 6px rgba(255,155,20,0.72))'
            : 'drop-shadow(0 0 6px rgba(255,32,32,0.72))',
        }}
        dangerouslySetInnerHTML={{ __html: ringsMarkup }}
      />
    </div>
  );
};
