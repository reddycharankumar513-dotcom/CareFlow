"use client";

import React, { useRef } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import type * as THREE from "three";

function PulseOrb() {
  const meshRef = useRef<THREE.Mesh>(null);
  useFrame((state) => {
    if (meshRef.current) {
      meshRef.current.rotation.y = state.clock.getElapsedTime() * 0.35;
      meshRef.current.rotation.x = Math.sin(state.clock.getElapsedTime() * 0.4) * 0.2;
    }
  });
  return (
    <mesh ref={meshRef}>
      <icosahedronGeometry args={[1.65, 2]} />
      <meshStandardMaterial color="#0D9488" wireframe emissive="#0F2942" emissiveIntensity={0.45} />
    </mesh>
  );
}

export function CareFlow3DHero() {
  return (
    <div className="h-[320px] w-full rounded-2xl border border-teal-500/30 bg-gradient-to-br from-[#0F2942] via-[#133859] to-[#0b1f33] shadow-xl overflow-hidden relative">
      <Canvas camera={{ position: [0, 0, 4.5], fov: 45 }}>
        <ambientLight intensity={0.7} />
        <directionalLight position={[4, 4, 4]} intensity={1.1} color="#5eead4" />
        <PulseOrb />
      </Canvas>
      <div className="absolute bottom-3 left-4 right-4 flex items-center justify-between text-xs text-teal-100/80 pointer-events-none">
        <span>CareFlow Multi-Agent Clinical Mesh</span>
        <span>RACC ICU Rajahmundry • Demo</span>
      </div>
    </div>
  );
}
