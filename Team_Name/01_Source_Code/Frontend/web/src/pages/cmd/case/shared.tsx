import type { ReactNode } from 'react';
import type { LucideIcon } from 'lucide-react';
import { ArrowUpRight, ShieldAlert } from 'lucide-react';
import { Tr } from '../../../i18n/TranslatorProvider';
import { UnverifiedAiBadge } from '../../../components/ui/Primitives';
import { traceUrl } from './model';

export function Panel({
  icon: Icon,
  title,
  children,
  action,
  ai = false,
}: {
  icon: LucideIcon;
  title: string;
  children: ReactNode;
  action?: ReactNode;
  ai?: boolean;
}) {
  return (
    <section className="case-panel">
      <header>
        <h2>
          <Icon />
          <Tr text={title} />
        </h2>
        {ai && <UnverifiedAiBadge />}
        {action}
      </header>
      {children}
    </section>
  );
}

export function Facts({ rows }: { rows: [string, ReactNode][] }) {
  return (
    <dl className="case-facts">
      {rows.map(([k, v]) => (
        <div key={k}>
          <dt>
            <Tr text={k} />
          </dt>
          <dd>{v == null || v === '' ? '—' : v}</dd>
        </div>
      ))}
    </dl>
  );
}
type Metric = [LucideIcon, string, ReactNode, ('good' | 'warn' | 'risk' | 'plain')?];
export function Metrics({ items }: { items: Metric[] }) {
  return (
    <div className="case-metrics">
      {items.map(([Icon, title, value, tone]) => (
        <section key={title} data-tone={tone ?? 'plain'}>
          <span>
            <Icon />
          </span>
          <div>
            <h3>
              <Tr text={title} />
            </h3>
            <strong>{value ?? '—'}</strong>
          </div>
        </section>
      ))}
    </div>
  );
}
export function Notice({ children }: { children: ReactNode }) {
  return (
    <div className="case-notice">
      <ShieldAlert />
      <div>{children}</div>
    </div>
  );
}
export function TraceLink({ url }: { url?: string | null }) {
  const href = traceUrl(url);
  return href ? (
    <a href={href} className="case-link" rel="noreferrer" target="_blank">
      <Tr text="Open in Langfuse" />
      <ArrowUpRight />
    </a>
  ) : null;
}
