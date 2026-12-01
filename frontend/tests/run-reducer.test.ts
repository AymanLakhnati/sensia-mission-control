import { describe, expect, it } from "vitest";

import { reducer, type StreamState } from "../lib/run-reducer";
import { deriveGraph } from "../lib/run-state";
import type { RunEvent } from "../lib/types";

const event = (type: RunEvent["type"], agent: string, data: RunEvent["data"] = {}): RunEvent => ({
  type,
  agent,
  data,
  run_id: "r",
});

const feed = (events: RunEvent[]) =>
  events.reduce<StreamState>((state, e) => reducer(state, { kind: "event", event: e }), {
    events: [],
    status: "streaming",
  });

describe("stream reducer", () => {
  it("joins text fragments per agent, even when two agents interleave", () => {
    const state = feed([
      event("agent_thinking", "auditor", { delta: "Fetch" }),
      event("agent_thinking", "strategist", { delta: "Read" }),
      event("agent_thinking", "auditor", { delta: "ing" }),
    ]);
    expect(state.events.map((e) => e.data.delta)).toEqual(["Fetching", "Read"]);
  });

  it("starts a new entry after another event from the same agent", () => {
    const state = feed([
      event("agent_thinking", "auditor", { delta: "a" }),
      event("tool_call", "auditor", { tool: "audit_website" }),
      event("agent_thinking", "auditor", { delta: "b" }),
    ]);
    expect(state.events).toHaveLength(3);
  });

  it("never mutates the previous state", () => {
    const first = feed([event("agent_thinking", "auditor", { delta: "a" })]);
    reducer(first, { kind: "event", event: event("agent_thinking", "auditor", { delta: "b" }) });
    expect(first.events[0].data.delta).toBe("a");
  });

  it("marks the stream done on run_finished and clears on reset", () => {
    const state = feed([event("run_finished", "orchestrator", { status: "completed" })]);
    expect(state.status).toBe("done");
    expect(reducer(state, { kind: "reset", status: "idle" })).toEqual({ events: [], status: "idle" });
  });
});

describe("agent graph", () => {
  it("animates handoffs, reverses on revision and lights the gate", () => {
    const drafted = [
      event("handoff", "copywriter", { from_agent: "copywriter", to_agent: "reviewer", note: "" }),
      event("handoff", "reviewer", { from_agent: "reviewer", to_agent: "copywriter", note: "" }),
    ];
    expect(deriveGraph(drafted).edges["copywriter>reviewer"]).toMatchObject({ active: true, reverse: true });

    const queued = deriveGraph([...drafted, event("queued_for_approval", "reviewer", { tool: "send_email" })]);
    expect(queued.nodes.gate.status).toBe("alert");
    expect(queued.queued).toBe(1);
  });

  it("sends an escalation to the human", () => {
    const graph = deriveGraph([event("escalated", "orchestrator", { reason: "suspicious" })]);
    expect(graph.nodes.human.status).toBe("alert");
    expect(graph.edges["orchestrator>human"].active).toBe(true);
  });
});
