import { test, expect } from '@playwright/test';
import { resetTwin } from './helpers.js';

test('replay page: timeline fills, pause/play and scenario injection work', async ({ page, request }) => {
  await resetTwin(request, 5);
  await page.goto('/replay');
  await expect(page.getByTestId('timeline')).toBeVisible();
  await page.waitForTimeout(3000);
  expect(await page.getByTestId('timeline').locator('div').count()).toBeGreaterThan(3);
  await page.getByRole('button', { name: 'Pause' }).click();
  await expect(page.getByRole('button', { name: 'Play' })).toBeVisible();
  await page.getByRole('button', { name: 'Play' }).click();
  await page.getByRole('button', { name: 'Cavitation' }).click();
  await expect(page.getByText('Scenario injected: cavitation')).toBeVisible({ timeout: 8000 });
});
