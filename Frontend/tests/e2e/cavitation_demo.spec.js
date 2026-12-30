import { test } from '@playwright/test';
import { faultDemo } from './helpers.js';

test('cavitation: twin goes Warning -> Critical and diagnoses impeller', async ({ page, request }) => {
  await faultDemo(page, request, { scenario: 'cavitation', component: 'impeller', label: 'Cavitation' });
});
