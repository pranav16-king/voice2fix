import { Link } from 'react-router-dom';
import {
  ArrowUpRight,
  Clock3,
  Layers,
  Link2,
  MapPin,
  Search,
  Users,
  X,
  ZoomIn,
} from 'lucide-react';
import type { IncidentCluster, ReviewQueueItem } from '../../api/types';
import { Tr } from '../../i18n/TranslatorProvider';
import { formatIstShort } from '../../utils/formatters';
import {
  getCategoryVisual,
  isApproximateLocation,
  priorityBadgeColor,
} from './mapCategoryMeta';

export type SelectedMapTarget =
  | { kind: 'ticket'; ticket: ReviewQueueItem; exactGps: boolean }
  | { kind: 'cluster'; tickets: ReviewQueueItem[]; lat: number; lng: number }
  | { kind: 'incident'; incident: IncidentCluster; exactGps: boolean };

interface Props {
  target: SelectedMapTarget;
  onClose: () => void;
  onZoomToCluster?: (lat: number, lng: number) => void;
  onInspectIncident?: (incidentId: string) => void;
  onSelectTicket?: (ticket: ReviewQueueItem) => void;
}

export function MapPinDetailCard({
  target,
  onClose,
  onZoomToCluster,
  onInspectIncident,
  onSelectTicket,
}: Props) {
  if (target.kind === 'ticket') {
    const { ticket: t, exactGps } = target;
    const { Icon, color } = getCategoryVisual(t.category);
    const approx = isApproximateLocation(t, exactGps);
    const pColor = priorityBadgeColor(t.priority_band);
    const locLabel = t.locality || t.taluka || t.location || 'Location unavailable';
    const linkedReports = Math.max(0, t.duplicate_count || 0);

    return (
      <div className="district-pin-card" role="dialog" aria-label={`Grievance ${t.ticket_id}`}>
        <div className="district-pin-head">
          <div className="district-pin-title-wrap">
            <span
              className="district-pin-cat-icon"
              style={{ '--cat': color } as React.CSSProperties}
              aria-hidden="true"
            >
              <Icon />
            </span>
            <div className="min-w-0">
              <div className="district-pin-category">
                {t.category}
                {t.subcategory ? ` · ${t.subcategory}` : ''}
              </div>
              <div className="district-pin-id font-mono-code">{t.ticket_id}</div>
            </div>
          </div>
          <button
            type="button"
            className="district-pin-close"
            onClick={onClose}
            aria-label="Close detail card"
          >
            <X />
          </button>
        </div>

        <p className="district-pin-summary">{t.summary_en}</p>

        <div className="district-pin-meta">
          <span className="district-pin-loc">
            <MapPin aria-hidden="true" />
            <span>{locLabel}</span>
            <em className={approx ? 'is-approx' : 'is-exact'}>
              <Tr text={approx ? 'Approx.' : 'Exact GPS'} />
            </em>
          </span>

          <div className="district-pin-badges">
            <span
              className="district-pin-priority"
              style={{ '--pcol': pColor } as React.CSSProperties}
            >
              {t.priority_band} · {t.priority_score}
            </span>
            <span className="district-pin-status">{t.status.replaceAll('_', ' ')}</span>
          </div>

          <div className="district-pin-facts">
            <span>
              <Clock3 aria-hidden="true" />
              {formatIstShort(t.created_at)}
            </span>
            {linkedReports > 1 && (
              <span>
                <Link2 aria-hidden="true" />
                {linkedReports} <Tr text="reports" />
              </span>
            )}
          </div>
        </div>

        <div className="district-pin-actions">
          <Link to={'/cmd/cases/' + encodeURIComponent(t.ticket_id)} className="district-pin-cta">
            <Tr text="Open Case" />
            <ArrowUpRight />
          </Link>
        </div>
      </div>
    );
  }

  if (target.kind === 'incident') {
    const { incident: inc, exactGps } = target;
    const { Icon, color } = getCategoryVisual(inc.category);
    const pColor = priorityBadgeColor(inc.priority_band);
    const reports = Math.max(inc.member_count, inc.members.length);

    return (
      <div className="district-pin-card" role="dialog" aria-label={`Incident ${inc.incident_id}`}>
        <div className="district-pin-head">
          <div className="district-pin-title-wrap">
            <span
              className="district-pin-cat-icon"
              style={{ '--cat': color } as React.CSSProperties}
              aria-hidden="true"
            >
              <Icon />
            </span>
            <div className="min-w-0">
              <div className="district-pin-category">
                {inc.category}
                {inc.subcategory ? ` · ${inc.subcategory}` : ''}
              </div>
              <div className="district-pin-id font-mono-code">{inc.incident_id}</div>
            </div>
          </div>
          <button
            type="button"
            className="district-pin-close"
            onClick={onClose}
            aria-label="Close detail card"
          >
            <X />
          </button>
        </div>

        {inc.summary_en && <p className="district-pin-summary">{inc.summary_en}</p>}

        <div className="district-pin-meta">
          <span className="district-pin-loc">
            <MapPin aria-hidden="true" />
            <span>{inc.location_label}</span>
            <em className={exactGps ? 'is-exact' : 'is-approx'}>
              <Tr text={exactGps ? 'Cluster centroid' : 'Approx.'} />
            </em>
          </span>

          <div className="district-pin-badges">
            <span
              className="district-pin-priority"
              style={{ '--pcol': pColor } as React.CSSProperties}
            >
              {inc.priority_band} · {inc.priority_score}
            </span>
            <span className="district-pin-status">{inc.status.replaceAll('_', ' ')}</span>
            {inc.is_chronic && <span className="district-pin-status is-chronic">CHRONIC</span>}
          </div>

          <div className="district-pin-facts">
            <span>
              <Link2 aria-hidden="true" />
              {reports} <Tr text="linked reports" />
            </span>
            <span>
              <Users aria-hidden="true" />
              {inc.unique_reporters} <Tr text="reporters" />
            </span>
            {inc.last_reported_at && (
              <span>
                <Clock3 aria-hidden="true" />
                {formatIstShort(inc.last_reported_at)}
              </span>
            )}
          </div>
        </div>

        <div className="district-pin-actions">
          {onInspectIncident && (
            <button
              type="button"
              className="district-pin-cta"
              onClick={() => onInspectIncident(inc.incident_id)}
            >
              <Search />
              <Tr text="Inspect" />
            </button>
          )}
        </div>
      </div>
    );
  }

  // Spatial cluster of real exact-GPS tickets
  const { tickets, lat, lng } = target;
  return (
    <div
      className="district-pin-card"
      role="dialog"
      aria-label={`Cluster of ${tickets.length} grievances`}
    >
      <div className="district-pin-head">
        <div className="district-pin-title-wrap">
          <span className="district-pin-cluster-badge tabular-nums" aria-hidden="true">
            {tickets.length}
          </span>
          <div className="min-w-0">
            <div className="district-pin-category">
              <Layers className="inline w-3.5 h-3.5 mr-1 align-text-bottom" aria-hidden="true" />
              <Tr text="Clustered grievances" />
            </div>
            <div className="district-pin-id tabular-nums">
              {tickets.length} <Tr text="mapped tickets here" />
            </div>
          </div>
        </div>
        <button
          type="button"
          className="district-pin-close"
          onClick={onClose}
          aria-label="Close detail card"
        >
          <X />
        </button>
      </div>

      <div className="district-pin-cluster-list">
        {tickets.slice(0, 6).map((t) => {
          const { Icon, color } = getCategoryVisual(t.category);
          return (
            <button
              key={t.ticket_id}
              type="button"
              className="district-pin-cluster-item"
              onClick={() => onSelectTicket?.(t)}
            >
              <span
                className="district-rail-icon"
                style={{ '--cat': color } as React.CSSProperties}
                aria-hidden="true"
              >
                <Icon />
              </span>
              <span className="min-w-0 flex-1 text-left">
                <b className="block truncate">{t.category}</b>
                <small className="block truncate font-mono-code">
                  {t.ticket_id} · {t.locality || t.taluka || t.location}
                </small>
              </span>
              <span
                className="district-pin-priority is-mini"
                style={{ '--pcol': priorityBadgeColor(t.priority_band) } as React.CSSProperties}
              >
                {t.priority_band}
              </span>
            </button>
          );
        })}
        {tickets.length > 6 && (
          <div className="district-pin-more tabular-nums">
            +{tickets.length - 6} <Tr text="more in this area — zoom in to inspect all" />
          </div>
        )}
      </div>

      {onZoomToCluster && (
        <div className="district-pin-actions">
          <button
            type="button"
            className="district-pin-cta"
            onClick={() => onZoomToCluster(lat, lng)}
          >
            <ZoomIn />
            <Tr text="Zoom in" />
          </button>
        </div>
      )}
    </div>
  );
}
