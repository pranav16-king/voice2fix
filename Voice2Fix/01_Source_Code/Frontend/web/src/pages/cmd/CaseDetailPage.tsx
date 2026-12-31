import { lazy, Suspense, useEffect, useState } from 'react';
import { Link, Navigate, Route, Routes, useParams } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Activity,
  BookOpen,
  BrainCircuit,
  ChevronRight,
  ClipboardList,
  ExternalLink,
  FolderSearch,
  Image,
  LayoutGrid,
  Lock,
  MapPin,
  RefreshCw,
  ShieldAlert,
} from 'lucide-react';
import { useAuthStore } from '../../store/auth';
import { getApiErrorMessage } from '../../api/client';
import { ErrorBanner, PriorityChip } from '../../components/cmd/CommandPrimitives';
import { Button, SkeletonCard, StatusChip } from '../../components/ui/Primitives';
import { formatSlaCountdown } from '../../utils/formatters';
import { Tr } from '../../i18n/TranslatorProvider';
import { CaseSelector } from './case/CaseSelector';
import { closed, getCase, humanize, restricted, traceUrl, urlFor, utc } from './case/model';
import { Overview } from './case/Overview';
import { ActionMenu } from './case/Actions';
import './case/workspace.css';
import { EscalationPanel } from '../../components/escalation/Escalation';
import { TaskBoard } from '../../components/tasks/TaskBoard';
import { MultiDeptOrchestrator } from '../../components/orchestrator/MultiDeptOrchestrator';
import { GrievanceAccountabilityCard } from '../../components/accountability/GrievanceAccountabilityCard';
import { SecurityNotice } from '../../components/security/SecurityNotice';

const Analysis = lazy(() => import('./case/Analysis'));
const PastCases = lazy(() => import('./case/PastCases'));
const Mapping = lazy(() => import('./case/Mapping'));
const Evidence = lazy(() => import('./case/Evidence'));
const Timeline = lazy(() => import('./case/Timeline'));

const tabs = [
  ['overview', 'Overview', LayoutGrid],
  ['ai-analysis', 'AI Analysis', BrainCircuit],
  ['past-cases', 'Past Cases (RAG)', BookOpen],
  ['mapping', 'Mapping & Duplicates', MapPin],
  ['evidence', 'Evidence', Image],
  ['timeline', 'Timeline', Activity],
  ['actions-notes', 'Actions & Notes', ClipboardList],
] as const;

export function CaseDetailPage() {
  const { ticketId, '*': section } = useParams();
  const { user } = useAuthStore();
  if (!ticketId) return <CaseSelector />;
  if (section !== undefined && !tabs.some(([key]) => key === section))
    return <Navigate replace to={urlFor(ticketId, 'overview')} />;
  return (
    <Workspace
      key={JSON.stringify([ticketId, user?.id, user?.role])}
      id={ticketId}
      section={section ?? 'overview'}
    />
  );
}

function Workspace({ id, section }: { id: string; section: string }) {
  const { user } = useAuthStore();
  const cache = useQueryClient();
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    if (window.scrollY > 0) window.scrollTo(0, 0);
  }, [section]);
  useEffect(() => {
    const timer = window.setInterval(() => {
      if (!document.hidden) setNow(Date.now());
    }, 30_000);
    return () => window.clearInterval(timer);
  }, []);
  const scope = ['cmd', 'case-detail', id, user?.id, user?.role] as const;
  const query = useQuery({
    queryKey: scope,
    queryFn: ({ signal }) => getCase(id, user?.role, signal),
    staleTime: Infinity,
    gcTime: 0,
    retry: false,
  });
  const c = query.data;
  const refresh = () => {
    void cache.resetQueries({ queryKey: [...scope, 'policy-preview'] });
    void cache.resetQueries({ queryKey: [...scope, 'sla'] });
    void cache.invalidateQueries({ queryKey: scope });
  };
  if (query.isLoading) return <SkeletonCard lines={7} />;
  if (query.error || !c)
    return (
      <div className="flex flex-col gap-4">
        <Link to="/cmd/cases">
          ← <Tr text="Cases & Evidence" />
        </Link>
        <ErrorBanner
          message={getApiErrorMessage(query.error, 'Unable to load this case')}
          onRetry={refresh}
        />
      </div>
    );
  const countdown = formatSlaCountdown(utc(c.sla_deadline), now);
  const sla = closed(c)
    ? 'Completed'
    : c.sla_paused || c.status === 'PENDING_CITIZEN'
      ? 'Paused'
      : countdown.text;
  const tone = sla === countdown.text ? countdown.tone : 'neutral';
  const sensitive = c.sensitive || c.master_row?.sensitive;
  const langfuseHref = traceUrl(c.langfuse_url) ?? traceUrl(c.trace_url);
  return (
    <div className="case-workspace">
      <header className="case-header">
        <div className="case-top">
          <div className="case-title">
            <span>
              <FolderSearch />
            </span>
            <div>
              <Link to="/cmd/cases">
                <Tr text="Cases & Evidence" /> <ChevronRight /> <Tr text="Case details" />
              </Link>
              <h1>{c.ticket_id}</h1>
              <p>{[c.category, c.subcategory].filter(Boolean).join(' · ')}</p>
            </div>
          </div>
          <div className="case-buttons">
            {langfuseHref && (
              <a
                href={langfuseHref}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex h-9 items-center justify-center gap-2 whitespace-nowrap rounded-[8px] border border-line bg-surface px-3 text-[13px] font-semibold text-ink transition-[background-color,color,transform,opacity] duration-120 ease-out hover:bg-raised active:scale-[0.98] cursor-pointer"
              >
                <Tr text="Open in Langfuse" />
                <ExternalLink aria-hidden="true" />
              </a>
            )}
            <Button
              variant="secondary"
              size="sm"
              loading={query.isFetching}
              icon={<RefreshCw />}
              onClick={refresh}
            >
              <Tr text="Refresh" />
            </Button>
          </div>
        </div>
        <div className="case-status">
          <StatusChip label={humanize(c.status)} tone="info" />
          {c.priority_score != null && (
            <PriorityChip score={c.priority_score} band={c.priority_band} factors={c.priority_factors} />
          )}
          <StatusChip label={sla} tone={tone} />
          {sensitive && <StatusChip label="Sensitive" tone="danger" icon={<Lock />} />}
          {(c.identity_hiding || c.master_row?.identity_hiding) && (
            <StatusChip label="Identity-Hiding" tone="warning" />
          )}
          {c.incident_id && (
            <Link
              className="case-textlink case-incident-link"
              to={'/cmd/duplicates?incident=' + encodeURIComponent(c.incident_id)}
            >
              {c.incident_id}
            </Link>
          )}
        </div>
        {restricted(c) && (
          <div role="note" className="case-warning">
            <ShieldAlert />
            <span>
              <strong>{sensitive ? 'Rule R-01 Active' : 'Restricted case'} · </strong>
              <Tr
                text={
                  sensitive
                    ? 'AI cannot close sensitive grievances. An authorized officer must review and resolve this case.'
                    : 'Keep identifying information private. Access is restricted to authorized staff.'
                }
              />
            </span>
          </div>
        )}
      </header>
      <SecurityNotice ticketId={id} />
      <EscalationPanel ticketId={id} />
      <TaskBoard ticketId={id} />
      <MultiDeptOrchestrator ticketId={id} onChanged={refresh} />
      <GrievanceAccountabilityCard ticketId={id} userRole={user?.role} />
      <div className="case-nav-shell">
        <nav className="case-tabs-bar" aria-label="Case sections">
          {tabs.map(([key, label, Icon]) => (
            <Link key={key} to={urlFor(id, key)} aria-current={key === section ? 'page' : undefined}>
              <Icon />
              <span>
                <Tr text={label} />
              </span>
            </Link>
          ))}
        </nav>
        <ActionMenu key={section} c={c} full={section === 'actions-notes'} onSaved={refresh} />
      </div>
      <Suspense fallback={<SkeletonCard lines={6} />}>
        <Routes>
          <Route index element={<Overview c={c} sla={sla} />} />
          <Route path="overview" element={<Overview c={c} sla={sla} />} />
          <Route path="ai-analysis" element={<Analysis c={c} scope={scope} />} />
          <Route path="past-cases" element={<PastCases c={c} scope={scope} />} />
          <Route path="mapping" element={<Mapping c={c} scope={scope} onSaved={refresh} />} />
          <Route path="evidence" element={<Evidence c={c} onSaved={refresh} />} />
          <Route path="timeline" element={<Timeline c={c} />} />
          <Route path="actions-notes" element={null} />
        </Routes>
      </Suspense>
    </div>
  );
}
