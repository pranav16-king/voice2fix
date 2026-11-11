import React from "react";
import { Img, staticFile, useCurrentFrame, spring, useVideoConfig } from "remotion";
import { AGENTS_META, type AgentId } from "./AgentMeta";

export interface AgentBadgeProps {
  agentId: AgentId;
  active?: boolean;
  compact?: boolean;
  delay?: number;
  immediate?: boolean;
  className?: string;
}

export const AgentBadge: React.FC<AgentBadgeProps> = ({
  agentId,
  active = false,
  compact = false,
  delay = 0,
  immediate = false,
  className = "",
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const meta = AGENTS_META[agentId];

  const enter = immediate
    ? 1
    : spring({
        frame,
        fps,
        delay,
        config: { mass: 0.7, damping: 14, stiffness: 120 },
      });

  return (
    <div
      className={`flex items-center gap-3 rounded-2xl transition-none ${
        compact ? "px-3.5 py-2.5" : "px-4 py-3"
      } ${className}`}
      style={{
        background: active ? meta.bgLight : "#FFFFFF",
        border: `2px solid ${active ? meta.color : "#E2E8F0"}`,
        boxShadow: active
          ? `0 10px 28px -6px ${meta.color}33, 0 0 0 4px ${meta.color}18`
          : "0 4px 14px rgba(15, 23, 42, 0.06)",
        opacity: enter,
        transform: `scale(${0.92 + enter * 0.08}) translateY(${(1 - enter) * 10}px)`,
      }}
    >
      <Img
        src={staticFile(meta.badgeSvg)}
        style={{
          width: compact ? 38 : 46,
          height: compact ? 38 : 46,
          flexShrink: 0,
        }}
      />
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <span
            className="rounded-md px-1.5 py-0.5 text-[11px] font-bold tracking-wide uppercase"
            style={{
              backgroundColor: active ? meta.color : meta.bgLight,
              color: active ? "#FFFFFF" : meta.color,
            }}
          >
            {meta.isParallel ? `AGENT ${meta.number} · PARALLEL` : `AGENT ${meta.number}`}
          </span>
        </div>
        <div
          className={`truncate font-bold text-slate-900 ${compact ? "text-sm" : "text-base"}`}
          style={{ fontFamily: "'Space Grotesk', sans-serif" }}
        >
          {meta.shortName}
        </div>
        {!compact && (
          <div className="truncate text-xs text-slate-600">{meta.role}</div>
        )}
      </div>
    </div>
  );
};
