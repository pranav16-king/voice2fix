export type AgentId = "agent1" | "agent2" | "agent3" | "agent4" | "agent5" | "agent6";

export interface AgentMetadata {
  id: AgentId;
  number: number;
  name: string;
  shortName: string;
  role: string;
  color: string;
  bgLight: string;
  borderLight: string;
  badgeSvg: string;
  orderIndex: number; // Position in pipeline (Agent 5 is parallel)
  isParallel?: boolean;
}

export const AGENTS_META: Record<AgentId, AgentMetadata> = {
  agent1: {
    id: "agent1",
    number: 1,
    name: "Agent 1: Conversational Intake",
    shortName: "Intake Agent",
    role: "Voice & Text · MR / HI / EN · Editable Draft",
    color: "#7C3AED",
    bgLight: "#F5F3FF",
    borderLight: "#DDD6FE",
    badgeSvg: "assets/svg/badge-agent1-intake.svg",
    orderIndex: 1,
  },
  agent3: {
    id: "agent3",
    number: 3,
    name: "Agent 3: Case Memory (RAG)",
    shortName: "RAG Memory",
    role: "Multilingual Embeddings · Top-K Precedents · PII Scrubbed",
    color: "#0D9488",
    bgLight: "#F0FDFA",
    borderLight: "#99F6E4",
    badgeSvg: "assets/svg/badge-agent3-rag.svg",
    orderIndex: 2,
  },
  agent4: {
    id: "agent4",
    number: 4,
    name: "Agent 4: Duplicate & Grouping",
    shortName: "Duplicate Agent",
    role: "Incident Clustering · Zero Silent Drops · Individual Tickets Kept",
    color: "#4F46E5",
    bgLight: "#EEF2FF",
    borderLight: "#C7D2FE",
    badgeSvg: "assets/svg/badge-agent4-duplicate.svg",
    orderIndex: 3,
  },
  agent2: {
    id: "agent2",
    number: 2,
    name: "Agent 2: Safety & Policy Gate",
    shortName: "Policy Gatekeeper",
    role: "Category Master Truth · Sensitivity & Identity-Hiding Guards",
    color: "#2563EB",
    bgLight: "#EFF6FF",
    borderLight: "#BFDBFE",
    badgeSvg: "assets/svg/badge-agent2-policy.svg",
    orderIndex: 4,
  },
  agent6: {
    id: "agent6",
    number: 6,
    name: "Agent 6: Action & Tool Gateway",
    shortName: "Action Agent",
    role: "Allowlisted Tools · Approvals · Outbox · Signed Webhooks",
    color: "#16A34A",
    bgLight: "#F0FDF4",
    borderLight: "#BBF7D0",
    badgeSvg: "assets/svg/badge-agent6-action.svg",
    orderIndex: 5,
  },
  agent5: {
    id: "agent5",
    number: 5,
    name: "Agent 5: Predictive SLA Intelligence",
    shortName: "Predictive SLA",
    role: "Continuous Parallel Risk Radar · Pre-Breach Escalations",
    color: "#D97706",
    bgLight: "#FFFBEB",
    borderLight: "#FDE68A",
    badgeSvg: "assets/svg/badge-agent5-predictive.svg",
    orderIndex: 6,
    isParallel: true,
  },
};

export const PIPELINE_SEQUENCE: AgentMetadata[] = [
  AGENTS_META.agent1,
  AGENTS_META.agent3,
  AGENTS_META.agent4,
  AGENTS_META.agent2,
  AGENTS_META.agent6,
];

export const ALL_AGENTS_ORDERED: AgentMetadata[] = [
  AGENTS_META.agent1,
  AGENTS_META.agent3,
  AGENTS_META.agent4,
  AGENTS_META.agent2,
  AGENTS_META.agent6,
  AGENTS_META.agent5,
];
