import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { PolicyFieldBuilder } from '../components/orchestrator/PolicyFieldBuilder';

afterEach(cleanup);

describe('PolicyFieldBuilder', () => {
  it('adds validated citizen field definitions to the active policy draft', () => {
    const onChange = vi.fn();
    const policy = { policy_version: 'V3', rules: [], field_definitions: [] };
    render(<PolicyFieldBuilder value={JSON.stringify(policy)} onChange={onChange} />);

    fireEvent.change(screen.getByLabelText('Field name'), { target: { value: 'meter_serial' } });
    fireEvent.change(screen.getByLabelText('Label'), { target: { value: 'Meter serial number' } });
    fireEvent.change(screen.getByLabelText('Citizen question'), { target: { value: 'What is the meter serial number?' } });
    fireEvent.change(screen.getByLabelText('Category IDs or names (comma separated)'), { target: { value: 'WATER' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add field' }));

    expect(onChange).toHaveBeenCalledOnce();
    expect(JSON.parse(onChange.mock.calls[0][0])).toEqual({
      ...policy,
      field_definitions: [{
        name: 'meter_serial', type: 'text', label: 'Meter serial number',
        question: 'What is the meter serial number?', required: true, categories: ['WATER'],
      }],
    });
  });

  it('requires allowed values for a choice field', () => {
    const onChange = vi.fn();
    render(<PolicyFieldBuilder value={JSON.stringify({ field_definitions: [] })} onChange={onChange} />);
    fireEvent.change(screen.getByLabelText('Field name'), { target: { value: 'road_type' } });
    fireEvent.change(screen.getByLabelText('Answer type'), { target: { value: 'choice' } });
    fireEvent.change(screen.getByLabelText('Label'), { target: { value: 'Road type' } });
    fireEvent.change(screen.getByLabelText('Citizen question'), { target: { value: 'Which road type?' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add field' }));

    expect(screen.getByRole('alert').textContent).toContain('at least one allowed value');
    expect(onChange).not.toHaveBeenCalled();
  });
});
