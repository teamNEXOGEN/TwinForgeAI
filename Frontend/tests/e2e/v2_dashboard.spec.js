import { test, expect } from '@playwright/test';

test.use({ viewport: { width: 1920, height: 1080 } });

test('API v2 dashboard renders 9 component tiles, 9 signals, shared selection, and fits 1920x1080', async ({ page }) => {
  await page.goto('/');

  const tiles = page.locator('[data-testid^="tile-"]');
  await expect(tiles).toHaveCount(9, { timeout: 15000 });

  const signalRows = page.locator('[data-testid="signals-table"] tbody tr');
  await expect(signalRows).toHaveCount(9);

  const graphNodes = page.locator('[data-testid="causal-graph-card"] [data-testid^="node-"]');
  await expect(graphNodes).toHaveCount(9);

  // Clicking a component selects it everywhere (tiles, diagnosis, recommendation, causal graph, telemetry)
  await page.getByTestId('tile-motor').click();
  await expect(page.getByTestId('tile-motor')).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByTestId('diagnosis-selected-comp')).toContainText('Motor');
  await expect(page.getByTestId('rec-selected-comp')).toContainText('Motor');
  await expect(page.getByTestId('node-motor')).toHaveAttribute('data-selected', 'true');
  await expect(page.getByTestId('signal-row-motor_temp')).toHaveAttribute('data-selected', 'true');

  // Entire main cockpit fits on one 1920x1080 screen without vertical scroll
  const scrollHeight = await page.evaluate(() => document.documentElement.scrollHeight);
  expect(scrollHeight).toBeLessThanOrEqual(1080);
});
