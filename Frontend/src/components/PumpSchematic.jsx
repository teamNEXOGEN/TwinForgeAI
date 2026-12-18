/* eslint-disable react/no-unknown-property */
import React, { Suspense, useEffect, useMemo, useRef, useState } from 'react';
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import { Edges, Html, OrbitControls } from '@react-three/drei';
import * as THREE from 'three';

const STATUS_PALETTE = {
  normal: { accent: '#22e5a8', glow: '#10b981', badge: 'NORMAL' },
  healthy: { accent: '#22e5a8', glow: '#10b981', badge: 'NORMAL' },
  warning: { accent: '#fbbf24', glow: '#f59e0b', badge: 'WARNING' },
  critical: { accent: '#fb7185', glow: '#ef4444', badge: 'CRITICAL' },
  offline: { accent: '#60a5fa', glow: '#3b82f6', badge: 'OFFLINE' },
};

export const PUMP_SUBSYSTEMS = [
  {
    id: 'impeller',
    label: 'Centrifugal Impeller',
    signals: 'Flow rate (m³/h) · Suction pressure (bar) · Vibration (mm/s)',
    desc: 'Radial backward-curved vanes impart kinetic energy to water; vulnerable to low-NPSH cavitation pitting and blockage.',
  },
  {
    id: 'casing',
    label: 'Volute Casing',
    signals: 'Discharge pressure (bar) · Flow rate (m³/h)',
    desc: 'Spiral diffuser converts high-velocity impeller discharge into static head; sensitive to volute erosion and wear-ring bypass.',
  },
  {
    id: 'seal',
    label: 'Mechanical Seal',
    signals: 'Discharge pressure (bar) · Flow rate (m³/h) · Seal leakage',
    desc: 'Balanced SiC/carbon primary seal faces prevent pressurized shaft leakage between volute backplate and bearing chamber.',
  },
  {
    id: 'bearings',
    label: 'Shaft Bearings',
    signals: 'Bearing temp (°C) · Vibration (mm/s) · Shaft speed (RPM)',
    desc: 'Twin radial rolling-element bearings support axial hydraulic thrust and rotor radial load across DE/NDE housings.',
  },
  {
    id: 'motor',
    label: 'Drive Motor',
    signals: 'Motor current (A) · Shaft speed (RPM) · Bearing temp (°C)',
    desc: 'TEFC induction motor converts electrical power into shaft torque at ~2900 RPM nominal speed.',
  },
];

// Default SVG anchor coordinates tuned to initial camera [-5.2, 2.35, 8.7] targeting [0.25, 0.12, 0]
const DEFAULT_ANCHORS = {
  suction: { x: 268, y: 274 },
  discharge: { x: 408, y: 122 },
  bearings: { x: 564, y: 224 },
  motor: { x: 678, y: 256 },
};

const PROBE_WORLD_POINTS = {
  suction: new THREE.Vector3(-4.15, 0.2, 0),
  discharge: new THREE.Vector3(-1.35, 2.55, 0),
  bearings: new THREE.Vector3(0.85, 0.35, 0.35),
  motor: new THREE.Vector3(3.15, 0.72, 0.85),
};

const CARD_ORIGINS = {
  suction: { x1: 185, y1: 132, elbowX: 242 },
  discharge: { x1: 505, y1: 86, elbowX: 450 },
  bearings: { x1: 715, y1: 205, elbowX: 642 },
  motor: { x1: 725, y1: 356, elbowX: 668 },
};

function createCurvedBladeGeometry() {
  const shape = new THREE.Shape();
  shape.moveTo(0.36, -0.045);
  shape.bezierCurveTo(0.58, 0.14, 0.86, 0.22, 1.12, 0.04);
  shape.lineTo(1.09, -0.055);
  shape.bezierCurveTo(0.84, 0.1, 0.58, 0.03, 0.36, -0.12);
  shape.closePath();

  const geom = new THREE.ExtrudeGeometry(shape, {
    depth: 0.42,
    bevelEnabled: true,
    bevelSegments: 2,
    steps: 1,
    bevelSize: 0.015,
    bevelThickness: 0.015,
  });
  geom.translate(0, 0, -0.21);
  return geom;
}

function LiveSparkBars({ values = [], fallbackSeed = 1, color = '#22e5a8', mode = 'bars' }) {
  const normalized = useMemo(() => {
    const clean = values.filter((v) => typeof v === 'number' && Number.isFinite(v));
    if (clean.length >= 4) {
      const slice = clean.slice(-14);
      const min = Math.min(...slice);
      const max = Math.max(...slice);
      const span = Math.max(max - min, Math.abs(max) * 0.06, 0.1);
      return slice.map((v) => Math.max(0.18, Math.min(1, (v - min) / span * 0.75 + 0.22)));
    }
    return Array.from({ length: 14 }, (_, i) =>
      Math.max(0.2, Math.abs(Math.sin(i * 0.68 + fallbackSeed)) * 0.72 + 0.22)
    );
  }, [values, fallbackSeed]);

  if (mode === 'line') {
    const pts = normalized
      .map((n, i) => `${(i / Math.max(1, normalized.length - 1)) * 56},${22 - n * 18}`)
      .join(' ');
    return (
      <svg width="58" height="24" viewBox="0 0 58 24" aria-hidden="true">
        <polyline
          points={pts}
          fill="none"
          stroke={color}
          strokeWidth="1.8"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    );
  }

  return (
    <div style={{ display: 'flex', alignItems: 'flex-end', gap: 2, height: 24 }} aria-hidden="true">
      {normalized.map((h, idx) => (
        <span
          key={idx}
          style={{
            width: 3,
            height: `${Math.round(h * 22)}px`,
            borderRadius: 1,
            backgroundColor: color,
            opacity: idx > 9 ? 1 : 0.62,
          }}
        />
      ))}
    </div>
  );
}

function FlowParticles({ count = 95, axis = 'suction', color = '#38bdf8', paused = false, rateScale = 1 }) {
  const meshRef = useRef();
  const timeRef = useRef(0);

  const seeds = useMemo(() => {
    return Array.from({ length: count }, (_, i) => ({
      offset: (i / count) * Math.PI * 2,
      speed: 0.65 + (i % 7) * 0.11,
      radius: 0.08 + ((i * 13) % 10) * 0.036,
      angle: i * 2.39996,
    }));
  }, [count]);

  const dummy = useMemo(() => new THREE.Object3D(), []);

  useFrame((_, delta) => {
    const mesh = meshRef.current;
    if (!mesh) return;
    if (!paused) {
      timeRef.current += Math.min(delta, 0.05) * rateScale;
    }
    const t = timeRef.current;

    for (let i = 0; i < count; i += 1) {
      const s = seeds[i];
      const progress = (((t * s.speed + s.offset) % 1) + 1) % 1;

      if (axis === 'suction') {
        const taper = 1 - progress * 0.42;
        dummy.position.set(
          -5.5 + progress * 3.8,
          0.2 + Math.cos(s.angle + t * 2.4) * s.radius * taper,
          Math.sin(s.angle + t * 2.4) * s.radius * taper
        );
      } else if (axis === 'discharge') {
        const spread = 0.72 + progress * 0.35;
        dummy.position.set(
          -1.35 + Math.sin(progress * Math.PI * 0.7 + s.angle) * 0.22,
          0.95 + progress * 2.75,
          Math.cos(s.angle + t * 3.1) * s.radius * spread
        );
      } else {
        const fan = 0.8 + progress * 1.9;
        dummy.position.set(
          4.55 + progress * 3.55,
          0.25 + Math.sin(progress * Math.PI * 2 + s.angle) * 0.32 * fan,
          Math.cos(s.angle + t * 1.7) * s.radius * fan
        );
      }

      const scale = Math.sin(progress * Math.PI) * 0.92 + 0.16;
      dummy.scale.setScalar(scale);
      dummy.updateMatrix();
      mesh.setMatrixAt(i, dummy.matrix);
    }

    mesh.instanceMatrix.needsUpdate = true;
  });

  return (
    <instancedMesh ref={meshRef} args={[null, null, count]}>
      <sphereGeometry args={[0.052, 8, 8]} />
      <meshBasicMaterial color={color} transparent opacity={0.86} />
    </instancedMesh>
  );
}

function BlueprintFloor() {
  return (
    <group position={[0.15, -1.75, 0]}>
      <gridHelper args={[16, 26, '#1e6bb8', '#0c2748']} />
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.015, 0]}>
        <planeGeometry args={[14.5, 7.6]} />
        <meshBasicMaterial color="#051428" transparent opacity={0.55} />
      </mesh>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.005, 0]}>
        <ringGeometry args={[5.4, 5.46, 64]} />
        <meshBasicMaterial color="#38bdf8" transparent opacity={0.22} />
      </mesh>
    </group>
  );
}

function BoltFlange({ position, rotation = [0, 0, 0], radius = 1.05, bolts = 8, shellProps, edgeColor = '#7dd3fc' }) {
  const boltAngles = useMemo(
    () => Array.from({ length: bolts }, (_, i) => (i / bolts) * Math.PI * 2),
    [bolts]
  );
  return (
    <group position={position} rotation={rotation}>
      <mesh>
        <cylinderGeometry args={[radius, radius, 0.16, 32]} />
        <meshStandardMaterial {...shellProps} />
        <Edges color={edgeColor} threshold={18} />
      </mesh>
      {boltAngles.map((a, idx) => (
        <mesh
          key={idx}
          position={[Math.cos(a) * (radius * 0.8), 0.1, Math.sin(a) * (radius * 0.8)]}
        >
          <cylinderGeometry args={[0.055, 0.055, 0.08, 6]} />
          <meshStandardMaterial color="#bae6fd" emissive="#0ea5e9" emissiveIntensity={0.45} metalness={0.8} roughness={0.25} />
        </mesh>
      ))}
    </group>
  );
}

function HudAnchorProjector({ anchorRefs, rootRef }) {
  const { camera } = useThree();
  const projected = useMemo(() => new THREE.Vector3(), []);

  useFrame(() => {
    const refs = anchorRefs.current;
    if (!refs) return;
    const matrixWorld = rootRef.current?.matrixWorld;

    Object.entries(PROBE_WORLD_POINTS).forEach(([key, localPt]) => {
      const entry = refs[key];
      if (!entry) return;
      projected.copy(localPt);
      if (matrixWorld) projected.applyMatrix4(matrixWorld);
      projected.project(camera);

      const sx = Math.max(40, Math.min(960, (projected.x * 0.5 + 0.5) * 1000));
      const sy = Math.max(30, Math.min(450, (-projected.y * 0.5 + 0.5) * 480));
      const origin = CARD_ORIGINS[key];
      if (entry.line) {
        entry.line.setAttribute(
          'points',
          `${origin.x1},${origin.y1} ${origin.elbowX},${origin.y1} ${sx.toFixed(1)},${sy.toFixed(1)}`
        );
      }
      if (entry.dot) {
        entry.dot.setAttribute('cx', sx.toFixed(1));
        entry.dot.setAttribute('cy', sy.toFixed(1));
      }
    });
  });

  return null;
}

function HolographicPumpAssembly({
  componentMap,
  selectedId,
  rootCause,
  onSelect,
  rpm = 2900,
  bearingTemp = 44.4,
  flowRate = 135,
  motorCurrent = 12.3,
  paused = false,
  anchorRefs,
}) {
  const rootRef = useRef();
  const impellerRef = useRef();
  const shaftRef = useRef();
  const rotorRef = useRef();
  const ballsDeRef = useRef();
  const ballsNdeRef = useRef();
  const [hoveredId, setHoveredId] = useState(null);

  const bladeGeom = useMemo(() => createCurvedBladeGeometry(), []);

  useEffect(() => () => bladeGeom.dispose(), [bladeGeom]);

  useEffect(() => {
    document.body.style.cursor = hoveredId ? 'pointer' : 'auto';
    return () => {
      document.body.style.cursor = 'auto';
    };
  }, [hoveredId]);

  const toneFor = (id, fallbackColor = '#38bdf8') => {
    const comp = componentMap[id];
    const st = comp?.status || 'normal';
    const pal = STATUS_PALETTE[st] || STATUS_PALETTE.normal;
    const active = selectedId === id || hoveredId === id || rootCause === id;
    if (st === 'critical' || st === 'warning') {
      return { color: pal.accent, glow: pal.glow, emissiveIntensity: active ? 1.15 : 0.72 };
    }
    return {
      color: active ? '#67e8f9' : fallbackColor,
      glow: active ? '#22e5a8' : '#0ea5e9',
      emissiveIntensity: active ? 0.9 : 0.36,
    };
  };

  const makeShell = (id, baseOpacity = 0.34, fallbackColor = '#38bdf8') => {
    const tone = toneFor(id, fallbackColor);
    const active = selectedId === id || hoveredId === id;
    return {
      color: active ? '#154d75' : '#122f52',
      emissive: tone.glow,
      emissiveIntensity: tone.emissiveIntensity,
      transparent: true,
      opacity: active ? Math.min(0.56, baseOpacity + 0.14) : baseOpacity,
      roughness: 0.22,
      metalness: 0.78,
      edgeColor: tone.color,
    };
  };

  const casingShell = makeShell('casing', 0.3, '#38bdf8');
  const impellerTone = toneFor('impeller', '#67e8f9');
  const sealShell = makeShell('seal', 0.34, '#38bdf8');
  const bearingTone = toneFor('bearings', '#fbbf24');
  const motorShell = makeShell('motor', 0.32, '#38bdf8');

  const speedFactor = paused ? 0 : Math.max(0.2, (Number(rpm) || 2900) / 2900);
  const flowFactor = Math.max(0.35, Math.min(1.6, (Number(flowRate) || 135) / 135));
  const bearingHeatGlow = Math.min(1.8, 0.7 + Math.max(0, (Number(bearingTemp) || 44) - 42) * 0.045);

  useFrame((_, delta) => {
    const dt = Math.min(delta, 0.05) * speedFactor * 7.2;
    if (impellerRef.current) impellerRef.current.rotation.x += dt;
    if (shaftRef.current) shaftRef.current.rotation.x += dt;
    if (rotorRef.current) rotorRef.current.rotation.x += dt;
    if (ballsDeRef.current) ballsDeRef.current.rotation.x += dt * 0.45;
    if (ballsNdeRef.current) ballsNdeRef.current.rotation.x += dt * 0.45;
  });

  const interactiveProps = (id) => ({
    onClick: (e) => {
      e.stopPropagation();
      onSelect?.(id);
    },
    onPointerOver: (e) => {
      e.stopPropagation();
      setHoveredId(id);
    },
    onPointerOut: (e) => {
      e.stopPropagation();
      setHoveredId((cur) => (cur === id ? null : cur));
    },
  });

  const bladeAngles = useMemo(() => Array.from({ length: 8 }, (_, i) => (i / 8) * Math.PI * 2), []);
  const motorFinAngles = useMemo(() => Array.from({ length: 16 }, (_, i) => Math.PI * 0.38 + (i / 15) * Math.PI * 1.42), []);
  const ballAngles = useMemo(() => Array.from({ length: 10 }, (_, i) => (i / 10) * Math.PI * 2), []);

  return (
    <>
      <HudAnchorProjector anchorRefs={anchorRefs} rootRef={rootRef} />
      <group ref={rootRef} position={[-0.1, -0.15, 0]}>
        {/* Heavy Machined Pump Skid Baseplate & Anchor Pads */}
        <group position={[0.45, -1.52, 0]}>
          <mesh>
            <boxGeometry args={[8.9, 0.16, 2.55]} />
            <meshStandardMaterial color="#0b223d" transparent opacity={0.82} metalness={0.65} roughness={0.35} />
            <Edges scale={1.002} color="#38bdf8" threshold={15} />
          </mesh>
          {[[-3.9, 0.14, 1.05], [-3.9, 0.14, -1.05], [4.4, 0.14, 1.05], [4.4, 0.14, -1.05]].map((pos, i) => (
            <mesh key={i} position={pos}>
              <cylinderGeometry args={[0.1, 0.1, 0.14, 6]} />
              <meshStandardMaterial color="#38bdf8" emissive="#0ea5e9" emissiveIntensity={0.6} />
            </mesh>
          ))}
        </group>

        {/* 1. VOLUTE CASING, SUCTION & DISCHARGE NOZZLES */}
        <group {...interactiveProps('casing')}>
          {/* Cast Pump Support Pedestal */}
          <mesh position={[-1.35, -1.05, 0]}>
            <boxGeometry args={[1.05, 0.85, 1.55]} />
            <meshStandardMaterial {...casingShell} />
            <Edges color={casingShell.edgeColor} threshold={18} />
          </mesh>

          {/* Horizontal Suction Nozzle & 8-Bolt ANSI Flange (-X) */}
          <group position={[-3.25, 0.2, 0]}>
            <mesh rotation={[0, 0, Math.PI / 2]}>
              <cylinderGeometry args={[0.76, 0.82, 2.45, 32, 1, true]} />
              <meshStandardMaterial {...casingShell} side={THREE.DoubleSide} />
              <Edges color="#7dd3fc" threshold={22} />
            </mesh>
            <BoltFlange
              position={[-1.22, 0, 0]}
              rotation={[0, 0, Math.PI / 2]}
              radius={1.08}
              shellProps={casingShell}
              edgeColor={casingShell.edgeColor}
            />
          </group>

          {/* Cutaway Spiral Volute Scroll (~265° arc exposing curved impeller inside) */}
          <group position={[-1.35, 0.2, 0]}>
            <mesh rotation={[0, Math.PI / 2, -Math.PI * 0.62]}>
              <torusGeometry args={[1.38, 0.44, 24, 52, Math.PI * 1.48]} />
              <meshStandardMaterial {...casingShell} side={THREE.DoubleSide} />
              <Edges color={casingShell.edgeColor} threshold={20} />
            </mesh>
            {/* Volute Back Shroud Wall */}
            <mesh position={[0.38, 0, 0]} rotation={[0, 0, Math.PI / 2]}>
              <cylinderGeometry args={[1.76, 1.76, 0.12, 36]} />
              <meshStandardMaterial {...casingShell} />
              <Edges color={casingShell.edgeColor} threshold={22} />
            </mesh>

            {/* Tangential Top Discharge Neck & 8-Bolt Flange (+Y) */}
            <mesh position={[0, 1.85, 0]}>
              <cylinderGeometry args={[0.62, 0.78, 1.25, 28, 1, true]} />
              <meshStandardMaterial {...casingShell} side={THREE.DoubleSide} />
              <Edges color="#7dd3fc" threshold={22} />
            </mesh>
            <BoltFlange
              position={[0, 2.48, 0]}
              radius={0.96}
              shellProps={casingShell}
              edgeColor={casingShell.edgeColor}
            />
          </group>
        </group>

        {/* 2. ROTATING CENTRIFUGAL IMPELLER (8 Extruded Backward-Swept Vanes) */}
        <group position={[-1.38, 0.2, 0]} {...interactiveProps('impeller')}>
          <group ref={impellerRef}>
            {/* Impeller Back Shroud Plate */}
            <mesh position={[0.19, 0, 0]} rotation={[0, 0, Math.PI / 2]}>
              <cylinderGeometry args={[1.18, 1.18, 0.08, 32]} />
              <meshStandardMaterial
                color="#0ea5e9"
                emissive={impellerTone.glow}
                emissiveIntensity={impellerTone.emissiveIntensity}
                transparent
                opacity={0.48}
                metalness={0.75}
              />
              <Edges color={impellerTone.color} threshold={20} />
            </mesh>
            {/* Conical Inlet Nose Hub pointing toward suction */}
            <mesh position={[-0.14, 0, 0]} rotation={[0, 0, Math.PI / 2]}>
              <coneGeometry args={[0.38, 0.56, 24]} />
              <meshStandardMaterial
                color="#bae6fd"
                emissive={impellerTone.glow}
                emissiveIntensity={0.65}
                metalness={0.8}
                roughness={0.2}
              />
            </mesh>
            {/* 8 Curved Backward-Swept Vanes */}
            {bladeAngles.map((ang, i) => (
              <group key={i} rotation={[ang, Math.PI / 2, 0]}>
                <mesh geometry={bladeGeom}>
                  <meshStandardMaterial
                    color="#7dd3fc"
                    emissive={impellerTone.color}
                    emissiveIntensity={impellerTone.emissiveIntensity}
                    transparent
                    opacity={0.82}
                    roughness={0.25}
                    metalness={0.7}
                  />
                  <Edges color="#e0f2fe" threshold={25} />
                </mesh>
              </group>
            ))}
          </group>
        </group>

        {/* 3. MECHANICAL SEAL & STUFFING BOX CHAMBER */}
        <group position={[-0.35, 0.2, 0]} {...interactiveProps('seal')}>
          <mesh rotation={[0, 0, Math.PI / 2]}>
            <cylinderGeometry args={[0.72, 0.72, 0.78, 28, 1, true]} />
            <meshStandardMaterial {...sealShell} side={THREE.DoubleSide} />
            <Edges color={sealShell.edgeColor} threshold={20} />
          </mesh>
          {/* Primary Carbon / SiC Seal Ring */}
          <mesh position={[-0.12, 0, 0]} rotation={[0, Math.PI / 2, 0]}>
            <torusGeometry args={[0.42, 0.08, 14, 28]} />
            <meshStandardMaterial color={sealShell.edgeColor} emissive={sealShell.emissive} emissiveIntensity={1.1} />
          </mesh>
          {/* Compression Spring Rings */}
          {[-0.02, 0.08, 0.18, 0.28].map((px, i) => (
            <mesh key={i} position={[px, 0, 0]} rotation={[0, Math.PI / 2, 0]}>
              <torusGeometry args={[0.34, 0.032, 10, 24]} />
              <meshStandardMaterial color="#bae6fd" emissive="#38bdf8" emissiveIntensity={0.65} />
            </mesh>
          ))}
        </group>

        {/* 4. STEPPED DRIVE SHAFT, BALL BEARINGS & COUPLING */}
        <group {...interactiveProps('bearings')}>
          {/* Stepped Rotating Stainless Shaft */}
          <group ref={shaftRef} position={[1.15, 0.2, 0]} rotation={[0, 0, Math.PI / 2]}>
            <mesh>
              <cylinderGeometry args={[0.23, 0.23, 4.9, 24]} />
              <meshStandardMaterial color="#cbd5e1" emissive="#0284c7" emissiveIntensity={0.22} metalness={0.88} roughness={0.18} />
            </mesh>
          </group>

          {/* Bearing Pedestal Cutaway Housing */}
          <group position={[0.85, 0.2, 0]}>
            <mesh position={[0, -1.0, 0]}>
              <boxGeometry args={[1.45, 1.35, 1.35]} />
              <meshStandardMaterial color="#0d2847" transparent opacity={0.42} metalness={0.65} roughness={0.35} />
              <Edges color={bearingTone.color} threshold={20} />
            </mesh>
            <mesh rotation={[0, 0, Math.PI / 2]}>
              <cylinderGeometry args={[0.78, 0.78, 1.38, 28, 1, true]} />
              <meshStandardMaterial color="#163559" transparent opacity={0.32} side={THREE.DoubleSide} />
              <Edges color={bearingTone.color} threshold={20} />
            </mesh>

            {/* Twin Copper/Amber Rolling-Element Ball Bearings (DE + NDE) */}
            {[-0.42, 0.42].map((bx, bIdx) => (
              <group key={bIdx} position={[bx, 0, 0]}>
                <mesh rotation={[0, Math.PI / 2, 0]}>
                  <torusGeometry args={[0.58, 0.085, 14, 32]} />
                  <meshStandardMaterial
                    color={bearingTone.color}
                    emissive={bearingTone.glow}
                    emissiveIntensity={bearingHeatGlow}
                  />
                </mesh>
                <mesh rotation={[0, Math.PI / 2, 0]}>
                  <torusGeometry args={[0.31, 0.06, 12, 28]} />
                  <meshStandardMaterial
                    color="#fed7aa"
                    emissive={bearingTone.glow}
                    emissiveIntensity={bearingHeatGlow * 0.9}
                  />
                </mesh>
                <group ref={bIdx === 0 ? ballsDeRef : ballsNdeRef}>
                  {ballAngles.map((a, i) => (
                    <mesh key={i} position={[0, Math.cos(a) * 0.445, Math.sin(a) * 0.445]}>
                      <sphereGeometry args={[0.075, 10, 10]} />
                      <meshStandardMaterial
                        color="#fde68a"
                        emissive={bearingTone.glow}
                        emissiveIntensity={bearingHeatGlow}
                        metalness={0.85}
                        roughness={0.15}
                      />
                    </mesh>
                  ))}
                </group>
              </group>
            ))}
          </group>

          {/* Flexible Shaft Coupling Hub */}
          <mesh position={[1.76, 0.2, 0]} rotation={[0, 0, Math.PI / 2]}>
            <cylinderGeometry args={[0.46, 0.46, 0.34, 24]} />
            <meshStandardMaterial color="#38bdf8" transparent opacity={0.55} metalness={0.7} />
            <Edges color="#bae6fd" threshold={20} />
          </mesh>
        </group>

        {/* 5. FINNED INDUCTION DRIVE MOTOR (Cutaway Frame + Stator + Rotor + Terminal Box) */}
        <group position={[3.35, 0.2, 0]} {...interactiveProps('motor')}>
          {/* Motor Skid Feet */}
          <mesh position={[0, -1.28, 0]}>
            <boxGeometry args={[2.9, 0.46, 2.05]} />
            <meshStandardMaterial {...motorShell} />
            <Edges color={motorShell.edgeColor} threshold={18} />
          </mesh>

          {/* Cutaway Cylindrical Frame (~255° open front window) */}
          <mesh rotation={[0, 0, Math.PI / 2]}>
            <cylinderGeometry args={[1.36, 1.36, 3.15, 36, 1, true, Math.PI * 0.36, Math.PI * 1.44]} />
            <meshStandardMaterial {...motorShell} side={THREE.DoubleSide} />
            <Edges color={motorShell.edgeColor} threshold={22} />
          </mesh>

          {/* End Bells */}
          {[-1.56, 1.56].map((ex, i) => (
            <mesh key={i} position={[ex, 0, 0]} rotation={[0, 0, Math.PI / 2]}>
              <cylinderGeometry args={[1.36, 1.24, 0.14, 32]} />
              <meshStandardMaterial {...motorShell} />
              <Edges color={motorShell.edgeColor} threshold={20} />
            </mesh>
          ))}

          {/* 16 Axial Cooling Fins along Motor Stator Frame */}
          {motorFinAngles.map((ang, i) => (
            <mesh key={i} position={[0, Math.cos(ang) * 1.44, Math.sin(ang) * 1.44]} rotation={[ang, 0, 0]}>
              <boxGeometry args={[2.86, 0.14, 0.045]} />
              <meshStandardMaterial
                color="#7dd3fc"
                emissive={motorShell.emissive}
                emissiveIntensity={motorShell.emissiveIntensity}
                transparent
                opacity={0.55}
              />
              <Edges color={motorShell.edgeColor} threshold={30} />
            </mesh>
          ))}

          {/* Exposed Stator Copper/Cyan Windings inside Cutaway */}
          {[-0.85, 0, 0.85].map((sx, i) => (
            <mesh key={i} position={[sx, 0, 0]} rotation={[0, Math.PI / 2, 0]}>
              <torusGeometry args={[0.98, 0.14, 14, 32]} />
              <meshStandardMaterial
                color="#f59e0b"
                emissive="#22e5a8"
                emissiveIntensity={0.35 + Math.min(0.6, (Number(motorCurrent) || 12) * 0.025)}
                transparent
                opacity={0.78}
              />
            </mesh>
          ))}

          {/* Spinning Laminated Rotor Core */}
          <group ref={rotorRef}>
            <mesh rotation={[0, 0, Math.PI / 2]}>
              <cylinderGeometry args={[0.68, 0.68, 2.25, 20]} />
              <meshStandardMaterial color="#38bdf8" emissive="#0ea5e9" emissiveIntensity={0.55} transparent opacity={0.65} />
              <Edges color="#bae6fd" threshold={20} />
            </mesh>
          </group>

          {/* Top Electrical Junction / Terminal Box */}
          <mesh position={[0.1, 1.38, 0.82]}>
            <boxGeometry args={[1.05, 0.88, 0.88]} />
            <meshStandardMaterial {...motorShell} />
            <Edges color={motorShell.edgeColor} threshold={18} />
          </mesh>
        </group>

        {/* 6. VOLUMETRIC FLUID & EXHAUST PARTICLE STREAMS */}
        <FlowParticles axis="suction" color="#38bdf8" count={110} paused={paused} rateScale={flowFactor} />
        <FlowParticles axis="discharge" color="#22d3ee" count={85} paused={paused} rateScale={flowFactor} />
        <FlowParticles axis="exhaust" color={motorShell.edgeColor} count={95} paused={paused} rateScale={speedFactor} />
      </group>
    </>
  );
}

function HudTelemetryCard({ title, value, unit, accent = '#22e5a8', values = [], seed = 1, chartMode = 'bars', style }) {
  return (
    <article
      className="twin-hud-card"
      style={{
        border: `1px solid ${accent}66`,
        boxShadow: `0 0 18px ${accent}22, inset 0 0 12px rgba(56, 189, 248, 0.08)`,
        ...style,
      }}
    >
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 4 }}>
        <span style={{ color: '#cbd5e1', fontSize: '0.74rem', fontWeight: 600, letterSpacing: '0.03em' }}>
          {title}
        </span>
        <span style={{ width: 26, height: 3, borderRadius: 2, backgroundColor: accent }} aria-hidden="true" />
      </div>

      <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', gap: 10 }}>
        <div className="mono" style={{ color: '#f8fafc', fontWeight: 700, fontSize: '1.15rem', lineHeight: 1.1 }}>
          {typeof value === 'number' && Number.isFinite(value) ? value.toFixed(1) : value ?? '—'}
          <span style={{ marginLeft: 4, fontSize: '0.76rem', color: '#94a3b8', fontWeight: 500 }}>{unit}</span>
        </div>
        <LiveSparkBars values={values} fallbackSeed={seed} color={accent} mode={chartMode} />
      </div>
    </article>
  );
}

function RadialHealthGauge({ health = 0.97, color = '#22e5a8' }) {
  const pct = Math.max(0, Math.min(100, Math.round((Number(health) || 0) * 100)));
  const r = 21;
  const c = 2 * Math.PI * r;
  const offset = c * (1 - pct / 100);
  return (
    <svg width="54" height="54" viewBox="0 0 54 54" aria-label={`Subsystem health ${pct}%`}>
      <circle cx="27" cy="27" r={r} fill="none" stroke="rgba(148, 163, 184, 0.2)" strokeWidth="4.5" />
      <circle
        cx="27"
        cy="27"
        r={r}
        fill="none"
        stroke={color}
        strokeWidth="4.5"
        strokeLinecap="round"
        strokeDasharray={c}
        strokeDashoffset={offset}
        transform="rotate(-90 27 27)"
      />
      <text x="27" y="31" textAnchor="middle" fill="#f8fafc" fontSize="11.5" fontWeight="700" fontFamily="monospace">
        {pct}%
      </text>
    </svg>
  );
}

export function PumpSchematic({
  components = [],
  telemetry = {},
  history = [],
  status = 'normal',
  rootCause = null,
  selectedId = null,
  onSelect,
}) {
  const [internalSelected, setInternalSelected] = useState('motor');
  const [motionPaused, setMotionPaused] = useState(() => {
    if (typeof window !== 'undefined' && typeof window.matchMedia === 'function') {
      return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    }
    return false;
  });

  const activeId = selectedId || rootCause || internalSelected || 'motor';
  const handleSelect = (id) => {
    setInternalSelected(id);
    onSelect?.(id);
  };

  const componentMap = useMemo(() => {
    const map = {};
    (components || []).forEach((c) => {
      if (c?.id) map[c.id] = c;
    });
    return map;
  }, [components]);

  const anchorRefs = useRef({
    suction: { line: null, dot: null },
    discharge: { line: null, dot: null },
    bearings: { line: null, dot: null },
    motor: { line: null, dot: null },
  });

  const overallPalette = STATUS_PALETTE[status] || STATUS_PALETTE.normal;
  const impellerPalette = STATUS_PALETTE[componentMap.impeller?.status || status] || overallPalette;
  const casingPalette = STATUS_PALETTE[componentMap.casing?.status || status] || overallPalette;
  const bearingPalette = STATUS_PALETTE[componentMap.bearings?.status || status] || overallPalette;
  const motorPalette = STATUS_PALETTE[componentMap.motor?.status || status] || overallPalette;

  const suctionVal = telemetry.suction_pressure_bar ?? 1.9;
  const dischargeVal = telemetry.discharge_pressure_bar ?? 8.7;
  const bearingVal = telemetry.bearing_temp_c ?? 44.4;
  const motorCurrentVal = telemetry.motor_current_a ?? 12.3;

  const suctionHist = useMemo(() => history.map((h) => h?.telemetry?.suction_pressure_bar), [history]);
  const dischargeHist = useMemo(() => history.map((h) => h?.telemetry?.discharge_pressure_bar), [history]);
  const bearingHist = useMemo(() => history.map((h) => h?.telemetry?.bearing_temp_c), [history]);
  const motorHist = useMemo(() => history.map((h) => h?.telemetry?.motor_current_a), [history]);

  const activeMeta = PUMP_SUBSYSTEMS.find((s) => s.id === activeId) || PUMP_SUBSYSTEMS[4];
  const activeState = componentMap[activeMeta.id] || { health: 0.97, status: 'normal' };
  const activePalette = STATUS_PALETTE[activeState.status] || STATUS_PALETTE.normal;
  const activePct = Math.round((Number(activeState.health) || 0.97) * 100);

  return (
    <section className="card tf-hud-card twin-hero-card" aria-label="Pump Digital Twin 3D Inspector">
      <div className="twin-hero-top">
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <span
            style={{
              fontSize: '0.78rem',
              letterSpacing: '0.14em',
              fontWeight: 700,
              color: '#94a8c4',
              textTransform: 'uppercase',
            }}
          >
            PUMP DIGITAL TWIN
          </span>
          <span className={`pill ${status}`} style={{ padding: '2px 9px', fontSize: '0.72rem' }}>
            <span className="dot" aria-hidden="true" />
            {overallPalette.badge}
          </span>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <span style={{ fontSize: '0.82rem', color: '#cbd5e1' }}>
            Inspecting: <strong style={{ color: '#38bdf8' }}>{activeMeta.label}</strong>
          </span>
          <button
            type="button"
            className="btn"
            style={{ padding: '4px 10px', minBlockSize: 28, fontSize: '0.75rem' }}
            onClick={() => setMotionPaused((p) => !p)}
          >
            {motionPaused ? 'Resume 3D Motion' : 'Pause 3D Motion'}
          </button>
        </div>
      </div>

      {/* 3D Holographic Viewport + Projected Leader Lines + Floating HUD Cards */}
      <div className="twin-stage" role="img" aria-label="Holographic 3D centrifugal pump visualization">
        <svg
          viewBox="0 0 1000 480"
          preserveAspectRatio="none"
          aria-hidden="true"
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
            ref={(el) => {
              anchorRefs.current.suction.line = el;
            }}
            points={`${CARD_ORIGINS.suction.x1},${CARD_ORIGINS.suction.y1} ${CARD_ORIGINS.suction.elbowX},${CARD_ORIGINS.suction.y1} ${DEFAULT_ANCHORS.suction.x},${DEFAULT_ANCHORS.suction.y}`}
            fill="none"
            stroke={impellerPalette.accent}
            strokeWidth="1.8"
            strokeOpacity="0.82"
          />
          <circle
            ref={(el) => {
              anchorRefs.current.suction.dot = el;
            }}
            cx={DEFAULT_ANCHORS.suction.x}
            cy={DEFAULT_ANCHORS.suction.y}
            r="4.5"
            fill={impellerPalette.accent}
          />

          <polyline
            ref={(el) => {
              anchorRefs.current.discharge.line = el;
            }}
            points={`${CARD_ORIGINS.discharge.x1},${CARD_ORIGINS.discharge.y1} ${CARD_ORIGINS.discharge.elbowX},${CARD_ORIGINS.discharge.y1} ${DEFAULT_ANCHORS.discharge.x},${DEFAULT_ANCHORS.discharge.y}`}
            fill="none"
            stroke={casingPalette.accent === '#22e5a8' ? '#38bdf8' : casingPalette.accent}
            strokeWidth="1.8"
            strokeOpacity="0.82"
          />
          <circle
            ref={(el) => {
              anchorRefs.current.discharge.dot = el;
            }}
            cx={DEFAULT_ANCHORS.discharge.x}
            cy={DEFAULT_ANCHORS.discharge.y}
            r="4.5"
            fill={casingPalette.accent === '#22e5a8' ? '#38bdf8' : casingPalette.accent}
          />

          <polyline
            ref={(el) => {
              anchorRefs.current.bearings.line = el;
            }}
            points={`${CARD_ORIGINS.bearings.x1},${CARD_ORIGINS.bearings.y1} ${CARD_ORIGINS.bearings.elbowX},${CARD_ORIGINS.bearings.y1} ${DEFAULT_ANCHORS.bearings.x},${DEFAULT_ANCHORS.bearings.y}`}
            fill="none"
            stroke={bearingPalette.accent}
            strokeWidth="1.8"
            strokeOpacity="0.82"
          />
          <circle
            ref={(el) => {
              anchorRefs.current.bearings.dot = el;
            }}
            cx={DEFAULT_ANCHORS.bearings.x}
            cy={DEFAULT_ANCHORS.bearings.y}
            r="4.5"
            fill={bearingPalette.accent}
          />

          <polyline
            ref={(el) => {
              anchorRefs.current.motor.line = el;
            }}
            points={`${CARD_ORIGINS.motor.x1},${CARD_ORIGINS.motor.y1} ${CARD_ORIGINS.motor.elbowX},${CARD_ORIGINS.motor.y1} ${DEFAULT_ANCHORS.motor.x},${DEFAULT_ANCHORS.motor.y}`}
            fill="none"
            stroke={motorPalette.accent}
            strokeWidth="1.8"
            strokeOpacity="0.82"
          />
          <circle
            ref={(el) => {
              anchorRefs.current.motor.dot = el;
            }}
            cx={DEFAULT_ANCHORS.motor.x}
            cy={DEFAULT_ANCHORS.motor.y}
            r="4.5"
            fill={motorPalette.accent}
          />
        </svg>

        <HudTelemetryCard
          title="Suction pressure"
          value={suctionVal}
          unit="bar"
          accent={impellerPalette.accent}
          values={suctionHist}
          seed={1.4}
          style={{ top: 54, left: 22 }}
        />
        <HudTelemetryCard
          title="Discharge pressure"
          value={dischargeVal}
          unit="bar"
          accent={casingPalette.accent === '#22e5a8' ? '#38bdf8' : casingPalette.accent}
          values={dischargeHist}
          seed={3.1}
          style={{ top: 24, left: '50%' }}
        />
        <HudTelemetryCard
          title="Bearing temperature"
          value={bearingVal}
          unit="°C"
          accent={bearingPalette.accent}
          values={bearingHist}
          chartMode="line"
          seed={5.2}
          style={{ top: 150, right: 24 }}
        />
        <HudTelemetryCard
          title="Motor current"
          value={motorCurrentVal}
          unit="A"
          accent={motorPalette.accent}
          values={motorHist}
          seed={7.7}
          style={{ bottom: 32, right: 26 }}
        />

        <Canvas camera={{ position: [-5.2, 2.35, 8.7], fov: 37 }} dpr={[1, 2]}>
          <ambientLight intensity={0.48} color="#7dd3fc" />
          <hemisphereLight args={['#38bdf8', '#061529', 0.65]} />
          <directionalLight position={[5, 8, 6]} intensity={1.7} color="#e0f2fe" />
          <pointLight position={[-5, 2, 4]} intensity={11} color="#38bdf8" />
          <pointLight position={[5, 1.5, 3]} intensity={10} color={motorPalette.glow} />

          <Suspense fallback={<Html center><div className="spinner" /></Html>}>
            <BlueprintFloor />
            <HolographicPumpAssembly
              componentMap={componentMap}
              selectedId={activeMeta.id}
              rootCause={rootCause}
              onSelect={handleSelect}
              rpm={telemetry.speed_rpm ?? 2900}
              bearingTemp={bearingVal}
              flowRate={telemetry.flow_m3h ?? 135}
              motorCurrent={motorCurrentVal}
              paused={motionPaused}
              anchorRefs={anchorRefs}
            />
          </Suspense>

          <OrbitControls
            enablePan={false}
            enableZoom={true}
            enableDamping={true}
            dampingFactor={0.07}
            minDistance={6.2}
            maxDistance={15.5}
            maxPolarAngle={Math.PI * 0.48}
            target={[0.25, 0.12, 0]}
          />
        </Canvas>
      </div>

      {/* 5 Interactive Component Selector Pills */}
      <div className="twin-pill-row" role="tablist" aria-label="Pump subsystem selector">
        {PUMP_SUBSYSTEMS.map((comp) => {
          const isSelected = comp.id === activeMeta.id;
          return (
            <button
              key={comp.id}
              type="button"
              role="tab"
              aria-selected={isSelected}
              onClick={() => handleSelect(comp.id)}
              className={`twin-comp-pill${isSelected ? ' tf-pill-active' : ''}`}
            >
              {comp.label}
            </button>
          );
        })}
      </div>

      {/* Bottom Active Subsystem Inspector Strip */}
      <div className="tf-hud-card twin-inspector-bar" data-testid="subsystem-inspector">
        <div style={{ flex: '1 1 340px' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 4 }}>
            <strong style={{ fontSize: '1rem', color: '#f8fafc' }}>{activeMeta.label}</strong>
            <span className="muted" style={{ fontSize: '0.75rem' }}>
              Click any 3D component or pill above to inspect
            </span>
          </div>
          <p style={{ margin: '0 0 6px', fontSize: '0.84rem', color: '#cbd5e1' }}>{activeMeta.desc}</p>
          <div style={{ fontSize: '0.78rem', color: '#94a8c4' }}>
            <strong style={{ color: '#e2e8f0' }}>Primary signals:</strong> {activeMeta.signals}
          </div>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
          <RadialHealthGauge health={activeState.health ?? 0.97} color={activePalette.accent} />
          <span
            className="pill"
            style={{
              backgroundColor: `${activePalette.accent}1f`,
              color: activePalette.accent,
              border: `1px solid ${activePalette.accent}66`,
              fontFamily: 'var(--mono)',
            }}
          >
            {activePalette.badge} · {activePct}%
          </span>
        </div>
      </div>
    </section>
  );
}

export default PumpSchematic;
