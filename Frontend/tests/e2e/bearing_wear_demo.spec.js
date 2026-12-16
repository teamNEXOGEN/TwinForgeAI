import { test } from '@playwright/test';
import { faultDemo } from './helpers.js';

test('bearing_wear: twin goes Warning -> Critical and diagnoses bearings', async ({ page, request }) => {
  await faultDemo(page, request, { scenario: 'bearing_wear', component: 'bearings', label: 'Bearing wear' });
});
