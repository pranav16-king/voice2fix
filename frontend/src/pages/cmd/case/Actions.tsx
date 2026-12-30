import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  ArrowRightLeft,
  CheckCheck,
  ClipboardList,
  Eye,
  History,
  MessageSquare,
  NotebookPen,
  ShieldCheck,
} from 'lucide-react';
import { fetchDirectoryDepartments, performReviewAction } from '../../../api/commandCentre';
import { getApiErrorMessage } from '../../../api/client';
import type { ReviewActionType, RevealedIdentity } from '../../../api/types';
import { useAuthStore } from '../../../store/auth';
import { Button, Input, Select, Textarea, Modal } from '../../../components/ui/Primitives';
import { Tr } from '../../../i18n/TranslatorProvider';
import { toast } from 'sonner';
import { closed, humanize, mayInspect, restricted, when, type CaseRecord } from './model';
import { Facts, Panel } from './shared';

const actions = [
  [
    'accept-ai',
    'Accept AI',
    CheckCheck,
    'Approve the routing recommendation. This creates or assigns a work order.',
  ],
  [
    'reroute',
    'Reroute Department',
    ArrowRightLeft,
    'Choose the responsible department and explain the reassignment.',
  ],
  [
    'request-info',
    'Request Info',
    MessageSquare,
    'Send a question to the citizen in the app and pause the SLA clock.',
  ],
  ['resolve', 'Resolve', ShieldCheck, 'Record a human resolution for citizen confirmation.'],
  ['escalate', 'Escalate', AlertTriangle, 'Create an alert for the responsible supervisor.'],
  [
    'reveal-identity',
    'Reveal Identity',
    Eye,
    'Access is audited. Give a specific reason to view contact details.',
  ],
] as const;

export function ActionMenu({ c, full, onSaved }: { c: CaseRecord; full: boolean; onSaved: () => void }) {
  const { user } = useAuthStore();
  const [action, setAction] = useState<ReviewActionType | null>(null);
  const [identity, showIdentity] = useState<RevealedIdentity | null>(null);
  const [text, setText] = useState('');
  const [department, setDepartment] = useState('');
  const [assignee, setAssignee] = useState('');
  const [level, setLevel] = useState('L2');
  const cache = useQueryClient();
  const departments = useQuery({
    queryKey: ['cmd', 'directory-departments'],
    enabled: action === 'reroute',
    queryFn: () => fetchDirectoryDepartments(true),
    staleTime: 60000,
    retry: 1,
  });
  const privileged = mayInspect(user?.role);
  const permitted = privileged || (user?.role === 'officer' && !restricted(c));
  const allowed = (key: ReviewActionType) =>
    key === 'reveal-identity'
      ? privileged
      : permitted &&
        !closed(c) &&
        (key !== 'accept-ai' ||
          (!!c.policy_decision &&
            !['DISPUTED', 'REOPENED', 'PENDING_CITIZEN', 'ASSIGNED', 'IN_PROGRESS'].includes(c.status))) &&
        (key !== 'request-info' || c.status !== 'PENDING_CITIZEN');
  const active = actions.find((a) => a[0] === action);
  const mutation = useMutation({
    mutationFn: ({ key, payload }: { key: ReviewActionType; payload: Record<string, unknown> }) =>
      performReviewAction(c.ticket_id, key, payload),
    retry: false,
    gcTime: 0,
    onSuccess: (result, { key }) => {
      setAction(null);
      setText('');
      setDepartment('');
      setAssignee('');
      if (key === 'reveal-identity') {
        mutation.reset();
        if (result.revealed_identity) showIdentity(result.revealed_identity);
        else toast.error('No identity information returned.');
      } else {
        toast.success(result.message);
        for (const key of ['review-queue', 'case-selector'])
          void cache.invalidateQueries({ queryKey: ['cmd', key] });
      }
      onSaved();
    },
  });
  useEffect(() => {
    if (!identity) return;
    const timeout = window.setTimeout(() => showIdentity(null), 60000);
    const hide = () => {
      if (document.hidden) showIdentity(null);
    };
    document.addEventListener('visibilitychange', hide);
    return () => {
      clearTimeout(timeout);
      document.removeEventListener('visibilitychange', hide);
    };
  }, [identity]);
  const close = () => {
    if (mutation.isPending) return;
    setAction(null);
    setText('');
    setDepartment('');
    setAssignee('');
    setLevel('L2');
    mutation.reset();
  };
  const renderActionButton = ([key, label, Icon]: (typeof actions)[number]) => {
    if (key === 'reveal-identity' && !privileged) return null;
    return (
      <Button
        key={key}
        size="sm"
        variant={key === 'accept-ai' ? 'primary' : key === 'escalate' ? 'danger' : 'secondary'}
        icon={<Icon />}
        onClick={() => setAction(key)}
        disabled={!allowed(key) || mutation.isPending}
      >
        <Tr text={label} />
      </Button>
    );
  };
  const primaryButtons = actions
    .filter(([key]) => key !== 'escalate' && key !== 'reveal-identity')
    .map(renderActionButton);
  const sensitiveButtons = actions
    .filter(([key]) => key === 'escalate' || key === 'reveal-identity')
    .map(renderActionButton);
  const history = c.timeline.filter((e) => e.actor === 'HUMAN' || e.actor === 'DEPARTMENT').reverse();
  return (
    <>
      <div className="case-actions-bar" role="toolbar" aria-label="Officer actions">
        <div className="case-buttons">{primaryButtons}</div>
        <div className="case-buttons case-buttons-end">{sensitiveButtons}</div>
      </div>
      {full && (
        <div className="case-action-body">
          <div className="case-two">
            <Panel title="Assignment & decisions" icon={ClipboardList}>
              <Facts
                rows={[
                  ['Department', c.department],
                  ['Assigned officer', c.assignee_id],
                  ['Default assignee', c.master_row?.default_assignee],
                  ['Recommendation', humanize(c.policy_decision?.decision)],
                  ['Status', humanize(c.status)],
                ]}
              />
              <small>
                <Tr
                  text={
                    closed(c)
                      ? 'This case is no longer open for review.'
                      : 'Select an action above to review its details before submitting.'
                  }
                />
              </small>
            </Panel>
            <Panel title="Internal officer notes" icon={NotebookPen}>
              <p>
                <Tr text="Private note storage is unavailable on this server." />
              </p>
              <small>
                <Tr text="Action reasons can appear in case history. Keep confidential information out of those fields." />
              </small>
            </Panel>
          </div>
          <Panel title="Action history" icon={History}>
            {!history.length && (
              <small>
                <Tr text="No officer or department events recorded." />
              </small>
            )}
            {history.map((e) => (
              <div className="case-copy" key={e.event_id}>
                <h3>
                  {humanize(e.event_type)} · {humanize(e.actor)}{' '}
                  {e.status_to && ' · ' + humanize(e.status_to)}
                </h3>
                <small>{when(e.created_at)}</small>
                <p>{e.reasoning}</p>
              </div>
            ))}
          </Panel>
        </div>
      )}
      <Modal open={!!active} title={active?.[1] ?? ''} subtitle={c.ticket_id} onClose={close}>
        {action && (
          <form
            className="case-action-form"
            onSubmit={(e) => {
              e.preventDefault();
              if (
                !allowed(action) ||
                mutation.isPending ||
                !text.trim() ||
                (action === 'reroute' && !department)
              )
                return;
              const payload = {
                'accept-ai': { reason: text.trim(), decision_id: c.policy_decision?.decision_id },
                'request-info': { question: text.trim() },
                resolve: { resolution_note: text.trim() },
                reroute: {
                  reason: text.trim(),
                  department_id: department,
                  assignee_id: assignee.trim() || undefined,
                },
                escalate: { reason: text.trim(), level },
                'reveal-identity': { reason: text.trim() },
              }[action];
              mutation.mutate({ key: action, payload });
            }}
          >
            <p>
              <Tr text={active![3]} />
            </p>
            {action === 'accept-ai' && (
              <p>
                {c.department} · {c.policy_decision?.rule_applied} · {c.policy_decision?.decision_id}
              </p>
            )}
            {action === 'reroute' && (
              <>
                {departments.error && (
                  <Button type="button" onClick={() => void departments.refetch()}>
                    Retry loading departments
                  </Button>
                )}
                <Select
                  required
                  label="Department"
                  value={department}
                  onChange={(e) => setDepartment(e.target.value)}
                >
                  <option value="">{departments.isLoading ? 'Loading…' : 'Choose a department'}</option>
                  {departments.data?.map((d) => (
                    <option value={d.department_id} key={d.department_id}>
                      {d.department_name}
                    </option>
                  ))}
                </Select>
                <Input
                  label="Assignee ID (optional)"
                  value={assignee}
                  onChange={(e) => setAssignee(e.target.value)}
                />
              </>
            )}
            {action === 'escalate' && (
              <Select
                label="Supervisor escalation level"
                value={level}
                onChange={(e) => setLevel(e.target.value)}
              >
                {['L1', 'L2', 'L3'].map((l) => (
                  <option key={l}>{l}</option>
                ))}
              </Select>
            )}
            <Textarea
              required
              rows={4}
              label={
                action === 'request-info'
                  ? 'Question and requested details'
                  : action === 'resolve'
                    ? 'Resolution summary'
                    : 'Reason'
              }
              value={text}
              onChange={(e) => setText(e.target.value)}
            />
            {(action === 'accept-ai' || action === 'resolve') && (
              <label>
                <input type="checkbox" required />{' '}
                <Tr text="I have reviewed the case and confirm this action." />
              </label>
            )}
            {mutation.error && (
              <p role="alert" className="text-block">
                {getApiErrorMessage(mutation.error, 'Unable to complete this action')}
              </p>
            )}
            <div className="case-buttons">
              <Button type="button" variant="secondary" disabled={mutation.isPending} onClick={close}>
                Cancel
              </Button>
              <Button type="submit" disabled={!allowed(action) || !text.trim()} loading={mutation.isPending}>
                Confirm {active![1]}
              </Button>
            </div>
          </form>
        )}
      </Modal>
      {identity && (
        <Modal
          open
          title="Reporter identity"
          subtitle="Audited access · Hidden after one minute"
          onClose={() => showIdentity(null)}
        >
          <Facts
            rows={[
              ['Name', identity.full_name],
              ['Email', identity.email],
              ['Phone', identity.mobile_number],
              ['Accessed', when(identity.revealed_at)],
            ]}
          />
        </Modal>
      )}
    </>
  );
}
