/** Everything the Mission page shows about a run, derived from its events alone. */

import type { RunEvent, ScoreResult, WebsiteAudit } from "@/lib/types";

export const AGENTS = ["orchestrator", "auditor", "strategist", "copywriter", "analyst", "reviewer"] as const;
export type NodeId = (typeof AGENTS)[number] | "gate" | "human";

export type NodeStatus = "idle" | "active" | "done" | "alert";
export type NodeState = { status: NodeStatus; action: string };
export type EdgeState = { active: boolean; reverse: boolean; tone: "live" | "gate" };

export type GraphState = {
  nodes: Record<NodeId, NodeState>;
  edges: Record<string, EdgeState>; // key: "source>target"
  queued: number;
};

export const label = (agent: string) => agent.charAt(0).toUpperCase() + agent.slice(1);

const str = (value: unknown) => (typeof value === "string" ? value : "");

export function deriveGraph(events: RunEvent[]): GraphState {
  const ids: NodeId[] = [...AGENTS, "gate", "human"];
  const nodes = Object.fromEntries(
    ids.map((id) => [id, { status: "idle", action: "" } as NodeState]),
  ) as Record<NodeId, NodeState>;
  const edges: GraphState["edges"] = {};
  let queued = 0;

  const set = (id: string, status: NodeStatus, action?: string) => {
    const node = nodes[id as NodeId];
    if (node) nodes[id as NodeId] = { status, action: action ?? node.action };
  };
  /** Light the edges that lead into a node, or switch them off. */
  const flow = (target: string, active: boolean) => {
    for (const [key, edge] of Object.entries(edges)) {
      if (key.endsWith(`>${target}`) || (edge.reverse && key.startsWith(`${target}>`))) {
        edges[key] = { ...edge, active };
      }
    }
  };
  const light = (source: string, target: string, tone: EdgeState["tone"] = "live") => {
    // A revision travels back along the same line, so animate it in reverse.
    const back = target !== "human" && edges[`${target}>${source}`] !== undefined;
    edges[back ? `${target}>${source}` : `${source}>${target}`] = { active: true, reverse: back, tone };
  };

  for (const { type, agent, data } of events) {
    switch (type) {
      case "agent_started":
        set(agent, "active", str(data.task));
        flow(agent, true);
        break;
      case "agent_thinking":
        set(agent, "active", str(data.delta).trim().split("\n").at(-1)?.slice(-60));
        break;
      case "tool_call":
        set(agent, "active", `${str(data.tool)}…`);
        flow(agent, true);
        break;
      case "tool_result":
        set(agent, nodes[agent as NodeId]?.status ?? "active", `${str(data.tool)} ✓`);
        break;
      case "handoff": {
        const source = str(data.from_agent);
        const target = str(data.to_agent);
        light(source, target, target === "human" ? "gate" : "live");
        if (target === "human") set("human", "alert", "needs you");
        else set(target, "active", str(data.note));
        break;
      }
      case "review_verdict":
        set("reviewer", "active", `${str(data.tool)}: ${str(data.verdict)}`);
        break;
      case "queued_for_approval":
        queued += 1;
        light("reviewer", "gate", "gate");
        set("gate", "alert", `${queued} waiting`);
        break;
      case "escalated":
        light(agent, "human", "gate");
        set("human", "alert", str(data.reason).slice(0, 60));
        break;
      case "agent_finished":
        set(agent, "done", "finished");
        flow(agent, false);
        break;
      case "run_finished":
        for (const id of AGENTS) {
          if (nodes[id].status === "active") set(id, data.status === "failed" ? "alert" : "done", str(data.status));
        }
        for (const [key, edge] of Object.entries(edges)) {
          // The path to the gate or a human stays lit: someone still has to act.
          edges[key] = { ...edge, active: edge.tone === "gate" };
        }
        break;
    }
  }
  return { nodes, edges, queued };
}

export type TimelineEntry =
  | { kind: "event"; key: number; event: RunEvent }
  | { kind: "tool"; key: number; agent: string; tool: string; args: unknown; result?: unknown };

/** Pair each tool call with its result, so they show as one collapsible row. */
export function buildTimeline(events: RunEvent[]): TimelineEntry[] {
  const entries: TimelineEntry[] = [];
  events.forEach((event, key) => {
    const tool = str(event.data.tool);
    if (event.type === "tool_call") {
      entries.push({ kind: "tool", key, agent: event.agent, tool, args: event.data.args });
    } else if (event.type === "tool_result") {
      const open = entries.find(
        (e) => e.kind === "tool" && e.result === undefined && e.agent === event.agent && e.tool === tool,
      );
      if (open?.kind === "tool") open.result = event.data.result;
    } else {
      entries.push({ kind: "event", key, event });
    }
  });
  return entries;
}

function lastResult(events: RunEvent[], tool: string): unknown {
  return events.findLast((e) => e.type === "tool_result" && e.data.tool === tool)?.data.result;
}

export const auditFrom = (events: RunEvent[]) =>
  lastResult(events, "audit_website") as WebsiteAudit | undefined;

export function scoreFrom(events: RunEvent[]): { score: ScoreResult; phases: string[] } | null {
  const score = lastResult(events, "score_lead") as ScoreResult | undefined;
  if (!score?.ok) return null;
  const summary = str(
    events.findLast((e) => e.type === "agent_finished" && e.agent === "strategist")?.data.summary,
  );
  // The strategist writes its plan as bullet points; take the first three.
  const phases = summary
    .split("\n")
    .filter((line) => /^\s*(?:[-•*]|\d\.)\s+/.test(line))
    .map((line) => line.replace(/^\s*(?:[-•*]|\d\.)\s+/, "").replaceAll("**", ""))
    .slice(-3);
  return { score, phases };
}
