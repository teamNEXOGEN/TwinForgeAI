import { test, expect } from '@playwright/test';
import { resetTwin, openDashboard } from './helpers.js';

test('A3: what-if presets, custom levers, pin & compare workflow', async ({ page, request }) => {
  await resetTwin(request);
  await openDashboard(page);

  await page.getByRole('link', { name: 'What-If' }).click();
  await expect(page.getByRole('heading', { name: /Counterfactual What-If/i })).toBeVisible();

  // Trigger a quick centrifugal pump preset
  await page.getByRole('button', { name: 'Peak demand (+30% load)' }).click();
  await expect(page.getByTestId('whatif-result')).toBeVisible();
  await page.getByRole('button', { name: 'Pin to compare' }).click();
  await expect(page.getByTestId('compare-table')).toBeVisible();

  // Adjust maintenance delay lever and pin second scenario
  await page.getByLabel('Maintenance delay').fill('7');
  await page.getByRole('button', { name: 'Run simulation' }).click();
  await page.getByRole('button', { name: 'Pin to compare' }).click();
  await expect(page.getByTestId('compare-row-baseline')).toBeVisible();

  // Clear comparison and reset levers
  await page.getByRole('button', { name: 'Clear all' }).click();
  await expect(page.getByTestId('compare-table')).toHaveCount(0);
  await page.getByRole('button', { name: 'Reset levers' }).click();
});
