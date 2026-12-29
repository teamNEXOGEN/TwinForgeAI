import { test } from '@playwright/test';
import { faultDemo } from './helpers.js';

test('seal_leakage: twin goes Warning -> Critical and diagnoses seal', async ({ page, request }) => {
  await faultDemo(page, request, { scenario: 'seal_leakage', component: 'seal', label: 'Seal leakage' });
});
