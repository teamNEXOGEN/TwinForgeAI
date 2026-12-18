/*
 * File: TwinForgeAI-main2/Frontend/src/components/PumpSchematic.jsx
 * Description: Holographic 3D CAD visualization of the centrifugal pump & motor digital twin.
 *
 * Dependencies:
 *   npm install three @react-three/fiber @react-three/drei @mui/material
 */

import React, { Suspense, useMemo, useRef } from 'react';
import { Canvas, useFrame } from '@react-three/fiber';
import { Edges, Environment, Html, OrbitControls } from '@react-three/drei';
import * as THREE from 'three';
import { Box, CircularProgress, Typography, useTheme } from '@mui/material';
import { useTwinState } from '../hooks/useTwinState';

const STATUS_PALETTE = {
  healthy: { accent: '#22e5a8', glow: '#10b981' },
  warning: { accent: '#fbbf24', glow: '#f59e0b' },
  critical: { accent: '#fb7185', glow: '#ef4444' },
  offline: { accent: '#60a5fa', glow: '#3b82f6' },
};

function SparkBars({ seed = 1, color = '#22e5a8' }) {
  const heights = useMemo(() => {
    return Array.from({ length: 14 }, (_, i) => {
      const wave = Math.abs(Math.sin(i * 0.72 + seed)) * 0.75 + 0.2;
      return Math.round(wave * 22);
    });
  }, [seed]);

  return (
    <Box sx={{ display: 'flex', alignItems: 'flex-end', gap: '2px', height: 24 }}>
      {heights.map((h, idx) => (
        <Box
          key={idx}
          sx={{
            width: 3,
            height: `${h}px`,
            borderRadius: '1px',
            backgroundColor: color,
            opacity: idx > 9 ? 1 : 0.65,
          }}
        />
      ))}
    </Box>
  );
}

function FlowParticles({ count = 90, axis = 'suction', color = '#38bdf8' }) {
  const meshRef = useRef();

  const seeds = useMemo(() => {
    return Array.from({ length: count }, (_, i) => ({
      offset: (i / count) * Math.PI * 2,
      speed: 0.7 + (i % 7) * 0.12,
      radius: 0.08 + ((i * 13) % 10) * 0.032,
      angle: i * 2.39996, // golden angle
    }));
  }, [count]);

  const dummy = useMemo(() => new THREE.Object3D(), []);

  useFrame(({ clock }) => {
    const mesh = meshRef.current;
    if (!mesh) return;
    const t = clock.getElapsedTime();

    for (let i = 0; i < count; i++) {
      const s = seeds[i];
      const progress = ((t * s.speed + s.offset) % 1 + 1) % 1;

      if (axis === 'suction') {
        const x = -5.4 + progress * 3.1;
        const y = Math.cos(s.angle + t * 2) * s.radius;
        const z = Math.sin(s.angle + t * 2) * s.radius;
        dummy.position.set(x, y, z);
      } else if (axis === 'discharge') {
        const x = -1.15 + Math.sin(progress * Math.PI * 0.5) * 0.35;
        const y = 1.25 + progress * 2.4;
        const z = Math.cos(s.angle + t * 3) * (s.radius * 0.75);
        dummy.position.set(x, y, z);
      } else {
        // Drive/exhaust energy trail on the right
        const x = 4.5 + progress * 3.4;
        const y = 0.25 + Math.sin(progress * Math.PI * 2 + s.angle) * 0.35;
        const z = Math.cos(s.angle + t * 1.8) * (s.radius * 1.4);
        dummy.position.set(x, y, z);
      }

      const scale = Math.sin(progress * Math.PI) * 0.9 + 0.15;
      dummy.scale.setScalar(scale);
      dummy.updateMatrix();
      mesh.setMatrixAt(i, dummy.matrix);
    }

    mesh.instanceMatrix.needsUpdate = true;
  });

  return (
    <instancedMesh ref={meshRef} args={[null, null, count]}>
      <sphereGeometry args={[0.055, 8, 8]} />
      <meshBasicMaterial color={color} transparent opacity={0.85} />
    </instancedMesh>
  );
}

function BlueprintGrid() {
  return (
    <group position={[0, -1.75, 0]}>
      <gridHelper args={[16, 24, '#1d4ed8', '#0f294a']} />
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.01, 0]}>
        <planeGeometry args={[14, 7]} />
        <meshBasicMaterial color="#07162b" transparent opacity={0.45} />
      </mesh>
    </group>
  );
}

function HolographicPumpAssembly({ healthStatus }) {
  const impellerRef = useRef();
  const shaftRef = useRef();
  const rootRef = useRef();

  const palette = STATUS_PALETTE[healthStatus] || STATUS_PALETTE.offline;

  const shellMaterialProps = useMemo(
    () => ({
      color: '#1e3a5f',
      emissive: '#0ea5e9',
      emissiveIntensity: 0.35,
      transparent: true,
      opacity: 0.42,
      roughness: 0.25,
      metalness: 0.75,
    }),
    []
  );

  const finCount = 14;
  const bladeCount = 7;

  useFrame((_, delta) => {
    const speed = healthStatus === 'offline' ? 0 : healthStatus === 'critical' ? 12 : 7.5;
    if (impellerRef.current) impellerRef.current.rotation.x += delta * speed;
    if (shaftRef.current) shaftRef.current.rotation.x += delta * speed;
    if (rootRef.current) {
      rootRef.current.rotation.y = THREE.MathUtils.lerp(
        rootRef.current.rotation.y,
        -0.28,
        0.04
      );
    }
  });

  return (
    <group ref={rootRef} position={[-0.35, -0.25, 0]}>
      {/* Baseplate & Feet */}
      <mesh position={[0.5, -1.42, 0]}>
        <boxGeometry args={[8.4, 0.18, 2.3]} />
        <meshStandardMaterial color="#0f2540" transparent opacity={0.75} metalness={0.6} roughness={0.4} />
        <Edges scale={1.002} color="#38bdf8" threshold={15} />
      </mesh>

      {/* Suction Pipe & Flange (-X) */}
      <group position={[-3.25, 0.2, 0]} rotation={[0, 0, Math.PI / 2]}>
        <mesh>
          <cylinderGeometry args={[0.78, 0.78, 2.8, 28, 1, true]} />
          <meshBasicMaterial color="#38bdf8" transparent opacity={0.28} side={THREE.DoubleSide} />
        </mesh>
        <mesh position={[0, 1.35, 0]}>
          <cylinderGeometry args={[1.08, 1.08, 0.16, 28]} />
          <meshStandardMaterial {...shellMaterialProps} />
          <Edges color="#7dd3fc" />
        </mesh>
      </group>

      {/* Volute Casing */}
      <group position={[-1.25, 0.2, 0]}>
        <mesh rotation={[0, Math.PI / 2, 0]}>
          <torusGeometry args={[1.38, 0.46, 20, 40]} />
          <meshStandardMaterial {...shellMaterialProps} />
          <Edges color="#60a5fa" threshold={20} />
        </mesh>

        {/* Discharge Nozzle (+Y) */}
        <mesh position={[0.1, 1.82, 0]}>
          <cylinderGeometry args={[0.64, 0.76, 1.25, 24, 1, true]} />
          <meshBasicMaterial color="#38bdf8" transparent opacity={0.32} side={THREE.DoubleSide} />
        </mesh>
        <mesh position={[0.1, 2.45, 0]}>
          <cylinderGeometry args={[0.96, 0.96, 0.16, 24]} />
          <meshStandardMaterial {...shellMaterialProps} />
          <Edges color="#7dd3fc" />
        </mesh>

        {/* Rotating Impeller */}
        <group ref={impellerRef} position={[0.1, 0, 0]}>
          <mesh rotation={[0, 0, Math.PI / 2]}>
            <cylinderGeometry args={[0.36, 0.36, 0.65, 18]} />
            <meshStandardMaterial color="#38bdf8" emissive="#0284c7" emissiveIntensity={0.6} />
          </mesh>
          {Array.from({ length: bladeCount }).map((_, idx) => {
            const angle = (idx / bladeCount) * Math.PI * 2;
            return (
              <mesh
                key={idx}
                position={[0, Math.cos(angle) * 0.75, Math.sin(angle) * 0.75]}
                rotation={[angle, 0, 0.35]}
              >
                <boxGeometry args={[0.52, 0.78, 0.11]} />
                <meshStandardMaterial
                  color="#7dd3fc"
                  emissive="#38bdf8"
                  emissiveIntensity={0.45}
                  transparent
                  opacity={0.75}
                />
              </mesh>
            );
          })}
        </group>
      </group>

      {/* Shaft & Mechanical Seal / Bearing Housing */}
      <group ref={shaftRef} position={[0.85, 0.2, 0]} rotation={[0, 0, Math.PI / 2]}>
        <mesh>
          <cylinderGeometry args={[0.24, 0.24, 4.4, 20]} />
          <meshStandardMaterial color="#cbd5e1" metalness={0.85} roughness={0.2} />
        </mesh>
      </group>

      {/* Bearing Ring Accent (Health-reactive) */}
      <mesh position={[0.75, 0.2, 0]} rotation={[0, Math.PI / 2, 0]}>
        <torusGeometry args={[0.68, 0.12, 16, 32]} />
        <meshStandardMaterial
          color={palette.accent}
          emissive={palette.glow}
          emissiveIntensity={1.2}
        />
      </mesh>

      {/* Finned Induction Drive Motor (+X) */}
      <group position={[3.25, 0.2, 0]}>
        {/* Motor Core */}
        <mesh rotation={[0, 0, Math.PI / 2]}>
          <cylinderGeometry args={[1.38, 1.38, 3.3, 32]} />
          <meshStandardMaterial {...shellMaterialProps} />
          <Edges color="#38bdf8" threshold={18} />
        </mesh>

        {/* Cooling Ribs */}
        {Array.from({ length: finCount }).map((_, i) => {
          const x = -1.45 + (i / (finCount - 1)) * 2.9;
          return (
            <mesh key={i} position={[x, 0, 0]} rotation={[0, 0, Math.PI / 2]}>
              <cylinderGeometry args={[1.54, 1.54, 0.07, 32, 1, true]} />
              <meshBasicMaterial color="#7dd3fc" transparent opacity={0.45} side={THREE.DoubleSide} />
            </mesh>
          );
        })}

        {/* Terminal Box */}
        <mesh position={[0.15, 1.25, 1.15]}>
          <boxGeometry args={[1.25, 0.95, 0.95]} />
          <meshStandardMaterial {...shellMaterialProps} />
          <Edges color={palette.accent} />
        </mesh>
      </group>

      {/* Flow Particle Streams */}
      <FlowParticles axis="suction" color="#38bdf8" count={80} />
      <FlowParticles axis="discharge" color="#22d3ee" count={65} />
      <FlowParticles axis="exhaust" color={palette.accent} count={85} />
    </group>
  );
}

function HudTelemetryCard({ title, value, unit, accent = '#22e5a8', seed = 1, sx }) {
  return (
    <Box
      sx={{
        position: 'absolute',
        zIndex: 3,
        minWidth: 176,
        px: 1.5,
        py: 1.1,
        borderRadius: '10px',
        background: 'linear-gradient(155deg, rgba(8, 25, 46, 0.86), rgba(5, 15, 30, 0.78))',
        backdropFilter: 'blur(8px)',
        border: `1px solid ${accent}66`,
        boxShadow: `0 0 18px ${accent}22, inset 0 0 12px rgba(56, 189, 248, 0.08)`,
        pointerEvents: 'none',
        ...sx,
      }}
    >
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 0.4 }}>
        <Typography variant="caption" sx={{ color: '#cbd5e1', fontWeight: 600, letterSpacing: 0.4 }}>
          {title}
        </Typography>
        <Box sx={{ width: 28, height: 3, borderRadius: 2, backgroundColor: accent }} />
      </Box>

      <Box sx={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', gap: 1.5 }}>
        <Typography sx={{ color: '#f8fafc', fontWeight: 700, fontSize: '1.15rem', lineHeight: 1.1 }}>
          {typeof value === 'number' && Number.isFinite(value) ? value.toFixed(1) : value ?? '—'}
          <Typography component="span" sx={{ ml: 0.5, fontSize: '0.78rem', color: '#94a3b8' }}>
            {unit}
          </Typography>
        </Typography>
        <SparkBars seed={seed} color={accent} />
      </Box>
    </Box>
  );
}

export function PumpSchematic() {
  const { twinState, loading, error } = useTwinState();
  const theme = useTheme();

  const healthStatus = twinState?.metadata?.health || twinState?.health || 'healthy';
  const sensors = twinState?.sensors || {};
  const palette = STATUS_PALETTE[healthStatus] || STATUS_PALETTE.offline;

  const suctionVal = sensors.pressure_in?.value ?? sensors.suction_pressure?.value ?? 1.9;
  const dischargeVal = sensors.pressure_out?.value ?? sensors.discharge_pressure?.value ?? 8.7;
  const bearingVal =
    sensors.bearing_temp_de?.value ?? sensors.bearing_temperature?.value ?? 44.4;
  const motorCurrentVal = sensors.motor_current?.value ?? sensors.current?.value ?? 12.3;

  if (loading) {
    return (
      <Box display="flex" justifyContent="center" alignItems="center" minHeight={420}>
        <CircularProgress />
      </Box>
    );
  }

  if (error) {
    return (
      <Box display="flex" justifyContent="center" alignItems="center" minHeight={420} color="error.main">
        <Typography>Error loading digital twin data.</Typography>
      </Box>
    );
  }

  return (
    <Box
      sx={{
        position: 'relative',
        width: '100%',
        height: 460,
        borderRadius: '12px',
        overflow: 'hidden',
        border: '1px solid rgba(56, 189, 248, 0.25)',
        background:
          'radial-gradient(circle at 50% 45%, rgba(14, 116, 144, 0.22), rgba(4, 13, 26, 0.96) 72%)',
      }}
    >
      {/* SVG Leader Callout Lines */}
      <svg
        viewBox="0 0 1000 460"
        preserveAspectRatio="none"
        style={{
          position: 'absolute',
          inset: 0,
          width: '100%',
          height: '100%',
          zIndex: 2,
          pointerEvents: 'none',
        }}
      >
        <polyline
          points="240,145 315,145 340,245"
          fill="none"
          stroke="#22e5a8"
          strokeWidth="2"
          strokeOpacity="0.8"
        />
        <circle cx="340" cy="245" r="5" fill="#22e5a8" />

        <polyline
          points="560,115 510,115 485,180"
          fill="none"
          stroke="#38bdf8"
          strokeWidth="2"
          strokeOpacity="0.8"
        />
        <circle cx="485" cy="180" r="5" fill="#38bdf8" />

        <polyline
          points="665,215 605,215 575,245"
          fill="none"
          stroke="#22e5a8"
          strokeWidth="2"
          strokeOpacity="0.8"
        />
        <circle cx="575" cy="245" r="5" fill="#22e5a8" />

        <polyline
          points="710,335 650,335 615,280"
          fill="none"
          stroke="#22e5a8"
          strokeWidth="2"
          strokeOpacity="0.8"
        />
        <circle cx="615" cy="280" r="5" fill="#22e5a8" />
      </svg>

      {/* Non-overlapping HUD Cards */}
      <HudTelemetryCard
        title="Suction pressure"
        value={suctionVal}
        unit="bar"
        accent="#22e5a8"
        seed={1.4}
        sx={{ top: 56, left: 26 }}
      />
      <HudTelemetryCard
        title="Discharge pressure"
        value={dischargeVal}
        unit="bar"
        accent="#38bdf8"
        seed={3.1}
        sx={{ top: 28, right: 230 }}
      />
      <HudTelemetryCard
        title="Bearing temperature"
        value={bearingVal}
        unit="°C"
        accent={palette.accent}
        seed={5.2}
        sx={{ top: 158, right: 26 }}
      />
      <HudTelemetryCard
        title="Motor current"
        value={motorCurrentVal}
        unit="A"
        accent="#22e5a8"
        seed={7.7}
        sx={{ bottom: 44, right: 32 }}
      />

      {/* 3D Canvas */}
      <Canvas camera={{ position: [0.4, 2.2, 10.6], fov: 42 }} dpr={[1, 2]}>
        <ambientLight intensity={0.45} color="#7dd3fc" />
        <directionalLight position={[6, 8, 7]} intensity={1.8} color="#bae6fd" />
        <pointLight position={[-5, 2, 4]} intensity={12} color="#38bdf8" />
        <pointLight position={[5, 1, 3]} intensity={10} color={palette.glow} />
        <Environment preset="city" />

        <Suspense
          fallback={
            <Html center>
              <CircularProgress size={28} sx={{ color: theme.palette?.primary?.main || '#38bdf8' }} />
            </Html>
          }
        >
          <BlueprintGrid />
          <HolographicPumpAssembly healthStatus={healthStatus} />
        </Suspense>

        <OrbitControls
          enablePan={false}
          enableZoom={true}
          minDistance={6.5}
          maxDistance={16}
          target={[0.2, 0.05, 0]}
        />
      </Canvas>
    </Box>
  );
}

export default PumpSchematic;