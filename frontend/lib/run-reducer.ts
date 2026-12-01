/** How stream events become state. Pure, so it can be tested without a browser. */

import type { RunEvent } from "@/lib/types";

export type StreamStatus = "idle" | "connecting" | "streaming" | "done" | "error";
export type StreamState = { events: RunEvent[]; status: StreamStatus };
export type StreamAction =
  | { kind: "reset"; status: StreamStatus }
  | { kind: "event"; event: RunEvent }
  | { kind: "status"; status: StreamStatus };

export function reducer(state: StreamState, action: StreamAction): StreamState {
  if (action.kind === "reset") return { events: [], status: action.status };
  if (action.kind === "status") return { ...state, status: action.status };

  const { event } = action;
  // Join text fragments from one agent, even if another agent's events came in between.
  if (event.type === "agent_thinking") {
    const index = state.events.findLastIndex((e) => e.agent === event.agent);
    const open = state.events[index];
    if (open?.type === "agent_thinking") {
      const merged = { ...open, data: { delta: `${open.data.delta}${event.data.delta}` } };
      return { ...state, events: state.events.with(index, merged) };
    }
  }
  const status = event.type === "run_finished" ? "done" : state.status;
  return { events: [...state.events, event], status };
}
