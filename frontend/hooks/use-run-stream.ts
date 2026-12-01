"use client";

import { useEffect, useReducer } from "react";

import { api } from "@/lib/api";
import { EVENT_TYPES, type RunEvent } from "@/lib/types";

export type StreamStatus = "idle" | "connecting" | "streaming" | "done" | "error";

type State = { events: RunEvent[]; status: StreamStatus };
type Action =
  | { kind: "reset"; status: StreamStatus }
  | { kind: "event"; event: RunEvent }
  | { kind: "status"; status: StreamStatus };

function reducer(state: State, action: Action): State {
  if (action.kind === "reset") return { events: [], status: action.status };
  if (action.kind === "status") return { ...state, status: action.status };

  const { event } = action;
  const last = state.events.at(-1);
  // Join text fragments from the same agent into one entry.
  if (event.type === "agent_thinking" && last?.type === event.type && last.agent === event.agent) {
    const merged = { ...last, data: { delta: `${last.data.delta}${event.data.delta}` } };
    return { ...state, events: [...state.events.slice(0, -1), merged] };
  }
  const status = event.type === "run_finished" ? "done" : state.status;
  return { events: [...state.events, event], status };
}

/** Follow one run over server-sent events. */
export function useRunStream(runId: string | null) {
  const [state, dispatch] = useReducer(reducer, { events: [], status: "idle" });

  useEffect(() => {
    if (!runId) {
      dispatch({ kind: "reset", status: "idle" });
      return;
    }
    dispatch({ kind: "reset", status: "connecting" });
    const source = new EventSource(api.streamUrl(runId));

    // The server replays from the start on every connection, so clear on (re)connect.
    source.onopen = () => dispatch({ kind: "reset", status: "streaming" });
    source.onerror = () => {
      const closed = source.readyState === EventSource.CLOSED;
      dispatch({ kind: "status", status: closed ? "error" : "connecting" });
    };
    const handle = (message: MessageEvent<string>) => {
      const event = JSON.parse(message.data) as RunEvent;
      dispatch({ kind: "event", event });
      if (event.type === "run_finished") source.close(); // otherwise EventSource reconnects
    };
    EVENT_TYPES.forEach((type) => source.addEventListener(type, handle));

    return () => source.close();
  }, [runId]);

  return state;
}
