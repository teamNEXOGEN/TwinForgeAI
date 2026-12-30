import { test, expect } from '@playwright/test';
import { resetTwin, openDashboard, inject } from './helpers.js';

test('human-in-the-loop: engineer approves the recommendation', async ({ page, request }) => {
  await resetTwin(request);
  await openDashboard(page);
  await inject(request, 'bearing_wear');
  await expect(page.getByTestId('status-pill')).toHaveText('Warning', { timeout: 20000 });
  await page.getByRole('button', { name: 'Approve' }).click();
  await expect(page.getByTestId('approval-result')).toContainText('approve');
  await expect(page.getByRole('button', { name: 'Reject' })).toHaveCount(0);
  await expect(page.getByText(/Engineer approved the recommendation/)).toBeVisible({ timeout: 8000 });
});
