"use client";

import { useEffect, useReducer } from "react";

import { api } from "@/lib/api";
import { reducer } from "@/lib/run-reducer";
import { EVENT_TYPES, type RunEvent } from "@/lib/types";

export type { StreamStatus } from "@/lib/run-reducer";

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
