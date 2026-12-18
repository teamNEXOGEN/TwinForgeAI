import { test, expect } from '@playwright/test';
import { resetTwin, openDashboard } from './helpers.js';

test('stale-data banner appears when updates stop and clears when they resume', async ({ page, request }) => {
  await resetTwin(request, 1);
  await openDashboard(page);
  await expect(page.getByText(/Data is stale/)).toHaveCount(0);
  await request.post('http://localhost:8000/api/replay/pause', { data: {} });
  await expect(page.getByText(/Data is stale/)).toBeVisible({ timeout: 15000 });
  await request.post('http://localhost:8000/api/replay/play', { data: {} });
  await expect(page.getByText(/Data is stale/)).toHaveCount(0, { timeout: 10000 });
});
