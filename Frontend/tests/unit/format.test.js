import { formatHours, formatNumber, formatPercent } from '../../src/utils/format.js';

describe('format utils', () => {
  it('formats numbers and handles missing values', () => {
    expect(formatNumber(3.14159, 2)).toBe('3.14');
    expect(formatNumber(null)).toBe('–');
    expect(formatNumber(undefined)).toBe('–');
  });
  it('formats percent', () => {
    expect(formatPercent(0.256)).toBe('26%');
    expect(formatPercent(0.256, 1)).toBe('25.6%');
  });
  it('switches hours to days above 48h', () => {
    expect(formatHours(24)).toBe('24 h');
    expect(formatHours(96)).toBe('4.0 d');
  });
});
