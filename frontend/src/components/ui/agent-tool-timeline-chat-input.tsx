import React, { useState } from 'react';
import { ArrowUp, Check, ChevronDown, CircleAlert, LoaderCircle, Mic, Square } from 'lucide-react';

export type AgentToolStatus = 'idle' | 'running' | 'answering' | 'done';
export type AgentCallStatus = 'queued' | 'running' | 'done' | 'error';
export type AgentToolCall = {
  id: string;
  tool: string;
  title: string;
  status: AgentCallStatus;
  durationMs?: number;
  detail?: string;
};

export type AgentToolTimelineChatInputProps = {
  status?: AgentToolStatus;
  calls?: AgentToolCall[];
  value: string;
  onValueChange: (value: string) => void;
  onSubmit: () => void;
  onVoice?: () => void;
  onStop?: () => void;
  placeholder?: string;
  disabled?: boolean;
};

/** Timeline entries are supplied strictly by real grievance intake responses. */
export const AgentToolTimelineChatInput: React.FC<AgentToolTimelineChatInputProps> = ({
  status = 'idle',
  calls = [],
  value,
  onValueChange,
  onSubmit,
  onVoice,
  onStop,
  placeholder = 'Describe your civic issue or ask a question',
  disabled = false,
}) => {
  const [expanded, setExpanded] = useState(status === 'running');
  const isBusy = status === 'running' || status === 'answering';
  const canSubmit = value.trim().length > 0 && !disabled && !isBusy;

  return (
    <section
      className="rounded-[12px] border border-line bg-surface p-3 sm:p-4"
      aria-label="Assistant activity and message input"
    >
      {(calls.length > 0 || isBusy) && (
        <div className="mb-3 overflow-hidden rounded-[8px] border border-line bg-bg">
          <button
            type="button"
            onClick={() => setExpanded((open) => !open)}
            className="flex min-h-9 w-full items-center justify-between gap-2 px-3 text-left text-[13px] font-semibold text-ink cursor-pointer"
            aria-expanded={expanded}
          >
            <span className="flex items-center gap-2">
              {isBusy ? (
                <LoaderCircle size={15} className="animate-spin text-ask" />
              ) : (
                <Check size={15} className="text-allow" />
              )}
              <span>{isBusy ? 'Analyzing request' : 'Grievance analysis trace'}</span>
              {calls.length > 0 ? (
                <span className="text-[12px] font-normal text-muted">
                  · {calls.length} steps
                </span>
              ) : null}
            </span>
            <ChevronDown
              size={16}
              className={`text-muted transition-transform ${expanded ? 'rotate-180' : ''}`}
            />
          </button>
          {expanded && (
            <ol className="space-y-2 border-t border-line px-3 py-3">
              {calls.map((call) => (
                <li key={call.id} className="flex items-start gap-2 text-[13px] text-ink">
                  <span className="mt-0.5 shrink-0">
                    {call.status === 'error' ? (
                      <CircleAlert size={15} className="text-block" />
                    ) : call.status === 'running' ? (
                      <LoaderCircle size={15} className="animate-spin text-ask" />
                    ) : (
                      <Check size={15} className="text-allow" />
                    )}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="font-semibold">{call.title}</span>
                    {call.tool && call.tool !== 'api' ? (
                      <span className="ml-2 font-mono-code text-[11px] px-1.5 py-0.5 rounded-[4px] bg-raised text-muted border border-line">
                        {call.tool}
                      </span>
                    ) : null}
                    {call.detail && (
                      <span className="mt-0.5 block whitespace-pre-wrap text-[12px] text-muted">
                        {call.detail}
                      </span>
                    )}
                  </span>
                  {Number.isFinite(call.durationMs) && (call.durationMs ?? 0) > 0 && (
                    <span className="shrink-0 font-mono-code text-[11px] text-muted tabular-nums">
                      {(call.durationMs ?? 0) < 1000
                        ? `${call.durationMs}ms`
                        : `${((call.durationMs ?? 0) / 1000).toFixed(1)}s`}
                    </span>
                  )}
                </li>
              ))}
              {isBusy && calls.length === 0 && (
                <li className="text-[12px] text-muted">
                  Checking intent and running backend grievance classification...
                </li>
              )}
            </ol>
          )}
        </div>
      )}

      <form
        onSubmit={(event) => {
          event.preventDefault();
          if (canSubmit) onSubmit();
        }}
        className="flex items-end gap-2 rounded-[10px] border border-line bg-bg p-1.5"
      >
        {onVoice && (
          <button
            type="button"
            disabled={disabled || isBusy}
            onClick={onVoice}
            aria-label="Speak your message"
            title="Speak your message"
            className="grid size-9 shrink-0 place-items-center rounded-[8px] border border-line bg-raised text-ink hover:bg-surface disabled:opacity-45 cursor-pointer"
          >
            <Mic size={17} />
          </button>
        )}
        <textarea
          value={value}
          onChange={(event) => onValueChange(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Enter' && !event.shiftKey) {
              event.preventDefault();
              if (canSubmit) onSubmit();
            }
          }}
          rows={1}
          maxLength={1500}
          placeholder={placeholder}
          disabled={disabled || isBusy}
          className="max-h-32 min-h-9 min-w-0 flex-1 resize-y bg-transparent px-2.5 py-1.5 text-[14px] text-ink placeholder:text-muted outline-none disabled:opacity-60"
        />
        {isBusy ? (
          <button
            type="button"
            onClick={onStop}
            aria-label="Stop waiting"
            className="grid size-9 shrink-0 place-items-center rounded-[8px] border border-line bg-surface text-ink hover:bg-raised cursor-pointer"
          >
            <Square size={14} />
          </button>
        ) : (
          <button
            type="submit"
            disabled={!canSubmit}
            aria-label="Send message"
            className="grid size-9 shrink-0 place-items-center rounded-[8px] bg-accent text-on-accent disabled:opacity-45 cursor-pointer"
          >
            <ArrowUp size={18} />
          </button>
        )}
      </form>
    </section>
  );
};
