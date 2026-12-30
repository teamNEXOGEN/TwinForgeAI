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
  bearings: new THREE.Vector3(1.15, 0.42, 0.38),
  motor: new THREE.Vector3(3.35, 0.38, 1.56),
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

const BlueprintFloor = React.memo(function BlueprintFloor() {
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
});

const BoltFlange = React.memo(function BoltFlange({ position, rotation = [0, 0, 0], radius = 1.05, bolts = 8, shellProps, edgeColor = '#7dd3fc' }) {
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
});

class WebGLErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false };
  }

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  componentDidCatch() {
    this.props.onError?.();
  }

  render() {
    if (this.state.hasError) {
      return this.props.fallback;
    }
    return this.props.children;
  }
}

function PumpPidFallbackSvg({ componentMap, activeId, onSelect, telemetry, tripped, overallPalette }) {
  const tone = (id) => STATUS_PALETTE[componentMap[id]?.status || 'normal']?.accent || overallPalette.accent;
  const pct = (id) => (componentMap[id]?.health != null ? `${Math.round(componentMap[id].health * 100)}%` : '–');
  const fmtVal = (v, digits = 1) => (typeof v === 'number' && Number.isFinite(v) ? v.toFixed(digits) : '–');

  return (
    <div
      data-testid="pump-2d-pid"
      style={{
        width: '100%',
        height: '100%',
        display: 'grid',
        placeItems: 'center',
        padding: 16,
      }}
    >
      <svg viewBox="0 0 860 360" style={{ width: '100%', maxWidth: 820, height: 'auto' }} aria-label="2D Centrifugal Pump P&ID Schematic">
        <defs>
          <marker id="flowArrow" markerWidth="8" markerHeight="8" refX="6" refY="4" orient="auto">
            <path d="M0,0 L8,4 L0,8 Z" fill="#38bdf8" />
          </marker>
        </defs>
        {/* Piping: Suction -> Impeller -> Vertical Discharge */}
        <line x1="30" y1="215" x2="175" y2="215" stroke="#38bdf8" strokeWidth="6" strokeDasharray={tripped ? '4 4' : '12 6'} markerEnd="url(#flowArrow)" />
        <line x1="250" y1="145" x2="250" y2="45" stroke="#22d3ee" strokeWidth="6" strokeDasharray={tripped ? '4 4' : '12 6'} markerEnd="url(#flowArrow)" />
        <text x="36" y="198" fill="#94a3b8" fontSize="13">Suction {fmtVal(telemetry.suction_pressure_bar, 2)} bar</text>
        <text x="266" y="68" fill="#94a3b8" fontSize="13">Discharge {fmtVal(telemetry.discharge_pressure_bar, 2)} bar · {fmtVal(telemetry.flow_m3h, 0)} m³/h</text>

        {/* Drive Shaft */}
        <rect x="260" y="207" width="320" height="16" rx="4" fill="#64748b" />

        {/* Casing / Volute */}
        <g style={{ cursor: 'pointer' }} onClick={() => onSelect('casing')}>
          <circle cx="250" cy="215" r="76" fill="rgba(14, 116, 144, 0.25)" stroke={tone('casing')} strokeWidth={activeId === 'casing' ? 4 : 2.2} />
          <text x="250" y="312" textAnchor="middle" fill={tone('casing')} fontSize="13" fontWeight="600">Volute Casing ({pct('casing')})</text>
        </g>

        {/* Impeller */}
        <g style={{ cursor: 'pointer' }} onClick={() => onSelect('impeller')}>
          <circle cx="250" cy="215" r="46" fill="rgba(56, 189, 248, 0.22)" stroke={tone('impeller')} strokeWidth={activeId === 'impeller' ? 4 : 2} />
          <path d="M250 175 L250 255 M210 215 L290 215 M222 187 L278 243 M278 187 L222 243" stroke={tone('impeller')} strokeWidth="2.5" />
          <text x="155" y="135" fill={tone('impeller')} fontSize="13" fontWeight="600">Impeller ({pct('impeller')})</text>
        </g>

        {/* Mechanical Seal */}
        <g style={{ cursor: 'pointer' }} onClick={() => onSelect('seal')}>
          <rect x="338" y="182" width="36" height="66" rx="6" fill="rgba(15, 23, 42, 0.85)" stroke={tone('seal')} strokeWidth={activeId === 'seal' ? 3.5 : 2} />
          <text x="356" y="168" textAnchor="middle" fill={tone('seal')} fontSize="12" fontWeight="600">Seal ({pct('seal')})</text>
        </g>

        {/* Shaft Bearings */}
        <g style={{ cursor: 'pointer' }} onClick={() => onSelect('bearings')}>
          <rect x="415" y="172" width="95" height="86" rx="8" fill="rgba(15, 23, 42, 0.85)" stroke={tone('bearings')} strokeWidth={activeId === 'bearings' ? 3.5 : 2} />
          <circle cx="438" cy="215" r="14" fill="none" stroke={tone('bearings')} strokeWidth="2.2" />
          <circle cx="486" cy="215" r="14" fill="none" stroke={tone('bearings')} strokeWidth="2.2" />
          <text x="462" y="280" textAnchor="middle" fill={tone('bearings')} fontSize="13" fontWeight="600">
            Bearings ({pct('bearings')}) · {fmtVal(telemetry.bearing_temp_c, 1)} °C
          </text>
        </g>

        {/* Drive Motor */}
        <g style={{ cursor: 'pointer' }} onClick={() => onSelect('motor')}>
          <rect x="570" y="140" width="220" height="150" rx="14" fill="rgba(13, 38, 69, 0.72)" stroke={tone('motor')} strokeWidth={activeId === 'motor' ? 4 : 2.5} />
          {[160, 180, 200, 220, 240, 260].map((ry) => (
            <line key={ry} x1="590" y1={ry} x2="770" y2={ry} stroke={tone('motor')} strokeOpacity="0.45" strokeWidth="2" />
          ))}
          <text x="680" y="210" textAnchor="middle" fill="#f8fafc" fontSize="16" fontWeight="700">Drive Motor ({pct('motor')})</text>
          <text x="680" y="236" textAnchor="middle" fill="#cbd5e1" fontSize="13">
            {fmtVal(telemetry.motor_current_a, 1)} A · {fmtVal(telemetry.speed_rpm, 0)} RPM
          </text>
        </g>
      </svg>
    </div>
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
  const fanRef = useRef();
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
      return { color: pal.accent, glow: pal.glow, emissiveIntensity: active ? 1.28 : 0.72 };
    }
    return {
      color: active ? '#5eead4' : fallbackColor,
      glow: active ? '#22e5a8' : '#0ea5e9',
      emissiveIntensity: active ? 1.05 : 0.24,
    };
  };

  const makeShell = (id, baseOpacity = 0.34, fallbackColor = '#38bdf8') => {
    const tone = toneFor(id, fallbackColor);
    const active = selectedId === id || hoveredId === id;
    return {
      color: active ? '#13557a' : '#0d2645',
      emissive: tone.glow,
      emissiveIntensity: tone.emissiveIntensity,
      transparent: true,
      opacity: active ? Math.min(0.64, baseOpacity + 0.18) : Math.max(0.22, baseOpacity - 0.05),
      roughness: 0.2,
      metalness: 0.75,
      edgeColor: tone.color,
    };
  };

  const casingShell = makeShell('casing', 0.3, '#38bdf8');
  const impellerTone = toneFor('impeller', '#67e8f9');
  const sealShell = makeShell('seal', 0.34, '#38bdf8');
  const bearingTone = toneFor('bearings', '#fbbf24');
  const motorShell = makeShell('motor', 0.32, '#38bdf8');

  const speedFactor = paused ? 0 : (rpm != null ? Math.max(0.2, Number(rpm) / 2900) : 1);
  const flowFactor = flowRate != null ? Math.max(0.35, Math.min(1.6, Number(flowRate) / 135)) : 1;
  const bearingHeatGlow = bearingTemp != null ? Math.min(1.8, 0.7 + Math.max(0, Number(bearingTemp) - 42) * 0.045) : 0.7;

  useFrame((_, delta) => {
    const dt = Math.min(delta, 0.05) * speedFactor * 7.2;
    if (impellerRef.current) impellerRef.current.rotation.x += dt;
    if (shaftRef.current) shaftRef.current.rotation.x += dt;
    if (rotorRef.current) rotorRef.current.rotation.x += dt;
    if (fanRef.current) fanRef.current.rotation.x += dt;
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
  const motorFinAngles = useMemo(() => {
    const angles = [];
    const total = 32;
    for (let i = 0; i < total; i += 1) {
      const a = (i / total) * Math.PI * 2;
      // Leave clearance for bottom skid feet (near PI) and side terminal box (near PI/2)
      const nearBottom = Math.abs(Math.sin(a)) < 0.42 && Math.cos(a) < 0;
      const nearTerminalBox = a > Math.PI * 0.28 && a < Math.PI * 0.62;
      if (!nearBottom && !nearTerminalBox) angles.push(a);
    }
    return angles;
  }, []);
  const statorCoilAngles = useMemo(() => Array.from({ length: 18 }, (_, i) => (i / 18) * Math.PI * 2), []);
  const endShieldSpokes = useMemo(() => Array.from({ length: 6 }, (_, i) => (i / 6) * Math.PI * 2), []);
  const fanBladeAngles = useMemo(() => Array.from({ length: 8 }, (_, i) => (i / 8) * Math.PI * 2), []);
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

        {/* 5. FINNED TEFC INDUCTION DRIVE MOTOR (DE Cutaway + Stator Coils + Ribbed Frame + Terminal Box + NDE Fan Cowl) */}
        <group position={[3.35, 0.2, 0]} {...interactiveProps('motor')}>
          {/* Stepped Cast Motor Mounting Feet & Gusset Brackets */}
          {[-0.98, 0.98].map((fx, fi) => (
            <group key={fi} position={[fx, -1.36, 0]}>
              <mesh position={[0, -0.09, 0]}>
                <boxGeometry args={[0.62, 0.14, 2.28]} />
                <meshStandardMaterial {...motorShell} />
                <Edges color={motorShell.edgeColor} threshold={18} />
              </mesh>
              {[-0.86, 0.86].map((fz, zi) => (
                <group key={zi} position={[0, 0.12, fz]}>
                  <mesh>
                    <boxGeometry args={[0.42, 0.32, 0.28]} />
                    <meshStandardMaterial {...motorShell} />
                    <Edges color={motorShell.edgeColor} threshold={20} />
                  </mesh>
                  <mesh position={[0, -0.1, zi === 0 ? -0.14 : 0.14]}>
                    <cylinderGeometry args={[0.065, 0.065, 0.12, 6]} />
                    <meshStandardMaterial color="#bae6fd" emissive={motorShell.edgeColor} emissiveIntensity={0.65} />
                  </mesh>
                </group>
              ))}
            </group>
          ))}

          {/* Full Translucent Stator Barrel & Machined End Rings */}
          <mesh rotation={[0, 0, Math.PI / 2]}>
            <cylinderGeometry args={[1.28, 1.28, 2.65, 40, 1, true]} />
            <meshStandardMaterial {...motorShell} opacity={0.28} side={THREE.DoubleSide} />
            <Edges color={motorShell.edgeColor} threshold={22} />
          </mesh>
          {[-1.32, 1.32].map((rx, i) => (
            <mesh key={i} position={[rx, 0, 0]} rotation={[0, Math.PI / 2, 0]}>
              <torusGeometry args={[1.32, 0.07, 14, 40]} />
              <meshStandardMaterial {...motorShell} opacity={0.65} />
              <Edges color={motorShell.edgeColor} threshold={20} />
            </mesh>
          ))}

          {/* 22+ Dense Longitudinal TEFC Cooling Fins Wrapping Stator Frame */}
          {motorFinAngles.map((ang, i) => (
            <mesh key={i} position={[0, Math.cos(ang) * 1.4, Math.sin(ang) * 1.4]} rotation={[ang, 0, 0]}>
              <boxGeometry args={[2.56, 0.16, 0.036]} />
              <meshStandardMaterial
                color="#7dd3fc"
                emissive={motorShell.emissive}
                emissiveIntensity={motorShell.emissiveIntensity}
                transparent
                opacity={0.58}
              />
              <Edges color={motorShell.edgeColor} threshold={28} />
            </mesh>
          ))}

          {/* Top Forged Lifting Eyebolt & Pad (12 o'clock) */}
          <group position={[0, 1.48, 0]}>
            <mesh position={[0, -0.06, 0]}>
              <cylinderGeometry args={[0.14, 0.18, 0.12, 16]} />
              <meshStandardMaterial {...motorShell} />
            </mesh>
            <mesh position={[0, 0.12, 0]} rotation={[0, Math.PI / 2, 0]}>
              <torusGeometry args={[0.15, 0.045, 12, 24]} />
              <meshStandardMaterial color="#bae6fd" emissive={motorShell.edgeColor} emissiveIntensity={0.65} metalness={0.8} />
            </mesh>
          </group>

          {/* Drive-End (DE) Stepped Front End-Shield with Cutaway Spoke Windows (-X facing shaft) */}
          <group position={[-1.4, 0, 0]}>
            <mesh rotation={[0, Math.PI / 2, 0]}>
              <torusGeometry args={[1.22, 0.12, 16, 40]} />
              <meshStandardMaterial {...motorShell} opacity={0.55} />
              <Edges color={motorShell.edgeColor} threshold={20} />
            </mesh>
            <mesh position={[-0.08, 0, 0]} rotation={[0, 0, Math.PI / 2]}>
              <cylinderGeometry args={[0.52, 0.56, 0.22, 28]} />
              <meshStandardMaterial {...motorShell} opacity={0.58} />
              <Edges color={motorShell.edgeColor} threshold={20} />
            </mesh>
            <mesh position={[-0.2, 0, 0]} rotation={[0, Math.PI / 2, 0]}>
              <torusGeometry args={[0.36, 0.055, 12, 28]} />
              <meshStandardMaterial color={bearingTone.color} emissive={bearingTone.glow} emissiveIntensity={bearingHeatGlow} />
            </mesh>
            {endShieldSpokes.map((ang, i) => (
              <mesh
                key={i}
                position={[-0.02, Math.cos(ang) * 0.86, Math.sin(ang) * 0.86]}
                rotation={[ang, 0, 0]}
              >
                <boxGeometry args={[0.12, 0.66, 0.11]} />
                <meshStandardMaterial {...motorShell} opacity={0.62} />
                <Edges color={motorShell.edgeColor} threshold={20} />
              </mesh>
            ))}
          </group>

          {/* Glowing Copper/Amber Stator End-Turn Coil Loops & Internal Laminated Core */}
          <group>
            {[-1.12, 1.05].map((cx, ci) => (
              <group key={ci} position={[cx, 0, 0]}>
                {statorCoilAngles.map((ang, i) => (
                  <mesh
                    key={i}
                    position={[0, Math.cos(ang) * 0.94, Math.sin(ang) * 0.94]}
                    rotation={[ang, Math.PI / 2, 0]}
                  >
                    <torusGeometry args={[0.13, 0.045, 10, 18]} />
                    <meshStandardMaterial
                      color="#fb923c"
                      emissive="#f59e0b"
                      emissiveIntensity={0.65 + (motorCurrent != null ? Math.min(0.8, Number(motorCurrent) * 0.035) : 0.4)}
                      transparent
                      opacity={0.9}
                    />
                  </mesh>
                ))}
              </group>
            ))}
            {/* Internal Laminated Stator Core Rings */}
            {[-0.65, -0.22, 0.22, 0.65].map((sx, i) => (
              <mesh key={i} position={[sx, 0, 0]} rotation={[0, Math.PI / 2, 0]}>
                <torusGeometry args={[0.98, 0.09, 12, 32]} />
                <meshStandardMaterial
                  color="#38bdf8"
                  emissive="#0ea5e9"
                  emissiveIntensity={0.35 + (motorCurrent != null ? Math.min(0.45, Number(motorCurrent) * 0.02) : 0.2)}
                  transparent
                  opacity={0.55}
                />
              </mesh>
            ))}
          </group>

          {/* Spinning Laminated Rotor Core inside Stator */}
          <group ref={rotorRef}>
            <mesh rotation={[0, 0, Math.PI / 2]}>
              <cylinderGeometry args={[0.66, 0.66, 2.25, 20]} />
              <meshStandardMaterial color="#38bdf8" emissive="#0ea5e9" emissiveIntensity={0.5} transparent opacity={0.62} />
              <Edges color="#bae6fd" threshold={20} />
            </mesh>
          </group>

          {/* Camera-Facing Side Industrial Terminal / Junction Box with Bolts & Conduit */}
          <group position={[0.02, 0.22, 1.38]} rotation={[0.22, 0, 0]}>
            {/* Pedestal Throat */}
            <mesh position={[0, 0, -0.2]}>
              <boxGeometry args={[0.72, 0.66, 0.34]} />
              <meshStandardMaterial {...motorShell} opacity={0.55} />
              <Edges color={motorShell.edgeColor} threshold={18} />
            </mesh>
            {/* Main Enclosure */}
            <mesh>
              <boxGeometry args={[1.04, 0.92, 0.52]} />
              <meshStandardMaterial {...motorShell} opacity={0.48} />
              <Edges color={motorShell.edgeColor} threshold={18} />
            </mesh>
            {/* Recessed Cover Plate */}
            <mesh position={[0, 0, 0.28]}>
              <boxGeometry args={[0.84, 0.72, 0.06]} />
              <meshStandardMaterial color="#0c2646" emissive={motorShell.emissive} emissiveIntensity={0.45} transparent opacity={0.78} />
              <Edges color={motorShell.edgeColor} threshold={18} />
            </mesh>
            {/* 4 Corner Cover Hex Bolts */}
            {[[-0.34, 0.28], [0.34, 0.28], [-0.34, -0.28], [0.34, -0.28]].map(([bx, by], i) => (
              <mesh key={i} position={[bx, by, 0.32]} rotation={[Math.PI / 2, 0, 0]}>
                <cylinderGeometry args={[0.036, 0.036, 0.05, 6]} />
                <meshStandardMaterial color="#e0f2fe" emissive={motorShell.edgeColor} emissiveIntensity={0.6} />
              </mesh>
            ))}
            {/* Central Telemetry Probe Ring */}
            <mesh position={[0, 0, 0.33]}>
              <torusGeometry args={[0.14, 0.03, 12, 24]} />
              <meshStandardMaterial color={motorShell.edgeColor} emissive={motorShell.emissive} emissiveIntensity={1.2} />
            </mesh>
            {/* Bottom Cable Gland & Conduit Drop */}
            <mesh position={[-0.18, -0.58, 0.06]}>
              <cylinderGeometry args={[0.09, 0.11, 0.28, 14]} />
              <meshStandardMaterial color="#7dd3fc" emissive="#0ea5e9" emissiveIntensity={0.5} />
              <Edges color="#bae6fd" threshold={20} />
            </mesh>
          </group>

          {/* Rear Non-Drive-End (NDE) Domed Cooling Fan Cowl & Louver Grille (+X) */}
          <group position={[1.65, 0, 0]}>
            <mesh rotation={[0, 0, Math.PI / 2]}>
              <cylinderGeometry args={[1.22, 1.35, 0.64, 36, 1, true]} />
              <meshStandardMaterial {...motorShell} opacity={0.42} side={THREE.DoubleSide} />
              <Edges color={motorShell.edgeColor} threshold={22} />
            </mesh>
            <mesh position={[0.32, 0, 0]} rotation={[0, 0, -Math.PI / 2]} scale={[1, 0.38, 1]}>
              <sphereGeometry args={[1.22, 32, 18, 0, Math.PI * 2, 0, Math.PI * 0.5]} />
              <meshStandardMaterial {...motorShell} opacity={0.35} side={THREE.DoubleSide} />
              <Edges color={motorShell.edgeColor} threshold={24} />
            </mesh>
            {/* Intake Grille Concentric Rings */}
            {[0.38, 0.68, 0.96].map((gr, i) => (
              <mesh key={i} position={[0.42 + (2 - i) * 0.06, 0, 0]} rotation={[0, Math.PI / 2, 0]}>
                <torusGeometry args={[gr, 0.025, 10, 32]} />
                <meshStandardMaterial color="#7dd3fc" emissive={motorShell.edgeColor} emissiveIntensity={0.65} />
              </mesh>
            ))}
            {/* Internal Spinning NDE Cooling Fan */}
            <group ref={fanRef} position={[0.04, 0, 0]}>
              {fanBladeAngles.map((ang, i) => (
                <mesh key={i} position={[0, Math.cos(ang) * 0.65, Math.sin(ang) * 0.65]} rotation={[ang, 0.4, 0]}>
                  <boxGeometry args={[0.16, 0.72, 0.04]} />
                  <meshStandardMaterial color="#22e5a8" emissive="#10b981" emissiveIntensity={0.75} transparent opacity={0.72} />
                </mesh>
              ))}
            </group>
          </group>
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
      <div
        style={{
          height: 3,
          width: '56%',
          borderRadius: 99,
          marginBottom: 6,
          background: `linear-gradient(90deg, ${accent}, #38bdf8)`,
        }}
        aria-hidden="true"
      />
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 4 }}>
        <span style={{ color: '#cbd5e1', fontSize: '0.74rem', fontWeight: 600, letterSpacing: '0.03em' }}>
          {title}
        </span>
      </div>

      <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', gap: 10 }}>
        <div className="mono" style={{ color: '#f8fafc', fontWeight: 700, fontSize: '1.18rem', lineHeight: 1.1 }}>
          {typeof value === 'number' && Number.isFinite(value) ? value.toFixed(1) : value ?? '—'}
          <span style={{ marginLeft: 4, fontSize: '0.76rem', color: '#94a3b8', fontWeight: 500 }}>{unit}</span>
        </div>
        <LiveSparkBars values={values} fallbackSeed={seed} color={accent} mode={chartMode} />
      </div>
    </article>
  );
}

function RadialHealthGauge({ health = null, color = '#22e5a8' }) {
  const hasVal = typeof health === 'number' && Number.isFinite(health);
  const pct = hasVal ? Math.max(0, Math.min(100, Math.round(health * 100))) : null;
  const r = 21;
  const c = 2 * Math.PI * r;
  const offset = pct !== null ? c * (1 - pct / 100) : c;
  return (
    <svg width="54" height="54" viewBox="0 0 54 54" aria-label={pct !== null ? `Subsystem health ${pct}%` : 'Subsystem health unavailable'}>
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
        {pct !== null ? `${pct}%` : '–'}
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
  rulHours = null,
  rulReason = null,
  tripped = false,
  tripKind = 'trip',
  onSelect,
}) {
  const [internalSelected, setInternalSelected] = useState('motor');
  const [motionPaused, setMotionPaused] = useState(() => {
    if (typeof window !== 'undefined' && typeof window.matchMedia === 'function') {
      return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    }
    return false;
  });
  const [autoRotate, setAutoRotate] = useState(true);
  const [viewMode, setViewMode] = useState('3d');
  const [webglLost, setWebglLost] = useState(false);
  const [recoveryKey, setRecoveryKey] = useState(0);
  const show2D = viewMode === '2d' || webglLost;
  const toggleViewMode = () => {
    if (show2D) {
      setViewMode('3d');
      if (webglLost) {
        setWebglLost(false);
        setRecoveryKey((k) => k + 1);
      }
    } else {
      setViewMode('2d');
    }
  };
  // Sensor labels (the four floating cards + leader lines) are hidden by default so the pump is unobstructed.
  const [showLabels, setShowLabels] = useState(() => {
    try {
      return window.localStorage.getItem('tf.showLabels') === '1';
    } catch {
      return false;
    }
  });
  const toggleLabels = () =>
    setShowLabels((v) => {
      const next = !v;
      try {
        window.localStorage.setItem('tf.showLabels', next ? '1' : '0');
      } catch {
        /* storage unavailable: still works for this session */
      }
      return next;
    });
  const controlsRef = useRef(null);

  const handleResetView = () => {
    const ctrl = controlsRef.current;
    if (ctrl) {
      ctrl.object.position.set(-5.2, 2.35, 8.7);
      ctrl.target.set(0.25, 0.12, 0);
      ctrl.update();
    }
  };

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

  const suctionVal = telemetry.suction_pressure_bar ?? null;
  const dischargeVal = telemetry.discharge_pressure_bar ?? null;
  const bearingVal = telemetry.bearing_temp_c ?? null;
  const motorCurrentVal = telemetry.motor_current_a ?? null;

  const suctionHist = useMemo(() => history.map((h) => h?.telemetry?.suction_pressure_bar), [history]);
  const dischargeHist = useMemo(() => history.map((h) => h?.telemetry?.discharge_pressure_bar), [history]);
  const bearingHist = useMemo(() => history.map((h) => h?.telemetry?.bearing_temp_c), [history]);
  const motorHist = useMemo(() => history.map((h) => h?.telemetry?.motor_current_a), [history]);
  const vibrationHist = useMemo(() => history.map((h) => h?.telemetry?.vibration_mm_s), [history]);

  const activeMeta = PUMP_SUBSYSTEMS.find((s) => s.id === activeId) || PUMP_SUBSYSTEMS[4];
  const activeState = componentMap[activeMeta.id] || { health: null, status: 'normal' };
  const activePalette = STATUS_PALETTE[activeState.status] || STATUS_PALETTE.normal;
  const activePct = activeState.health != null && Number.isFinite(Number(activeState.health))
    ? Math.round(Number(activeState.health) * 100)
    : null;
  const rulP50 = typeof rulHours === 'number' ? rulHours : rulHours?.p50;
  const activeRulText = typeof rulP50 === 'number' && Number.isFinite(rulP50)
    ? `RUL: ${rulP50 >= 24 ? `${(rulP50 / 24).toFixed(1)} d` : `${rulP50.toFixed(1)} h`}`
    : (rulReason === 'healthy' ? 'RUL: Healthy, not estimable' : 'RUL: No trend yet');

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

        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
          <span style={{ fontSize: '0.82rem', color: '#cbd5e1', marginRight: 4 }}>
            Inspecting: <strong style={{ color: '#38bdf8' }}>{activeMeta.label}</strong>
          </span>
          <button
            type="button"
            className="btn"
            style={{ padding: '4px 10px', minBlockSize: 28, fontSize: '0.75rem' }}
            onClick={toggleLabels}
            aria-pressed={showLabels}
            data-testid="toggle-labels"
          >
            Show Labels: {showLabels ? 'ON' : 'OFF'}
          </button>
          <button
            type="button"
            className="btn"
            style={{ padding: '4px 10px', minBlockSize: 28, fontSize: '0.75rem' }}
            onClick={() => setAutoRotate((a) => !a)}
          >
            Auto-Orbit: {autoRotate ? 'ON' : 'OFF'}
          </button>
          <button
            type="button"
            className="btn"
            style={{ padding: '4px 10px', minBlockSize: 28, fontSize: '0.75rem' }}
            onClick={handleResetView}
          >
            Reset View
          </button>
          <button
            type="button"
            className="btn"
            style={{ padding: '4px 10px', minBlockSize: 28, fontSize: '0.75rem' }}
            onClick={() => setMotionPaused((p) => !p)}
          >
            {motionPaused ? 'Resume 3D Motion' : 'Pause 3D Motion'}
          </button>
          <button
            type="button"
            className="btn"
            style={{ padding: '4px 10px', minBlockSize: 28, fontSize: '0.75rem' }}
            onClick={toggleViewMode}
            data-testid="toggle-view-mode"
          >
            {!show2D ? '2D P&ID View' : '3D CAD View'}
          </button>
        </div>
      </div>

      {/* 3D Holographic Viewport + Projected Leader Lines + Floating HUD Cards */}
      <div className="twin-stage" role="img" aria-label="Holographic 3D centrifugal pump visualization">
        {tripped && (
          <div className="twin-tripped-badge" role="status" data-testid="pump-stopped-badge">
            PUMP STOPPED · {tripKind === 'shutdown' ? 'leak shutdown' : 'protection trip'}
          </div>
        )}
        {showLabels && !show2D && (
        <>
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
        </>
        )}

        {show2D && (
          <PumpPidFallbackSvg
            componentMap={componentMap}
            activeId={activeMeta.id}
            onSelect={handleSelect}
            telemetry={telemetry}
            tripped={tripped}
            overallPalette={overallPalette}
          />
        )}
        <div
          data-testid="pump-3d-canvas-wrap"
          style={{
            width: '100%',
            height: '100%',
            display: show2D ? 'none' : 'block',
          }}
        >
        <WebGLErrorBoundary
          key={recoveryKey}
          onError={() => setWebglLost(true)}
          fallback={
            <PumpPidFallbackSvg
              componentMap={componentMap}
              activeId={activeMeta.id}
              onSelect={handleSelect}
              telemetry={telemetry}
              tripped={tripped}
              overallPalette={overallPalette}
            />
          }
        >
        <Canvas
          camera={{ position: [-5.2, 2.35, 8.7], fov: 37 }}
          dpr={[1, 1.5]}
          onCreated={({ gl }) => {
            gl?.domElement?.addEventListener?.('webglcontextlost', (e) => {
              e.preventDefault();
              setWebglLost(true);
            });
            gl?.domElement?.addEventListener?.('webglcontextrestored', () => {
              setWebglLost(false);
            });
          }}
        >
          <ambientLight intensity={0.5} color="#7dd3fc" />
          <hemisphereLight args={['#38bdf8', '#061529', 0.65]} />
          <directionalLight position={[5, 8, 6]} intensity={1.7} color="#e0f2fe" />
          <pointLight position={[-5, 2, 4]} intensity={11} color="#38bdf8" />
          <pointLight position={[1.35, 0.35, 0.6]} intensity={4.8} color="#f59e0b" />
          <pointLight position={[5, 1.5, 3]} intensity={10} color={motorPalette.glow} />

          <Suspense fallback={<Html center><div className="spinner" /></Html>}>
            <BlueprintFloor />
            <HolographicPumpAssembly
              componentMap={componentMap}
              selectedId={activeMeta.id}
              rootCause={rootCause}
              onSelect={handleSelect}
              rpm={telemetry.speed_rpm ?? null}
              bearingTemp={bearingVal}
              flowRate={telemetry.flow_m3h ?? null}
              motorCurrent={motorCurrentVal}
              paused={motionPaused || tripped || show2D}
              anchorRefs={anchorRefs}
            />
          </Suspense>

          <OrbitControls
            ref={controlsRef}
            enablePan={false}
            enableZoom={true}
            enableDamping={true}
            dampingFactor={0.07}
            autoRotate={autoRotate && !motionPaused && !tripped && !show2D}
            autoRotateSpeed={0.55}
            minDistance={6.2}
            maxDistance={15.5}
            maxPolarAngle={Math.PI * 0.48}
            target={[0.25, 0.12, 0]}
          />
        </Canvas>
        </WebGLErrorBoundary>
        </div>
        <div
          style={{
            position: 'absolute',
            bottom: 10,
            left: 16,
            zIndex: 3,
            fontSize: '0.73rem',
            color: 'rgba(148, 163, 184, 0.78)',
            pointerEvents: 'none',
          }}
        >
          Drag to rotate · Scroll to zoom · Click 3D component or pills below
        </div>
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

        <div style={{ display: 'flex', alignItems: 'center', gap: 18, flexWrap: 'wrap' }}>
          <RadialHealthGauge health={activeState.health ?? null} color={activePalette.accent} />
          <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <span
                className="pill"
                style={{
                  backgroundColor: `${activePalette.accent}1f`,
                  color: activePalette.accent,
                  border: `1px solid ${activePalette.accent}66`,
                  fontFamily: 'var(--mono)',
                }}
              >
                {activePalette.badge} · {activePct !== null ? `${activePct}%` : '–'}
              </span>
              <span className="mono" style={{ fontSize: '0.78rem', color: '#38bdf8', fontWeight: 600 }}>
                {activeRulText}
              </span>
            </div>
            <LiveSparkBars
              values={activeMeta.id === 'motor' ? motorHist : activeMeta.id === 'bearings' ? bearingHist : vibrationHist}
              fallbackSeed={activeMeta.id.length * 1.7}
              color="#38bdf8"
              mode="line"
            />
          </div>
        </div>
      </div>
    </section>
  );
}

export default PumpSchematic;
