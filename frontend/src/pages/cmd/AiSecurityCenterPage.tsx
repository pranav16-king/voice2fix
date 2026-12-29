import React, { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Activity,
  FlaskConical,
  LayoutDashboard,
  RefreshCw,
  ScrollText,
  ShieldCheck,
} from 'lucide-react';
import {
  fetchSecurityOverview,
  type SecurityAnalysisResult,
} from '../../api/security';
import { Tr, useTr } from '../../i18n/TranslatorProvider';
import { PageHeader } from '../../components/cmd/CommandPrimitives';
import { Button, StatusChip } from '../../components/ui/Primitives';
import { OverviewTab } from './security/OverviewTab';
import { SandboxTab } from './security/SandboxTab';
import { EventsTab } from './security/EventsTab';
import { AuditLogsTab } from './security/AuditLogsTab';
import { EventDetailModal } from './security/EventDetailModal';

type SecurityTabId = 'overview' | 'sandbox' | 'events' | 'audit';

interface TabDef {
  id: SecurityTabId;
  label: string;
  icon: React.ComponentType<{ className?: string; strokeWidth?: number }>;
}

const SECURITY_TABS: TabDef[] = [
  { id: 'overview', label: 'Security Overview', icon: LayoutDashboard },
  { id: 'sandbox', label: 'AI Safety Sandbox', icon: FlaskConical },
  { id: 'events', label: 'Live Security Events', icon: Activity },
  { id: 'audit', label: 'Security Audit Logs', icon: ScrollText },
];

export const AiSecurityCenterPage: React.FC = () => {
  const queryClient = useQueryClient();
  const [activeTab, setActiveTab] = useState<SecurityTabId>('overview');
  const [selectedEvent, setSelectedEvent] = useState<SecurityAnalysisResult | null>(null);

  const trTitle = useTr('AI Security Center');
  const trSubtitle = useTr(
    'Prompt-injection defense, tool-authorization checks, identity protection, and isolated safety sandbox',
  );
  const trExtChip = useTr('Extension 02');
  const trPolicyLabel = useTr('Policy');

  const overviewQuery = useQuery({
    queryKey: ['cmd', 'security', 'overview'],
    queryFn: fetchSecurityOverview,
    staleTime: 15_000,
    retry: 1,
  });

  const activePolicyVersion = overviewQuery.data?.active_policy_version;

  const handleRefresh = () => {
    void queryClient.invalidateQueries({ queryKey: ['cmd', 'security'] });
  };

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        title={trTitle}
        subtitle={trSubtitle}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <StatusChip
              label={trExtChip}
              tone="neutral"
              icon={<ShieldCheck className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />}
            />
            {activePolicyVersion ? (
              <span className="inline-flex items-center h-6 px-2.5 rounded-[6px] border border-line bg-surface text-ink text-[12px] font-semibold font-mono-code tabular-nums">
                {trPolicyLabel}: {activePolicyVersion}
              </span>
            ) : null}
            <Button
              variant="secondary"
              size="sm"
              onClick={handleRefresh}
              icon={<RefreshCw className="w-4 h-4" strokeWidth={1.75} />}
            >
              <Tr text="Refresh" />
            </Button>
          </div>
        }
      />

      <div
        role="tablist"
        aria-label="AI Security Center sections"
        className="flex flex-wrap items-center gap-1 p-1 rounded-[12px] bg-surface border border-line"
      >
        {SECURITY_TABS.map((tab) => {
          const active = activeTab === tab.id;
          const Icon = tab.icon;
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              id={`sec-tab-${tab.id}`}
              aria-selected={active}
              aria-controls={`sec-panel-${tab.id}`}
              onClick={() => setActiveTab(tab.id)}
              className={`inline-flex items-center gap-2 h-9 px-3 rounded-[8px] text-[13px] font-semibold transition-colors duration-120 border cursor-pointer whitespace-nowrap ${
                active
                  ? 'bg-accent text-on-accent border-transparent'
                  : 'bg-transparent text-muted border-transparent hover:bg-raised hover:text-ink'
              }`}
            >
              <Icon className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
              <span><Tr text={tab.label} /></span>
            </button>
          );
        })}
      </div>

      <section
        role="tabpanel"
        id={`sec-panel-${activeTab}`}
        aria-labelledby={`sec-tab-${activeTab}`}
      >
        {activeTab === 'overview' ? (
          <OverviewTab
            overviewQuery={overviewQuery}
            onViewEvent={(ev) => setSelectedEvent(ev)}
            onJumpToEvents={() => setActiveTab('events')}
          />
        ) : activeTab === 'sandbox' ? (
          <SandboxTab />
        ) : activeTab === 'events' ? (
          <EventsTab onViewEvent={(ev) => setSelectedEvent(ev)} />
        ) : (
          <AuditLogsTab />
        )}
      </section>

      <EventDetailModal
        eventId={selectedEvent?.event_id ?? null}
        initialEvent={selectedEvent}
        onClose={() => setSelectedEvent(null)}
      />
    </div>
  );
};
