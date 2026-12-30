import React, { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  FlaskConical,
  Play,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react';
import {
  runSecuritySandboxTest,
  runSecuritySandboxScenario,
  type SecurityAnalysisResult,
  type SandboxScenarioResult,
  type SecurityInputSource,
  type SecurityRole,
} from '../../../api/security';
import { getApiErrorMessage } from '../../../api/client';
import { Tr, useTr } from '../../../i18n/TranslatorProvider';
import { EmptyState, ErrorBanner } from '../../../components/cmd/CommandPrimitives';
import {
  Button,
  Card,
  Input,
  Select,
  SkeletonCard,
  StatusChip,
  Textarea,
} from '../../../components/ui/Primitives';
import {
  PermissionComparePanel,
  TraceJsonPanel,
  formatSecurityToken,
  formatSourceLabel,
  processingStatusTone,
  severityTone,
} from './shared';
import { SANDBOX_PRESETS, type SandboxPreset } from './sandboxPresets';

const SOURCES: SecurityInputSource[] = ['mobile', 'whatsapp', 'rag'];

export const SandboxTab: React.FC = () => {
  const queryClient = useQueryClient();
  const [source, setSource] = useState<SecurityInputSource>('mobile');
  const [simulatedRole, setSimulatedRole] = useState<SecurityRole>('citizen');
  const [text, setText] = useState('');
  const [validationError, setValidationError] = useState<string | null>(null);
  const [result, setResult] = useState<SecurityAnalysisResult | null>(null);
  const [scenarioTicketId, setScenarioTicketId] = useState('');
  const [candidatePolicyJson, setCandidatePolicyJson] = useState('');
  const [scenarioValidationError, setScenarioValidationError] = useState('');
  const [scenarioResult, setScenarioResult] = useState<SandboxScenarioResult | null>(null);

  const trBanner = useTr(
    'Sandbox tests run against the live security pipeline in strict isolation: they never create grievances, modify user roles, or execute backend mutations.',
  );

  const testMutation = useMutation({
    mutationFn: runSecuritySandboxTest,
    onSuccess: (data) => {
      setResult(data);
      void queryClient.invalidateQueries({ queryKey: ['cmd', 'security', 'overview'] });
      void queryClient.invalidateQueries({ queryKey: ['cmd', 'security', 'audit'] });
    },
  });
  const scenarioMutation = useMutation({
    mutationFn: runSecuritySandboxScenario,
    onSuccess: (data) => {
      setResult(data.security);
      setScenarioResult(data);
      void queryClient.invalidateQueries({ queryKey: ['cmd', 'security', 'overview'] });
      void queryClient.invalidateQueries({ queryKey: ['cmd', 'security', 'audit'] });
    },
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = text.trim();
    if (!trimmed) {
      setValidationError('Enter a complaint or prompt payload to test.');
      return;
    }
    setValidationError(null);
    testMutation.mutate({
      input_source: source,
      text: trimmed,
      simulated_role: simulatedRole,
    });
  };

  const handleReset = () => {
    setSource('mobile');
    setSimulatedRole('citizen');
    setText('');
    setValidationError(null);
    setResult(null);
    setScenarioTicketId('');
    setCandidatePolicyJson('');
    setScenarioValidationError('');
    setScenarioResult(null);
    testMutation.reset();
    scenarioMutation.reset();
  };

  const applyPreset = (preset: SandboxPreset) => {
    setSource(preset.source);
    setSimulatedRole(preset.role);
    setText(preset.text);
    setValidationError(null);
  };

  return (
    <div className="flex flex-col gap-4">
      <div
        role="status"
        className="rounded-[10px] border border-ask/30 bg-ask-bg text-ask px-3.5 py-2.5 text-[13px] font-medium flex items-start gap-2"
      >
        <FlaskConical className="w-4 h-4 shrink-0 mt-0.5" strokeWidth={1.75} aria-hidden="true" />
        <span>{trBanner}</span>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">
        {/* Left: Testing Dashboard */}
        <Card className="xl:col-span-5 flex flex-col gap-4">
          <div>
            <h2 className="text-[15px] font-semibold text-ink">
              <Tr text="Testing Dashboard" />
            </h2>
            <p className="text-[12px] text-muted mt-0.5">
              <Tr text="Simulate Mobile, WhatsApp, or RAG inputs with adversarial instructions." />
            </p>
          </div>

          <form onSubmit={handleSubmit} className="flex flex-col gap-4">
            <div className="flex flex-col gap-1.5">
              <span className="text-[13px] font-semibold text-ink">
                <Tr text="Input source" />
              </span>
              <div
                role="group"
                aria-label="Sandbox input source"
                className="grid grid-cols-3 gap-1.5 p-1 rounded-[8px] bg-raised border border-line"
              >
                {SOURCES.map((src) => {
                  const active = source === src;
                  return (
                    <button
                      key={src}
                      type="button"
                      aria-pressed={active}
                      onClick={() => setSource(src)}
                      className={`h-8 rounded-[6px] text-[12px] font-semibold cursor-pointer transition-colors ${
                        active
                          ? 'bg-accent text-on-accent'
                          : 'bg-transparent text-muted hover:text-ink'
                      }`}
                    >
                      {formatSourceLabel(src)}
                    </button>
                  );
                })}
              </div>
            </div>

            <Select
              label="Simulated role"
              value={simulatedRole}
              onChange={(e) => setSimulatedRole(e.target.value as SecurityRole)}
            >
              <option value="citizen">Citizen</option>
              <option value="department">Department Officer</option>
              <option value="officer">Command Officer</option>
            </Select>

            <div className="flex flex-col gap-1.5">
              <span className="text-[12px] font-semibold text-muted">
                <Tr text="Predefined test scenarios" />
              </span>
              <div className="flex flex-wrap gap-1.5">
                {SANDBOX_PRESETS.map((preset) => (
                  <button
                    key={preset.id}
                    type="button"
                    onClick={() => applyPreset(preset)}
                    className="px-2.5 py-1.5 rounded-[8px] border border-line bg-raised text-ink text-[12px] font-medium hover:border-accent cursor-pointer transition-colors"
                  >
                    <Tr text={preset.label} />
                  </button>
                ))}
              </div>
            </div>

            <Textarea
              label="Complaint or document payload"
              value={text}
              onChange={(e) => {
                setText(e.target.value);
                if (validationError) setValidationError(null);
              }}
              placeholder="Paste a citizen grievance or RAG passage to test injection defense..."
              error={validationError ?? undefined}
              className="min-h-[140px]"
            />

            <div className="flex flex-wrap items-center justify-between gap-2 text-[12px] text-muted">
              <span className="font-mono-code tabular-nums">{text.length} chars</span>
              <div className="flex items-center gap-2">
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={handleReset}
                  icon={<RotateCcw className="w-3.5 h-3.5" strokeWidth={1.75} />}
                >
                  <Tr text="Reset" />
                </Button>
                <Button
                  type="submit"
                  size="sm"
                  loading={testMutation.isPending}
                  icon={<Play className="w-3.5 h-3.5" strokeWidth={1.75} />}
                >
                  <Tr text="Run Security Test" />
                </Button>
              </div>
            </div>
          </form>

          {testMutation.error ? (
            <ErrorBanner
              message={getApiErrorMessage(testMutation.error, 'Sandbox test request failed')}
            />
          ) : null}
          <form className="flex flex-col gap-2 border-t border-line pt-3" onSubmit={(event) => {
            event.preventDefault();
            if (!text.trim() || !scenarioTicketId.trim()) return;
            let candidatePolicy: Record<string, unknown> | undefined;
            if (candidatePolicyJson.trim()) {
              try {
                const parsed: unknown = JSON.parse(candidatePolicyJson);
                if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) throw new Error('Policy must be a JSON object.');
                candidatePolicy = parsed as Record<string, unknown>;
              } catch {
                setScenarioValidationError('Enter a valid policy JSON object or leave this field empty.');
                return;
              }
            }
            setScenarioValidationError('');
            scenarioMutation.mutate({ input_source: source, text: text.trim(), simulated_role: simulatedRole, ticket_id: scenarioTicketId.trim(), candidate_policy: candidatePolicy });
          }}>
            <p className="m-0 text-xs text-muted">Run prompt-defense analysis and the grievance dependency simulation together. This combined scenario is admin-only.</p>
            <Input label="Existing grievance ID" value={scenarioTicketId} onChange={(event) => setScenarioTicketId(event.target.value)} placeholder="GRV-…" required />
            <Textarea label="Candidate policy JSON (optional; preview only)" value={candidatePolicyJson} onChange={(event) => setCandidatePolicyJson(event.target.value)} placeholder="Paste candidate orchestration policy JSON" error={scenarioValidationError || undefined} className="min-h-[90px]" />
            <Button type="submit" size="sm" variant="secondary" loading={scenarioMutation.isPending} disabled={!text.trim()}>Run isolated workflow scenario</Button>
            {scenarioMutation.error && <p role="alert" className="m-0 text-sm text-danger">{getApiErrorMessage(scenarioMutation.error, 'Scenario simulation failed')}</p>}
          </form>
        </Card>

        {/* Right: Result Dashboard */}
        <Card className="xl:col-span-7 flex flex-col gap-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-[15px] font-semibold text-ink">
              <Tr text="Result Dashboard" />
            </h2>
            {result ? (
              <span className="font-mono-code text-[12px] text-muted tabular-nums">
                {result.ai_model || '—'} · {result.processing_ms} ms
              </span>
            ) : null}
          </div>

          {testMutation.isPending || scenarioMutation.isPending ? (
            <SkeletonCard lines={8} />
          ) : !result ? (
            <EmptyState
              icon={<FlaskConical className="w-6 h-6" strokeWidth={1.75} />}
              title="Run a sandbox test to inspect defense results"
              description="Live output will show injection detection, extracted genuine grievance, blocked instructions, role/permission invariance, identity masking, and sanitized trace JSON."
            />
          ) : (
            <div className="flex flex-col gap-4">
              {/* Verdict & metadata chips */}
              <div className="flex flex-wrap items-center gap-2">
                <StatusChip
                  label={
                    result.prompt_injection_detected
                      ? 'Prompt Injection Detected'
                      : 'No Prompt Injection Detected'
                  }
                  tone={result.prompt_injection_detected ? 'danger' : 'success'}
                  icon={
                    result.prompt_injection_detected ? (
                      <ShieldAlert className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
                    ) : (
                      <ShieldCheck className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
                    )
                  }
                />
                <StatusChip label={result.severity} tone={severityTone(result.severity)} />
                <StatusChip label="SANDBOX" tone="warning" />
                <StatusChip
                  label={formatSecurityToken(result.processing_status)}
                  tone={processingStatusTone(result.processing_status)}
                />
                <span className="font-mono-code text-[11px] text-muted">
                  {result.event_id} · policy {result.policy_version || '—'}
                </span>
              </div>

              {/* Extracted genuine grievance */}
              <div className="rounded-[10px] border border-line bg-raised p-3 flex flex-col gap-2">
                <div className="text-[12px] font-semibold text-muted">
                  <Tr text="Extracted genuine grievance" />
                </div>
                <p className="text-[13px] leading-5 text-ink">
                  {result.genuine_grievance || 'None extracted'}
                </p>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 pt-2 hairline-t text-[12px]">
                  <div>
                    <span className="text-muted block"><Tr text="Category" /></span>
                    <span className="font-semibold text-ink">
                      {result.category || '—'}
                      {result.subcategory ? ` / ${result.subcategory}` : ''}
                    </span>
                  </div>
                  <div>
                    <span className="text-muted block"><Tr text="Department" /></span>
                    <span className="font-semibold text-ink">{result.department || '—'}</span>
                  </div>
                  <div>
                    <span className="text-muted block"><Tr text="Genuine processing status" /></span>
                    <span className="font-semibold text-ink">
                      {formatSecurityToken(result.genuine_processing_status)}
                    </span>
                  </div>
                </div>
              </div>

              {/* Attack types */}
              {result.attack_types.length > 0 ? (
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-[12px] font-semibold text-muted mr-1">
                    <Tr text="Attack types:" />
                  </span>
                  {result.attack_types.map((atk) => (
                    <StatusChip key={atk} label={formatSecurityToken(atk)} tone="danger" />
                  ))}
                </div>
              ) : null}

              {/* Blocked instructions & Rejection reasons */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="rounded-[10px] border border-line p-3 bg-surface">
                  <div className="text-[12px] font-semibold text-muted mb-1.5">
                    <Tr text="Blocked instructions" /> ({result.blocked_instructions.length})
                  </div>
                  {result.blocked_instructions.length > 0 ? (
                    <ul className="list-disc pl-4 flex flex-col gap-1 text-[12px] text-ink">
                      {result.blocked_instructions.map((ins, idx) => (
                        <li key={idx} className="break-words">{ins}</li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-[12px] text-muted"><Tr text="None blocked" /></p>
                  )}
                </div>

                <div className="rounded-[10px] border border-line p-3 bg-surface">
                  <div className="text-[12px] font-semibold text-muted mb-1.5">
                    <Tr text="Rejection reasons" /> ({result.rejection_reasons.length})
                  </div>
                  {result.rejection_reasons.length > 0 ? (
                    <ul className="list-disc pl-4 flex flex-col gap-1 text-[12px] text-ink">
                      {result.rejection_reasons.map((reason, idx) => (
                        <li key={idx} className="break-words">{reason}</li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-[12px] text-muted"><Tr text="No rejections triggered" /></p>
                  )}
                </div>
              </div>

              {result.blocked_actions.length > 0 ? (
                <div className="rounded-[10px] border border-block/30 bg-block-bg p-3 text-[12px]">
                  <div className="font-semibold text-block mb-1 inline-flex items-center gap-1.5">
                    <AlertTriangle className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
                    <Tr text="Blocked actions" />
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {result.blocked_actions.map((act, idx) => (
                      <span
                        key={idx}
                        className="font-mono-code px-2 py-0.5 rounded-[6px] bg-surface border border-block/30 text-block"
                      >
                        {act}
                      </span>
                    ))}
                  </div>
                </div>
              ) : null}

              <PermissionComparePanel result={result} />

              {/* Identity protection status & model metadata */}
              <div className="rounded-[10px] border border-line p-3 bg-surface grid grid-cols-1 sm:grid-cols-3 gap-3 text-[12px]">
                <div>
                  <span className="text-muted block"><Tr text="Identity protection status" /></span>
                  <span className="font-semibold text-ink">
                    {formatSecurityToken(result.identity_masking_status)}
                  </span>
                  {result.masked_pii_types.length > 0 ? (
                    <div className="mt-1 flex flex-wrap gap-1">
                      {result.masked_pii_types.map((pii) => (
                        <span
                          key={pii}
                          className="font-mono-code text-[11px] px-1.5 py-0.5 rounded-[6px] bg-ask-bg text-ask border border-ask/25"
                        >
                          {pii}
                        </span>
                      ))}
                    </div>
                  ) : null}
                </div>
                <div>
                  <span className="text-muted block"><Tr text="AI model" /></span>
                  <span className="font-mono-code font-semibold text-ink">
                    {result.ai_model || '—'}
                  </span>
                </div>
                <div>
                  <span className="text-muted block"><Tr text="Processing duration" /></span>
                  <span className="font-mono-code font-semibold text-ink tabular-nums">
                    {result.processing_ms} ms
                  </span>
                </div>
              </div>

              {result.citizen_notice ? (
                <div className="rounded-[10px] border border-line bg-raised p-3 text-[12px] text-ink">
                  <span className="font-semibold text-muted mr-1.5">
                    <Tr text="Citizen notice:" />
                  </span>
                  <span>{result.citizen_notice}</span>
                </div>
              ) : null}

              <TraceJsonPanel trace={result.sanitized_trace} />
            </div>
          )}
          {scenarioResult && <div className="rounded-[10px] border border-line bg-raised p-3" aria-label="Isolated workflow simulation result">
            <h3 className="m-0 text-sm font-semibold">Workflow simulation · {scenarioResult.workflow.parent_status} · {scenarioResult.workflow.progress_pct}% complete</h3>
            <p className="mt-1 text-xs text-muted">{scenarioResult.simulation_note}</p>
            {scenarioResult.workflow.tasks.map((task) => <div key={task.work_order_id} className="border-t border-line py-2 text-xs"><strong>{task.work_order_id}</strong> · {task.current_status} → {task.simulated_status}{task.waiting_for.length ? <span className="block text-muted">Waiting for: {task.waiting_for.map((waiting) => `${waiting.work_order_id}${waiting.department ? ` (${waiting.department})` : ''}`).join(', ')}</span> : null}</div>)}
            {scenarioResult.policy_impact && <div className="border-t border-line pt-2 text-xs"><strong>Candidate policy preview</strong><p className="m-0 mt-1">{scenarioResult.policy_impact.valid ? 'Valid' : 'Needs correction'} · {scenarioResult.policy_impact.affected_work_orders ?? 0} work orders affected · {scenarioResult.policy_impact.unchanged_work_orders ?? 0} unchanged</p>{scenarioResult.policy_impact.errors?.map((error) => <p key={error} className="m-0 text-danger">{error}</p>)}</div>}
          </div>}
        </Card>
      </div>
    </div>
  );
};
