import React, { useMemo, useState } from 'react';
import { Button, Input, Select } from '../ui/Primitives';

type FieldType = 'text' | 'number' | 'boolean' | 'date' | 'choice';
interface PolicyField {
  name: string;
  type: FieldType;
  label: string;
  question?: string;
  required?: boolean;
  categories?: string[];
  allowed_values?: string[];
  validation?: Record<string, number>;
  visible_when?: { field: string; equals: string };
}

const FIELD_TYPES: FieldType[] = ['text', 'number', 'boolean', 'date', 'choice'];
const emptyField = (): PolicyField => ({ name: '', type: 'text', label: '', question: '', required: true, categories: [] });

function readPolicy(raw: string): Record<string, unknown> | null {
  try {
    const value: unknown = JSON.parse(raw);
    return value && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, unknown> : null;
  } catch {
    return null;
  }
}

export const PolicyFieldBuilder: React.FC<{
  value: string;
  disabled?: boolean;
  onChange: (value: string) => void;
}> = ({ value, disabled = false, onChange }) => {
  const [draft, setDraft] = useState<PolicyField>(emptyField);
  const [choices, setChoices] = useState('');
  const [message, setMessage] = useState('');
  const policy = useMemo(() => readPolicy(value), [value]);
  const fields = Array.isArray(policy?.field_definitions)
    ? policy.field_definitions.filter((item): item is PolicyField => Boolean(item && typeof item === 'object' && !Array.isArray(item)))
    : [];

  const update = (nextFields: PolicyField[]) => {
    if (!policy) return;
    onChange(JSON.stringify({ ...policy, field_definitions: nextFields }, null, 2));
    setMessage('');
  };
  const patch = (index: number, changes: Partial<PolicyField>) => {
    update(fields.map((field, row) => row === index ? { ...field, ...changes } : field));
  };
  const add = () => {
    const name = draft.name.trim().toLowerCase();
    if (!/^[a-z][a-z0-9_]{1,39}$/.test(name)) {
      setMessage('Use a unique lower_snake_case field name (2–40 characters).');
      return;
    }
    if (fields.some((field) => field.name === name)) {
      setMessage('That field name already exists in this policy.');
      return;
    }
    if (!draft.label.trim() || !draft.question?.trim()) {
      setMessage('Add a citizen-facing label and question.');
      return;
    }
    const allowed = choices.split(',').map((item) => item.trim()).filter(Boolean);
    if (draft.type === 'choice' && allowed.length === 0) {
      setMessage('Choice fields need at least one allowed value.');
      return;
    }
    update([...fields, {
      ...draft,
      name,
      label: draft.label.trim(),
      question: draft.question.trim(),
      categories: (draft.categories ?? []).map((item) => item.trim()).filter(Boolean),
      ...(draft.type === 'choice' ? { allowed_values: allowed } : {}),
    }]);
    setDraft(emptyField());
    setChoices('');
  };

  if (!policy) {
    return <p role="alert" className="m-0 text-xs text-danger">Fix the policy JSON before editing citizen fields.</p>;
  }

  return (
    <section className="flex flex-col gap-3 rounded-[8px] border border-line bg-surface p-3" aria-label="Citizen intake field builder">
      <div>
        <h3 className="m-0 text-sm font-semibold">Citizen intake fields</h3>
        <p className="m-0 mt-1 text-xs text-muted">These definitions are validated by the policy API and shown to citizens only when required for their grievance.</p>
      </div>
      {fields.length === 0 ? <p className="m-0 text-xs text-muted">No additional fields are configured.</p> : fields.map((field, index) => (
        <fieldset key={`${field.name}-${index}`} className="grid gap-2 rounded-md border border-line p-2 md:grid-cols-2" disabled={disabled}>
          <legend className="px-1 text-xs font-semibold">{field.name || `Field ${index + 1}`}</legend>
          <Input label="Field name" value={field.name} onChange={(event) => patch(index, { name: event.target.value })} />
          <Select label="Answer type" value={field.type} onChange={(event) => patch(index, { type: event.target.value as FieldType })}>
            {FIELD_TYPES.map((type) => <option key={type} value={type}>{type}</option>)}
          </Select>
          <Input label="Label" value={field.label} onChange={(event) => patch(index, { label: event.target.value })} />
          <Input label="Citizen question" value={field.question ?? ''} onChange={(event) => patch(index, { question: event.target.value })} />
          <Input label="Category IDs or names (comma separated; blank = all)" value={(field.categories ?? []).join(', ')} onChange={(event) => patch(index, { categories: event.target.value.split(',').map((item) => item.trim()).filter(Boolean) })} />
          {field.type === 'choice' && <Input label="Allowed values (comma separated)" value={(field.allowed_values ?? []).join(', ')} onChange={(event) => patch(index, { allowed_values: event.target.value.split(',').map((item) => item.trim()).filter(Boolean) })} />}
          <label className="flex items-center gap-2 text-xs text-ink">
            <input type="checkbox" checked={field.required !== false} onChange={(event) => patch(index, { required: event.target.checked })} />
            Required before routing / closure
          </label>
          <div className="flex items-center justify-end">
            <Button size="sm" variant="danger" disabled={disabled} onClick={() => update(fields.filter((_, row) => row !== index))}>Remove field</Button>
          </div>
        </fieldset>
      ))}
      <fieldset className="grid gap-2 rounded-md border border-line p-2 md:grid-cols-2" disabled={disabled}>
        <legend className="px-1 text-xs font-semibold">Add a citizen field</legend>
        <Input label="Field name" value={draft.name} onChange={(event) => setDraft({ ...draft, name: event.target.value })} placeholder="meter_serial" />
        <Select label="Answer type" value={draft.type} onChange={(event) => setDraft({ ...draft, type: event.target.value as FieldType })}>
          {FIELD_TYPES.map((type) => <option key={type} value={type}>{type}</option>)}
        </Select>
        <Input label="Label" value={draft.label} onChange={(event) => setDraft({ ...draft, label: event.target.value })} />
        <Input label="Citizen question" value={draft.question ?? ''} onChange={(event) => setDraft({ ...draft, question: event.target.value })} />
        <Input label="Category IDs or names (comma separated)" value={(draft.categories ?? []).join(', ')} onChange={(event) => setDraft({ ...draft, categories: event.target.value.split(',').map((item) => item.trim()).filter(Boolean) })} />
        {draft.type === 'choice' && <Input label="Allowed values (comma separated)" value={choices} onChange={(event) => setChoices(event.target.value)} placeholder="Residential, Commercial" />}
        <label className="flex items-center gap-2 text-xs text-ink">
          <input type="checkbox" checked={draft.required !== false} onChange={(event) => setDraft({ ...draft, required: event.target.checked })} />
          Required before routing / closure
        </label>
        <div className="flex items-center justify-end"><Button size="sm" disabled={disabled} onClick={add}>Add field</Button></div>
      </fieldset>
      {message && <p role="alert" className="m-0 text-xs text-danger">{message}</p>}
    </section>
  );
};
