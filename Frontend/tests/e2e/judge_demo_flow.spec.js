import { test, expect } from '@playwright/test';
import { resetTwin, openDashboard, inject } from './helpers.js';

test('full judge demo: normal -> high load -> fault -> approve -> what-if -> evaluation -> export', async ({ page, request }) => {
  await resetTwin(request);
  await openDashboard(page);
  await expect(page.getByTestId('status-pill')).toHaveText('Healthy');

  await inject(request, 'high_load_normal'); // A1: no false alarm under heavy load
  await page.waitForTimeout(4000);
  await expect(page.getByTestId('status-pill')).toHaveText('Healthy');

  await inject(request, 'bearing_wear'); // A2: progressive degradation
  await expect(page.getByTestId('status-pill')).toHaveText('Warning', { timeout: 20000 });
  await page.getByRole('button', { name: 'Approve' }).click();
  await expect(page.getByTestId('approval-result')).toBeVisible();

  const [download] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'Export report' }).click()]);
  expect(download.suggestedFilename()).toMatch(/TwinForgeAI-report-.*\.html/);

  await page.getByRole('link', { name: 'What-If' }).click(); // A3
  await page.getByLabel('Maintenance delay').fill('7');
  await page.getByRole('button', { name: 'Run simulation' }).click();
  await expect(page.getByTestId('whatif-result')).toBeVisible();

  await page.getByRole('link', { name: 'Evaluation' }).click();
  await expect(page.getByTestId('truth-summary')).toBeVisible({ timeout: 10000 });
  await expect(page.getByText(/never fed to the predictor/)).toBeVisible();
});
