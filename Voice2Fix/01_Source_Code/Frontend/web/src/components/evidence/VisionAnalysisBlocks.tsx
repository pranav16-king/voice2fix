import React from 'react';
import { StatusChip } from '../ui/Primitives';
import { label } from './shared';

interface DetectedIssue {
  category?: string | null;
  subcategory?: string | null;
  department?: string | null;
  visible_objects?: string[];
  observation?: string;
  severity?: string | null;
  emergency_risk?: string | null;
  confidence?: number | null;
  explanation?: string;
}

export function yesNoTone(val: unknown): 'success' | 'danger' | 'warning' | 'neutral' {
  const s = String(val ?? '').toLowerCase();
  if (s === 'yes') return 'success';
  if (s === 'no') return 'danger';
  if (s === 'unclear') return 'warning';
  return 'neutral';
}

export const BeforeAnalysisBlock: React.FC<{
  note: Record<string, unknown>;
  title?: string;
}> = ({ note, title = 'Before-Image AI Analysis' }) => {
  const observation =
    (typeof note.observation === 'string' && note.observation) ||
    (typeof note.observations === 'string' && note.observations) ||
    (typeof note.summary === 'string' && note.summary) ||
    '';
  const issues = Array.isArray(note.detected_issues)
    ? (note.detected_issues as DetectedIssue[])
    : [];
  const suggestedCat = typeof note.suggested_category === 'string' ? note.suggested_category : null;
  const suggestedSub =
    typeof note.suggested_subcategory === 'string' ? note.suggested_subcategory : null;
  const suggestedDept =
    typeof note.suggested_department === 'string' ? note.suggested_department : null;
  const report = typeof note.inspection_report === 'string' ? note.inspection_report : null;
  const limitations = Array.isArray(note.limitations)
    ? (note.limitations as string[]).filter(Boolean)
    : [];
  const model = typeof note.model === 'string' ? note.model : null;
  const quality =
    note.image_quality && typeof note.image_quality === 'object'
      ? (note.image_quality as { width?: number; height?: number; issues?: string[] })
      : null;

  return (
    <div className="rounded-[8px] border border-line bg-surface p-2.5 flex flex-col gap-1.5 text-[12px]">
      <div className="flex flex-wrap items-center justify-between gap-1">
        <span className="font-semibold text-ink">{title}</span>
        {model ? <span className="text-[11px] text-muted">{model}</span> : null}
      </div>
      {observation ? <p className="text-ink leading-5">{observation}</p> : null}
      {suggestedCat || suggestedDept ? (
        <div className="flex flex-wrap gap-1.5 items-center">
          {suggestedCat ? (
            <StatusChip
              label={`${suggestedCat}${suggestedSub ? ` · ${suggestedSub}` : ''}`}
              tone="neutral"
            />
          ) : null}
          {suggestedDept ? <StatusChip label={suggestedDept} tone="neutral" /> : null}
          {note.relevant_to_draft === false ? (
            <StatusChip label="Mismatch with complaint" tone="danger" />
          ) : null}
        </div>
      ) : null}
      {issues.length > 0 ? (
        <ul className="space-y-1.5 pt-1 border-t border-line/60">
          {issues.map((iss, idx) => (
            <li key={idx} className="text-[12px] text-ink">
              <div className="flex flex-wrap items-center gap-1.5">
                <strong>
                  {iss.category || 'Detected issue'}
                  {iss.subcategory ? ` · ${iss.subcategory}` : ''}
                </strong>
                {iss.severity ? (
                  <StatusChip
                    label={iss.severity}
                    tone={iss.severity === 'P1' ? 'danger' : 'warning'}
                  />
                ) : null}
                {iss.emergency_risk === 'YES' ? (
                  <StatusChip label="Emergency risk" tone="danger" />
                ) : null}
                {typeof iss.confidence === 'number' ? (
                  <span className="text-[11px] text-muted">
                    {Math.round(iss.confidence * 100)}% conf.
                  </span>
                ) : null}
              </div>
              {iss.visible_objects && iss.visible_objects.length > 0 ? (
                <p className="text-muted mt-0.5">
                  Visible in image: {iss.visible_objects.join(', ')}
                </p>
              ) : null}
              {iss.observation ? <p className="text-muted mt-0.5">{iss.observation}</p> : null}
            </li>
          ))}
        </ul>
      ) : null}
      {report ? <p className="text-muted">{report}</p> : null}
      {quality?.width && quality?.height ? (
        <p className="text-[11px] text-muted">
          Image: {quality.width}×{quality.height}px
          {quality.issues && quality.issues.length > 0 ? ` · ${quality.issues.join(', ')}` : ''}
        </p>
      ) : null}
      {limitations.length > 0 ? (
        <p className="text-[11px] text-muted">Limits: {limitations.join(' ')}</p>
      ) : null}
    </div>
  );
};

export const AfterComparisonBlock: React.FC<{
  result: Record<string, unknown>;
  workOrderId?: string;
}> = ({ result, workOrderId }) => {
  const isPair = result.mode === 'before_after_comparison' || 'improvement' in result;
  const observations =
    (typeof result.observations === 'string' && result.observations) ||
    (typeof result.observation === 'string' && result.observation) ||
    '';
  const limitations = typeof result.limitations === 'string' ? result.limitations : '';
  const model = typeof result.model === 'string' ? result.model : null;

  return (
    <div className="rounded-[8px] border border-line bg-surface p-2.5 flex flex-col gap-1.5 text-[12px]">
      <div className="flex flex-wrap items-center justify-between gap-1">
        <span className="font-semibold text-ink">
          {isPair ? 'Before ↔ After Work Verification' : 'After-Image Verification'}
          {workOrderId ? ` (${workOrderId})` : ''}
        </span>
        {model ? <span className="text-[11px] text-muted">{model}</span> : null}
      </div>
      <div className="flex flex-wrap gap-1.5">
        {result.before_matches_complaint !== undefined ? (
          <StatusChip
            label={`Matches complaint: ${label(String(result.before_matches_complaint))}`}
            tone={yesNoTone(result.before_matches_complaint)}
          />
        ) : null}
        {result.same_location !== undefined ? (
          <StatusChip
            label={`Same location: ${label(String(result.same_location))}`}
            tone={yesNoTone(result.same_location)}
          />
        ) : null}
        {result.improvement !== undefined ? (
          <StatusChip
            label={`Work improved: ${label(String(result.improvement))}`}
            tone={yesNoTone(result.improvement)}
          />
        ) : null}
        {result.appears_resolved !== undefined ? (
          <StatusChip
            label={`Resolved: ${label(String(result.appears_resolved))}`}
            tone={yesNoTone(result.appears_resolved)}
          />
        ) : null}
      </div>
      {observations ? <p className="text-ink leading-5">{observations}</p> : null}
      {limitations ? <p className="text-[11px] text-muted">Limits: {limitations}</p> : null}
      <p className="text-[11px] text-muted">
        Unverified AI observation — a human officer makes the final approval decision.
      </p>
    </div>
  );
};
