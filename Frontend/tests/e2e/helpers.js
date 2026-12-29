// Shared helpers: drive the mock backend directly so each test starts from a known state.
const API = 'http://localhost:8000';

export async function resetTwin(request, speed = 10) {
  await request.post(`${API}/api/replay/reset`, { data: {} });
  await request.post(`${API}/api/replay/play`, { data: {} });
  await request.post(`${API}/api/replay/speed`, { data: { speed } });
}
export const inject = (request, scenario) => request.post(`${API}/api/scenarios/inject`, { data: { scenario } });

export async function openDashboard(page) {
  await page.goto('/');
  await page.getByTestId('kpi-health').waitFor();
}

/** Inject a progressive fault and assert the twin goes Warning -> Critical on the expected component. */
export async function faultDemo(page, request, { scenario, component, label }) {
  const { expect } = await import('@playwright/test');
  await resetTwin(request);
  await openDashboard(page);
  await expect(page.getByTestId('status-pill')).toHaveText('Healthy');
  await inject(request, scenario);
  await expect(page.getByTestId('status-pill')).toHaveText('Warning', { timeout: 20000 });
  await expect(page.getByTestId('status-pill')).toHaveText('Critical', { timeout: 20000 });
  await expect(page.getByTestId(`schematic-${component}`)).toHaveAttribute('data-status', 'critical');
  await expect(page.getByTestId(`tile-${component}`)).toHaveClass(/critical/);
  await expect(page.getByTestId(`node-${component}`)).toHaveAttribute('data-root', 'true');
  await expect(page.getByText(label, { exact: true }).first()).toBeVisible();
  await expect(page.getByTestId('rec-action')).toContainText(component);
  await request.post('http://localhost:8000/api/replay/reset', { data: {} });
}
