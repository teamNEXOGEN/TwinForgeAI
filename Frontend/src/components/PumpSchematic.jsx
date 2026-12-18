/*
 * File: TwinForgeAI-main2/Frontend/src/components/PumpSchematic.jsx
 * Description: 3D Visualization of the centrifugal pump digital twin.
 * Replaces the previous 2D SVG schematic.
 *
 * Dependencies for this modification:
 * npm install three @types/three @react-three/fiber @react-three/drei
 */

import React, { Suspense, useRef, useMemo } from 'react';
import { Canvas, useFrame } from '@react-three/fiber';
import { OrbitControls, useGLTF, Environment, Html } from '@react-three/drei';
import * as THREE from 'three';
import { useTwinState } from '../hooks/useTwinState';
import {
  Box,
  Typography,
  CircularProgress,
  useTheme,
} from '@mui/material';

// --- Constants for Visualization ---
const MODEL_PATH = '/assets/pump_model_3d.glb'; // Path to the new 3D asset
const HEALTH_COLORS = {
  healthy: '#4caf50', // Green
  warning: '#ff9800', // Orange
  critical: '#f44336', // Red
  offline: '#9e9e9e', // Gray
};

// --- 3D Model Component ---
// Loads and renders the GLB model, applying dynamic colors based on health status.
function PumpModel({ healthStatus }) {
  const group = useRef();
  const { scene, nodes } = useGLTF(MODEL_PATH);
  const theme = useTheme();

  // Determine color based on health status, fallback to theme color
  const baseColor = HEALTH_COLORS[healthStatus] || theme.palette.primary.main;

  // Pre-process materials to allow dynamic color changes
  useMemo(() => {
    scene.traverse((node) => {
      if (node.isMesh) {
        // Ensure the material can receive updates to its color
        node.material = node.material.clone();
        // Store original color intensity for proper blending if needed
        node.material.userData.originalColor = node.material.color.clone();
      }
    });
  }, [scene]);

  // Animate color changes smoothly
  useFrame((state, delta) => {
    const targetColor = new THREE.Color(baseColor);
    scene.traverse((node) => {
      if (node.isMesh) {
        // Lerp (linear interpolation) the current color towards the target health color
        node.material.color.lerp(targetColor, 0.05); // Adjust 0.05 for speed
      }
    });

    // Optional: subtle rotation for visual flair when operational
    if (healthStatus === 'healthy') {
      group.current.rotation.y += delta * 0.1;
    }
  });

  return <primitive ref={group} object={scene} scale={2.5} position={[0, -1, 0]} />;
}

// --- Telemetry Label Component ---
// Renders HTML labels positioned in 3D space pointing to specific components.
function TelemetryLabel({ position, title, value, unit, status }) {
  const theme = useTheme();
  const labelColor =
    status === 'critical'
      ? theme.palette.error.main
      : status === 'warning'
      ? theme.palette.warning.main
      : theme.palette.text.primary;

  return (
    <Html position={position} distanceFactor={10} center>
      <Box
        sx={{
          background: 'rgba(0, 0, 0, 0.7)',
          backdropFilter: 'blur(4px)',
          color: labelColor,
          padding: '8px',
          borderRadius: '4px',
          border: `1px solid ${labelColor}`,
          pointerEvents: 'none', // Let clicks pass through to canvas
          minWidth: '100px',
          textAlign: 'center',
        }}
      >
        <Typography variant="caption" sx={{ fontWeight: 'bold', display: 'block' }}>
          {title}
        </Typography>
        <Typography variant="h6" sx={{ lineHeight: 1.2 }}>
          {value !== undefined ? value.toFixed(1) : 'N/A'}
          <Typography variant="caption" component="span" sx={{ ml: 0.5 }}>
            {unit}
          </Typography>
        </Typography>
      </Box>
    </Html>
  );
}

// --- Main Schematic Component ---
export function PumpSchematic() {
  const { twinState, loading, error } = useTwinState();
  const theme = useTheme();

  // Extract telemetry and health data from twinState
  const healthStatus = twinState?.metadata?.health || 'offline';
  const sensors = twinState?.sensors || {};

  if (loading) {
    return (
      <Box display="flex" justifyContent="center" alignItems="center" height="100%">
        <CircularProgress />
      </Box>
    );
  }

  if (error) {
    return (
      <Box
        display="flex"
        justifyContent="center"
        alignItems="center"
        height="100%"
        color="error.main"
      >
        <Typography>Error loading digital twin data.</Typography>
      </Box>
    );
  }

  return (
    <Box sx={{ width: '100%', height: '100%', minHeight: '400px', position: 'relative' }}>
      {/* Health Status Overlay */}
      <Box
        sx={{
          position: 'absolute',
          top: 16,
          left: 16,
          zIndex: 1,
          background: 'rgba(0,0,0,0.5)',
          padding: '4px 8px',
          borderRadius: '4px',
        }}
      >
        <Typography
          variant="body2"
          sx={{ color: HEALTH_COLORS[healthStatus], fontWeight: 'bold' }}
        >
          STATUS: {healthStatus.toUpperCase()}
        </Typography>
      </Box>

      {/* 3D Canvas */}
      <Canvas
        camera={{ position: [5, 5, 10], fov: 50 }}
        shadows
        dpr={[1, 2]} // Handle high-DPI screens
      >
        {/* Lighting Setup */}
        <ambientLight intensity={0.5} />
        <spotLight
          position={[10, 10, 10]}
          angle={0.15}
          penumbra={1}
          intensity={1000}
          castShadow
        />
        <pointLight position={[-10, -10, -10]} intensity={500} color="white" />
        <Environment preset="city" />

        {/* 3D Model Loading and Rendering */}
        <Suspense
          fallback={
            <Html center>
              <CircularProgress />
            </Html>
          }
        >
          <PumpModel healthStatus={healthStatus} />

          {/* Telemetry Labels - Positions adjusted for the new 3D model */}
          {/* DE (Drive End) Bearing Temp */}
          <TelemetryLabel
            position={[3, 1.5, 0]} // Right side, near motor
            title="DE Brg Temp"
            value={sensors.bearing_temp_de?.value}
            unit="°C"
            status={sensors.bearing_temp_de?.status}
          />
          {/* NDE (Non-Drive End) Bearing Temp */}
          <TelemetryLabel
            position={[-3, 2, 0]} // Left side, near fan cover
            title="NDE Brg Temp"
            value={sensors.bearing_temp_nde?.value}
            unit="°C"
            status={sensors.bearing_temp_nde?.status}
          />
          {/* Pump Discharge Pressure */}
          <TelemetryLabel
            position={[4, -1.5, 2]} // Front, near discharge flange
            title="Discharge Press"
            value={sensors.pressure_out?.value}
            unit="Bar"
            status={sensors.pressure_out?.status}
          />
          {/* Pump Flow Rate */}
          <TelemetryLabel
            position={[0, -3, 3]} // Below pump volute
            title="Flow Rate"
            value={sensors.flow_rate?.value}
            unit="m³/h"
            status={sensors.flow_rate?.status}
          />
        </Suspense>

        {/* Interaction Controls */}
        <OrbitControls
          enablePan={true}
          enableZoom={true}
          minDistance={5}
          maxDistance={20}
          target={[0, 0, 0]}
        />
      </Canvas>
    </Box>
  );
}

// Pre-load the model for better performance
useGLTF.preload(MODEL_PATH);