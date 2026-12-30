import { ChevronsLeft, ChevronsRight, Flame, RotateCcw } from 'lucide-react';
import { Tr } from '../../i18n/TranslatorProvider';
import { getCategoryVisual } from './mapCategoryMeta';

export interface RailCategoryStat {
  name: string;
  count: number;
  visible: boolean;
}

interface Props {
  open: boolean;
  onToggleOpen: () => void;
  categories: RailCategoryStat[];
  onToggleCategory: (categoryName: string) => void;
  exactCount: number;
  approxCount: number;
  heatEnabled: boolean;
  hasActiveOverrides: boolean;
  onReset: () => void;
}

export function MapOverlayRail({
  open,
  onToggleOpen,
  categories,
  onToggleCategory,
  exactCount,
  approxCount,
  heatEnabled,
  hasActiveOverrides,
  onReset,
}: Props) {
  if (!open) {
    return (
      <button
        type="button"
        className="district-rail-pill"
        onClick={onToggleOpen}
        aria-expanded={false}
        aria-label="Open map category overlay"
      >
        <ChevronsRight />
        <span>
          <Tr text="Layers" />
        </span>
        {categories.length > 0 && <small className="tabular-nums">{categories.filter((c) => c.visible).length}/{categories.length}</small>}
      </button>
    );
  }

  return (
    <aside className="district-rail" aria-label="Map categories and heatmap legend">
      <div className="district-rail-head">
        <div className="district-rail-title">
          <Flame />
          <span>
            <Tr text="Grievance Heat" />
          </span>
        </div>
        <button
          type="button"
          className="district-rail-collapse"
          onClick={onToggleOpen}
          aria-expanded={true}
          aria-label="Collapse map category overlay"
        >
          <ChevronsLeft />
        </button>
      </div>

      <div className="district-rail-cats" role="group" aria-label="Toggle grievance categories">
        {categories.length === 0 ? (
          <div className="district-rail-empty">
            <Tr text="No mapped categories" />
          </div>
        ) : (
          categories.map(({ name, count, visible }) => {
            const { Icon, color } = getCategoryVisual(name);
            return (
              <div
                key={name}
                className={visible ? 'district-rail-row' : 'district-rail-row is-off'}
              >
                <button
                  type="button"
                  className="district-rail-cat-btn"
                  onClick={() => onToggleCategory(name)}
                  aria-pressed={visible}
                  title={`${name} (${count})`}
                >
                  <span
                    className="district-rail-icon"
                    style={{ '--cat': color } as React.CSSProperties}
                    aria-hidden="true"
                  >
                    <Icon />
                  </span>
                  <span className="district-rail-name">{name}</span>
                  <b className="district-rail-count tabular-nums">{count}</b>
                </button>
                <button
                  type="button"
                  role="switch"
                  aria-checked={visible}
                  aria-label={`Toggle ${name} on map`}
                  className="district-rail-switch"
                  style={{ '--cat': color } as React.CSSProperties}
                  onClick={() => onToggleCategory(name)}
                >
                  <i />
                </button>
              </div>
            );
          })
        )}
      </div>

      {heatEnabled && (
        <div className="district-rail-legend">
          <div className="district-rail-legend-head">
            <span>
              <Tr text="Heat map" />
            </span>
            <small>
              <Tr text="Priority-weighted" />
            </small>
          </div>
          <div className="district-rail-gradient" aria-hidden="true" />
          <div className="district-rail-scale-labels">
            <span>
              <Tr text="Low" />
            </span>
            <span>
              <Tr text="Medium" />
            </span>
            <span>
              <Tr text="High" />
            </span>
          </div>
        </div>
      )}

      <div className="district-rail-foot">
        <span className="tabular-nums">
          {exactCount} <Tr text="exact" /> · {approxCount} <Tr text="approx." />
        </span>
        {hasActiveOverrides && (
          <button type="button" className="district-rail-reset" onClick={onReset}>
            <RotateCcw />
            <Tr text="Reset" />
          </button>
        )}
      </div>
    </aside>
  );
}
