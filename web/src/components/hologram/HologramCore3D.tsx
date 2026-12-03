import React, { useMemo, useRef } from 'react';
import { Canvas, useFrame } from '@react-three/fiber';
import { OrbitControls } from '@react-three/drei';
import * as THREE from 'three';
import type { AIState } from '../../types/babloo';

interface CoreProps {
  aiState: AIState;
  reducedEffects: boolean;
}

const STATE_COLOR: Record<AIState, string> = {
  idle: '#22d3ee',
  listening: '#00f5d4',
  thinking: '#38bdf8',
  speaking: '#06b6d4',
  executing: '#3b82f6',
  error: '#f59e0b',
};

const HologramMesh: React.FC<CoreProps> = ({ aiState, reducedEffects }) => {
  const outerRing = useRef<THREE.Mesh>(null);
  const midRing = useRef<THREE.Mesh>(null);
  const innerRing = useRef<THREE.Mesh>(null);
  const wireSphere = useRef<THREE.Mesh>(null);
  const coreSphere = useRef<THREE.Mesh>(null);
  const particlesRef = useRef<THREE.Points>(null);

  const particlePositions = useMemo(() => {
    const count = reducedEffects ? 180 : 520;
    const arr = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) {
      const r = 1.9 + Math.random() * 1.6;
      const theta = Math.random() * Math.PI * 2;
      const phi = Math.acos(2 * Math.random() - 1);
      arr[i * 3] = r * Math.sin(phi) * Math.cos(theta);
      arr[i * 3 + 1] = r * Math.sin(phi) * Math.sin(theta);
      arr[i * 3 + 2] = r * Math.cos(phi);
    }
    return arr;
  }, [reducedEffects]);

  const colorHex = STATE_COLOR[aiState];

  useFrame(({ clock }, delta) => {
    const t = clock.getElapsedTime();
    const speed =
      aiState === 'thinking' || aiState === 'executing'
        ? 2.2
        : aiState === 'listening' || aiState === 'speaking'
          ? 1.5
          : 0.45;

    if (outerRing.current) {
      outerRing.current.rotation.z += delta * 0.35 * speed;
      outerRing.current.rotation.x = Math.sin(t * 0.4) * 0.28;
    }
    if (midRing.current) {
      midRing.current.rotation.y -= delta * 0.55 * speed;
      midRing.current.rotation.z = Math.cos(t * 0.5) * 0.4;
    }
    if (innerRing.current) {
      innerRing.current.rotation.x += delta * 0.75 * speed;
    }
    if (wireSphere.current) {
      wireSphere.current.rotation.y += delta * 0.3 * speed;
      const pulse =
        aiState === 'speaking'
          ? 1 + Math.sin(t * 14) * 0.09
          : aiState === 'listening'
            ? 1 + Math.sin(t * 7) * 0.06
            : 1 + Math.sin(t * 2) * 0.02;
      wireSphere.current.scale.setScalar(pulse);
    }
    if (coreSphere.current) {
      const innerPulse =
        aiState === 'speaking'
          ? 1 + Math.abs(Math.sin(t * 12)) * 0.16
          : 1 + Math.sin(t * 2.5) * 0.04;
      coreSphere.current.scale.setScalar(innerPulse);
    }
    if (particlesRef.current) {
      particlesRef.current.rotation.y += delta * 0.08 * speed;
    }
  });

  return (
    <group>
      {/* Central Energy Sphere */}
      <mesh ref={coreSphere}>
        <sphereGeometry args={[0.72, 32, 32]} />
        <meshStandardMaterial
          color={colorHex}
          emissive={colorHex}
          emissiveIntensity={aiState === 'error' ? 1.4 : 1.1}
          roughness={0.2}
          metalness={0.6}
          transparent
          opacity={0.78}
        />
      </mesh>

      {/* Animated Wireframe Geodesic Shell */}
      <mesh ref={wireSphere}>
        <icosahedronGeometry args={[1.05, 1]} />
        <meshBasicMaterial color={colorHex} wireframe transparent opacity={0.42} />
      </mesh>

      {/* Outer Scanning Torus Ring */}
      <mesh ref={outerRing}>
        <torusGeometry args={[1.72, 0.022, 16, 100]} />
        <meshBasicMaterial color={colorHex} transparent opacity={0.72} />
      </mesh>

      {/* Mid Orbital Ring */}
      <mesh ref={midRing} rotation={[Math.PI / 3, 0, 0]}>
        <torusGeometry args={[1.45, 0.018, 16, 80]} />
        <meshBasicMaterial color="#38bdf8" transparent opacity={0.62} />
      </mesh>

      {/* Inner Precision Ring */}
      <mesh ref={innerRing} rotation={[0, Math.PI / 4, 0]}>
        <torusGeometry args={[1.22, 0.014, 12, 64]} />
        <meshBasicMaterial color="#7dd3fc" transparent opacity={0.55} />
      </mesh>

      {/* Holographic Particle Field */}
      <points ref={particlesRef}>
        <bufferGeometry>
          <bufferAttribute
            attach="attributes-position"
            args={[particlePositions, 3]}
          />
        </bufferGeometry>
        <pointsMaterial color={colorHex} size={0.032} transparent opacity={0.65} sizeAttenuation />
      </points>
    </group>
  );
};

export const HologramCore3D: React.FC<CoreProps> = ({ aiState, reducedEffects }) => {
  return (
    <div className="relative h-full w-full min-h-[300px]">
      <Canvas
        dpr={reducedEffects ? 1 : [1, 1.5]}
        camera={{ position: [0, 0, 4.6], fov: 45 }}
        gl={{ antialias: !reducedEffects, alpha: true, powerPreference: 'high-performance' }}
      >
        <ambientLight intensity={0.4} />
        <pointLight position={[4, 4, 4]} intensity={1.8} color="#22d3ee" />
        <pointLight position={[-4, -3, -2]} intensity={0.9} color="#3b82f6" />
        <HologramMesh aiState={aiState} reducedEffects={reducedEffects} />
        <OrbitControls enableZoom={false} enablePan={false} autoRotate={false} />
      </Canvas>
    </div>
  );
};
