import React, { useState } from 'react';
import { Box, Chip, Stack, Typography } from '@mui/material';
import { Header } from '../components/Header';
import { PumpSchematic } from '../components/PumpSchematic';

const COMPONENTS = [
  { id: 'impeller', label: 'Centrifugal Impeller', desc: 'Transfers rotational kinetic energy to fluid with curved vanes.', health: 'NORMAL · 98%' },
  { id: 'volute', label: 'Volute Casing', desc: 'Converts high-velocity discharge flow into static pressure head.', health: 'NORMAL · 99%' },
  { id: 'seal', label: 'Mechanical Seal', desc: 'Prevents axial leakage along the rotating drive shaft.', health: 'NORMAL · 96%' },
  { id: 'bearings', label: 'Shaft Bearings', desc: 'Supports radial and axial loads across DE/NDE housings.', health: 'NORMAL · 95%' },
  { id: 'motor', label: 'Drive Motor', desc: 'Converts electrical power into shaft torque at ~2900 RPM nominal speed.', health: 'NORMAL · 97%' },
];

export function Dashboard({ onNavigate }) {
  const [selectedId, setSelectedId] = useState('motor');
  const active = COMPONENTS.find((c) => c.id === selectedId) || COMPONENTS[4];

  return (
    <Box sx={{ maxWidth: 1320, mx: 'auto', px: { xs: 1.5, md: 3 }, py: 2.5 }}>
      <Header activeRoute="dashboard" onNavigate={onNavigate} />

      <Box className="tf-hud-card" sx={{ p: { xs: 2, md: 2.5 } }}>
        <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 1.5 }}>
          <Typography variant="overline" sx={{ color: '#94a3b8', letterSpacing: 1.4, fontWeight: 700 }}>
            PUMP DIGITAL TWIN
          </Typography>
          <Typography variant="caption" sx={{ color: '#38bdf8', fontWeight: 600 }}>
            Inspecting: {active.label}
          </Typography>
        </Stack>

        <PumpSchematic />

        <Stack direction="row" spacing={1} flexWrap="wrap" sx={{ mt: 2, mb: 2 }}>
          {COMPONENTS.map((comp) => {
            const isSelected = comp.id === selectedId;
            return (
              <Box
                key={comp.id}
                component="button"
                type="button"
                onClick={() => setSelectedId(comp.id)}
                className={isSelected ? 'tf-pill-active' : ''}
                sx={{
                  px: 1.8,
                  py: 0.7,
                  borderRadius: '999px',
                  border: '1px solid rgba(148, 163, 184, 0.25)',
                  background: isSelected ? undefined : 'rgba(10, 27, 50, 0.65)',
                  color: isSelected ? '#f8fafc' : '#cbd5e1',
                  fontSize: '0.84rem',
                  fontWeight: isSelected ? 700 : 500,
                  cursor: 'pointer',
                  transition: 'all 150ms ease',
                }}
              >
                {comp.label}
              </Box>
            );
          })}
        </Stack>

        <Box
          className="tf-hud-card"
          sx={{
            p: 2,
            display: 'flex',
            flexWrap: 'wrap',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 2,
          }}
        >
          <Box>
            <Typography variant="subtitle1" sx={{ fontWeight: 700 }}>
              {active.label}
            </Typography>
            <Typography variant="body2" sx={{ color: 'var(--text-secondary)' }}>
              {active.desc}
            </Typography>
          </Box>
          <Chip
            label={active.health}
            sx={{
              backgroundColor: 'rgba(34, 229, 168, 0.16)',
              color: '#22e5a8',
              border: '1px solid rgba(34, 229, 168, 0.45)',
              fontWeight: 700,
            }}
          />
        </Box>
      </Box>
    </Box>
  );
}

export default Dashboard;
