import React, { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  FileText,
  LayoutDashboard,
  MessageSquareMore,
  RefreshCw,
  ScrollText,
  UserCheck,
  Wifi,
} from 'lucide-react';
import { fetchConnectivityOverview } from '../../api/connectivity';
import { Tr, useTr } from '../../i18n/TranslatorProvider';
import { PageHeader } from '../../components/cmd/CommandPrimitives';
import { Button, StatusChip } from '../../components/ui/Primitives';
import { OverviewTab } from './connectivity/OverviewTab';
import { DraftsTab } from './connectivity/DraftsTab';
import { SubmissionsTab } from './connectivity/SubmissionsTab';
import { FollowupsTab } from './connectivity/FollowupsTab';
import { EscalationsTab } from './connectivity/EscalationsTab';
import { AuditHistoryTab } from './connectivity/AuditHistoryTab';

type ConnectivityTabId =
  | 'overview'
  | 'drafts'
  | 'submissions'
  | 'followups'
  | 'escalations'
  | 'audit';

interface TabDef {
  id: ConnectivityTabId;
  label: string;
  icon: React.ComponentType<{ className?: string; strokeWidth?: number }>;
}

const CONNECTIVITY_TABS: TabDef[] = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'drafts', label: 'Draft Management', icon: FileText },
  { id: 'submissions', label: 'Submission Recovery', icon: RefreshCw },
  { id: 'followups', label: 'Citizen Follow-ups', icon: MessageSquareMore },
  { id: 'escalations', label: 'Human Escalations', icon: UserCheck },
  { id: 'audit', label: 'Audit History', icon: ScrollText },
];

export const FollowupsConnectivityPage: React.FC = () => {
  const queryClient = useQueryClient();
  const [activeTab, setActiveTab] = useState<ConnectivityTabId>('overview');

  const trTitle = useTr('Follow-ups & Connectivity');
  const trSubtitle = useTr(
    'Draft sync visibility, idempotent submission recovery, citizen follow-ups, and human escalations',
  );
  const trExtChip = useTr('Extension 05');

  const overviewQuery = useQuery({
    queryKey: ['cmd', 'connectivity', 'overview'],
    queryFn: fetchConnectivityOverview,
    staleTime: 60_000,
    retry: 1,
  });

  const handleRefresh = () => {
    void queryClient.invalidateQueries({ queryKey: ['cmd', 'connectivity'] });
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
              icon={<Wifi className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />}
            />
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
        aria-label="Follow-ups and Connectivity sections"
        className="flex flex-wrap items-center gap-1 p-1 rounded-[12px] bg-surface border border-line"
      >
        {CONNECTIVITY_TABS.map((tab) => {
          const active = activeTab === tab.id;
          const Icon = tab.icon;
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              id={`conn-tab-${tab.id}`}
              aria-selected={active}
              aria-controls={`conn-panel-${tab.id}`}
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
        id={`conn-panel-${activeTab}`}
        aria-labelledby={`conn-tab-${activeTab}`}
      >
        {activeTab === 'overview' ? (
          <OverviewTab overviewQuery={overviewQuery} />
        ) : activeTab === 'drafts' ? (
          <DraftsTab />
        ) : activeTab === 'submissions' ? (
          <SubmissionsTab />
        ) : activeTab === 'followups' ? (
          <FollowupsTab />
        ) : activeTab === 'escalations' ? (
          <EscalationsTab />
        ) : (
          <AuditHistoryTab />
        )}
      </section>
    </div>
  );
};
