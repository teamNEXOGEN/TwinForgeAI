import { render, screen } from '@testing-library/react';
import ComponentGraphView, { downstreamOf } from '../../src/components/ComponentGraphView.jsx';

const graph = {
  nodes: [{ id: 'motor', label: 'Motor' }, { id: 'bearings', label: 'Bearings' }, { id: 'impeller', label: 'Impeller' }, { id: 'seal', label: 'Seal' }],
  edges: [{ from: 'motor', to: 'bearings', label: 'torque' }, { from: 'bearings', to: 'impeller', label: 'shaft' }, { from: 'bearings', to: 'seal', label: 'alignment' }],
};

describe('downstreamOf', () => {
  it('follows edges from the root cause only', () => {
    expect([...downstreamOf('bearings', graph.edges)].sort()).toEqual(['bearings', 'impeller', 'seal']);
    expect(downstreamOf(null, graph.edges).size).toBe(0);
  });
});
describe('ComponentGraphView', () => {
  it('highlights the root cause and its propagation path', () => {
    render(<ComponentGraphView graph={graph} rootCause="bearings" components={[{ id: 'bearings', status: 'critical' }]} />);
    expect(screen.getByTestId('node-bearings')).toHaveAttribute('data-root', 'true');
    expect(screen.getByTestId('node-bearings')).toHaveAttribute('data-status', 'critical');
    expect(screen.getByTestId('edge-bearings-impeller')).toHaveAttribute('data-hot', 'true');
    expect(screen.getByTestId('edge-motor-bearings')).toHaveAttribute('data-hot', 'false');
  });
  it('shows no hot edges when healthy', () => {
    render(<ComponentGraphView graph={graph} components={[]} />);
    expect(screen.getByText('No fault')).toBeInTheDocument();
    expect(screen.getByTestId('edge-bearings-seal')).toHaveAttribute('data-hot', 'false');
  });
});
