import React from 'react';
import type { UseQueryResult } from '@tanstack/react-query';
import {
  AlertTriangle,
  Bell,
  BellRing,
  CheckCircle2,
  Clock,
  CopyCheck,
  FileText,
  Hourglass,
  MessageSquareWarning,
  WifiOff,
} from 'lucide-react';
import type { ConnectivityOverview } from '../../../api/connectivity';
import { getApiErrorMessage } from '../../../api/client';
import { Tr } from '../../../i18n/TranslatorProvider';
import { ErrorBanner } from '../../../components/cmd/CommandPrimitives';
import { Card, SkeletonCard } from '../../../components/ui/Primitives';

interface OverviewTabProps {
  overviewQuery: UseQueryResult<ConnectivityOverview, unknown>;
}

interface KpiItem {
  label: string;
  value: number;
  icon: React.ComponentType<{ className?: string; strokeWidth?: number }>;
  valueClass: string;
}

export const OverviewTab: React.FC<OverviewTabProps> = ({ overviewQuery }) => {
  if (overviewQuery.isLoading) {
    return (
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5 gap-3">
        {Array.from({ length: 10 }).map((_, idx) => (
          <SkeletonCard key={idx} lines={1} />
        ))}
      </div>
    );
  }

  if (overviewQuery.error || !overviewQuery.data) {
    return (
      <ErrorBanner
        message={getApiErrorMessage(
          overviewQuery.error,
          'Unable to load follow-ups and connectivity overview',
        )}
        onRetry={() => void overviewQuery.refetch()}
      />
    );
  }

  const data = overviewQuery.data;

  const kpis: KpiItem[] = [
    {
      label: 'Saved Drafts',
      value: data.saved_drafts,
      icon: FileText,
      valueClass: 'text-ink',
    },
    {
      label: 'Pending Submissions',
      value: data.pending_submissions,
      icon: Clock,
      valueClass: data.pending_submissions > 0 ? 'text-ask' : 'text-ink',
    },
    {
      label: 'Recovered Submissions',
      value: data.recovered_submissions,
      icon: CheckCircle2,
      valueClass: 'text-allow',
    },
    {
      label: 'Duplicates Prevented',
      value: data.duplicates_prevented,
      icon: CopyCheck,
      valueClass: 'text-allow',
    },
    {
      label: 'Awaiting Response',
      value: data.awaiting_response,
      icon: Hourglass,
      valueClass: data.awaiting_response > 0 ? 'text-ask' : 'text-ink',
    },
    {
      label: 'Reminders Scheduled',
      value: data.reminders_scheduled,
      icon: Bell,
      valueClass: 'text-ink',
    },
    {
      label: 'Reminders Sent',
      value: data.reminders_sent,
      icon: BellRing,
      valueClass: 'text-ink',
    },
    {
      label: 'Failed Deliveries',
      value: data.failed_deliveries,
      icon: AlertTriangle,
      valueClass: data.failed_deliveries > 0 ? 'text-block' : 'text-ink',
    },
    {
      label: 'Urgent Escalations',
      value: data.urgent_escalations,
      icon: MessageSquareWarning,
      valueClass: data.urgent_escalations > 0 ? 'text-block' : 'text-ink',
    },
    {
      label: 'Resolution Feedback Pending',
      value: data.resolution_feedback_pending,
      icon: Hourglass,
      valueClass: data.resolution_feedback_pending > 0 ? 'text-ask' : 'text-ink',
    },
  ];

  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5 gap-3">
        {kpis.map((kpi) => {
          const Icon = kpi.icon;
          return (
            <Card key={kpi.label} className="flex flex-col justify-between gap-2 min-h-[96px]">
              <div className="flex items-start justify-between gap-2">
                <span className="text-[12px] font-medium text-muted leading-4">
                  <Tr text={kpi.label} />
                </span>
                <Icon className="w-4 h-4 text-muted shrink-0" strokeWidth={1.75} aria-hidden="true" />
              </div>
              <div
                className={`text-[28px] font-semibold leading-8 tabular-nums tracking-tight ${kpi.valueClass}`}
              >
                {kpi.value.toLocaleString('en-IN')}
              </div>
            </Card>
          );
        })}
      </div>

      <div className="flex items-start gap-2.5 px-3.5 py-2.5 rounded-[10px] border border-line bg-surface text-[12px] text-muted">
        <WifiOff className="w-4 h-4 text-muted shrink-0 mt-0.5" strokeWidth={1.75} aria-hidden="true" />
        <p className="leading-5">
          <Tr text="Device-only offline drafts stored on a citizen's phone are not visible in the Command Centre until the device reconnects and syncs with the server." />
        </p>
      </div>
    </div>
  );
};
