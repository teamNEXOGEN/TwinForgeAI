import { test } from '@playwright/test';
import { faultDemo } from './helpers.js';

test('overheating: twin goes Warning -> Critical and diagnoses motor', async ({ page, request }) => {
  await faultDemo(page, request, { scenario: 'overheating', component: 'motor', label: 'Motor overheating' });
});
