import React from 'react';
import { Box, Chip, Stack, Typography } from '@mui/material';
import { useTwinState } from '../hooks/useTwinState';

const NAV_ITEMS = [
  { key: 'dashboard', label: 'Dashboard' },
  { key: 'whatif', label: 'What-If' },
  { key: 'evaluation', label: 'Evaluation' },
  { key: 'replay', label: 'Replay' },
];

export function Header({ activeRoute = 'dashboard', onNavigate }) {
  const { twinState } = useTwinState();
  const health = twinState?.metadata?.health || twinState?.health || 'healthy';
  const scenario = twinState?.metadata?.scenario || 'Normal operation';
  const isLive = twinState?.metadata?.live ?? true;

  const healthColor =
    health === 'critical' ? '#fb7185' : health === 'warning' ? '#fbbf24' : '#22e5a8';

  return (
    <Box
      component="header"
      className="tf-hud-card tf-scan-grid"
      sx={{
        px: { xs: 2, md: 3 },
        py: 1.5,
        mb: 2.5,
        display: 'flex',
        flexWrap: 'wrap',
        alignItems: 'center',
        justifyContent: 'space-between',
        gap: 2,
      }}
    >
      <Stack direction="row" alignItems="center" spacing={1.75}>
        <Box
          component="img"
          src="/logo_twinforgeai.svg"
          alt="TwinForgeAI"
          sx={{
            width: 34,
            height: 34,
            filter: 'drop-shadow(0 0 10px rgba(56, 189, 248, 0.65))',
          }}
        />
        <Box>
          <Typography variant="h6" sx={{ fontWeight: 700, letterSpacing: 0.4, lineHeight: 1.15 }}>
            TwinForgeAI
          </Typography>
          <Typography variant="caption" sx={{ color: 'var(--text-secondary)' }}>
            Centrifugal Water Pump · PUMP-CW-01
          </Typography>
        </Box>
      </Stack>

      <Stack direction="row" spacing={1} flexWrap="wrap">
        {NAV_ITEMS.map((item) => {
          const active = activeRoute === item.key;
          return (
            <Box
              key={item.key}
              component="button"
              type="button"
              onClick={() => onNavigate?.(item.key)}
              className={active ? 'tf-pill-active' : ''}
              sx={{
                px: 2,
                py: 0.75,
                borderRadius: '10px',
                border: '1px solid rgba(148, 163, 184, 0.22)',
                background: active ? undefined : 'rgba(15, 34, 62, 0.55)',
                color: active ? '#f8fafc' : '#cbd5e1',
                fontWeight: active ? 700 : 500,
                fontSize: '0.88rem',
                cursor: 'pointer',
                transition: 'all 160ms ease',
              }}
            >
              {item.label}
            </Box>
          );
        })}
      </Stack>

      <Stack direction="row" alignItems="center" spacing={1.25} flexWrap="wrap">
        <Typography variant="body2" sx={{ color: 'var(--text-secondary)' }}>
          Scenario: <strong style={{ color: '#e2e8f0' }}>{scenario}</strong>
        </Typography>
        <Chip
          size="small"
          label={health.charAt(0).toUpperCase() + health.slice(1)}
          sx={{
            backgroundColor: `${healthColor}1f`,
            color: healthColor,
            border: `1px solid ${healthColor}66`,
            fontWeight: 700,
          }}
        />
        <Chip
          size="small"
          label={isLive ? 'Live' : 'Paused'}
          sx={{
            backgroundColor: 'rgba(34, 229, 168, 0.14)',
            color: '#22e5a8',
            border: '1px solid rgba(34, 229, 168, 0.45)',
            fontWeight: 600,
          }}
        />
      </Stack>
    </Box>
  );
}

export default Header;
