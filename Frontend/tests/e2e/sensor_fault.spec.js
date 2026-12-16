import { test, expect } from '@playwright/test';
import { resetTwin, openDashboard, inject } from './helpers.js';

test('stuck sensor is reported as a sensor fault, not a pump fault', async ({ page, request }) => {
  await resetTwin(request);
  await openDashboard(page);
  await inject(request, 'sensor_stuck');
  await expect(page.getByText('Vibration sensor appears stuck')).toBeVisible({ timeout: 10000 });
  await expect(page.getByText('Sensor fault (asset is not at fault)')).toBeVisible();
  await expect(page.getByText('stuck', { exact: true }).first()).toBeVisible();
  // the pump itself stays healthy
  for (const id of ['motor', 'bearings', 'impeller', 'seal']) {
    await expect(page.getByTestId(`tile-${id}`)).toHaveClass(/normal/);
  }
});
