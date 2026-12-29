import { test, expect } from '@playwright/test';
import { resetTwin, openDashboard, inject } from './helpers.js';

test('dashboard loads live with five healthy components', async ({ page, request }) => {
  await resetTwin(request, 1);
  await openDashboard(page);
  await expect(page.getByTestId('ws-pill')).toHaveText('Live');
  await expect(page.getByTestId('status-pill')).toHaveText('Healthy');
  for (const id of ['motor', 'bearings', 'impeller', 'seal', 'casing']) {
    await expect(page.getByTestId(`tile-${id}`)).toHaveClass(/normal/);
  }
  await expect(page.getByText('No active alerts')).toBeVisible();
});

test('A1: high load is NOT flagged as anomalous (load-aware baseline)', async ({ page, request }) => {
  await resetTwin(request);
  await inject(request, 'high_load_normal');
  await openDashboard(page);
  await page.waitForTimeout(6000);
  await expect(page.getByTestId('status-pill')).toHaveText('Healthy');
  await expect(page.getByText('No active alerts')).toBeVisible();
  await expect(page.getByText('No fault identified.')).toBeVisible();
});
