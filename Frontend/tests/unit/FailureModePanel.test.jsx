import { render, screen } from '@testing-library/react';
import FailureModePanel from '../../src/components/FailureModePanel.jsx';

const modes = { cavitation: { label: 'Cavitation', component: 'impeller', signature: ['suction drops'] }, bearing_wear: { label: 'Bearing wear', component: 'bearings', signature: ['vibration rises'] } };

it('lists modes and dims inactive ones', () => {
  render(<FailureModePanel modes={modes} active="cavitation" />);
  expect(screen.getByTestId('fm-cavitation')).toHaveStyle({ opacity: '1' });
  expect(screen.getByTestId('fm-bearing_wear')).toHaveStyle({ opacity: '0.55' });
});
