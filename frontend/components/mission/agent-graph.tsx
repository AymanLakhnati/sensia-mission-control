"use client";

import "@xyflow/react/dist/style.css";

import {
  Handle,
  Position,
  ReactFlow,
  ReactFlowProvider,
  useNodesInitialized,
  useNodesState,
  useReactFlow,
  useStore,
  type Edge,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import { Check, Loader2, ShieldAlert, TriangleAlert, User } from "lucide-react";
import { useEffect, useMemo } from "react";

import { label, type GraphState, type NodeId, type NodeState } from "@/lib/run-state";
import { cn } from "@/lib/utils";

const POSITIONS: Record<NodeId, { x: number; y: number }> = {
  orchestrator: { x: 200, y: 0 },
  auditor: { x: 0, y: 115 },
  strategist: { x: 200, y: 115 },
  analyst: { x: 400, y: 115 },
  copywriter: { x: 200, y: 230 },
  reviewer: { x: 200, y: 345 },
  gate: { x: 200, y: 455 },
  human: { x: 420, y: 465 },
};

// Always drawn (dim): [source, target, source handle, target handle]
const WIRES: [NodeId, NodeId, string, string][] = [
  ["orchestrator", "auditor", "left-out", "top-in"],
  ["orchestrator", "strategist", "bottom-out", "top-in"],
  ["orchestrator", "analyst", "right-out", "top-in"],
  ["auditor", "strategist", "right-out", "left-in"],
  ["strategist", "copywriter", "bottom-out", "top-in"],
  ["copywriter", "reviewer", "bottom-out", "top-in"],
  ["analyst", "reviewer", "bottom-out", "right-in"],
  ["reviewer", "gate", "bottom-out", "top-in"],
  ["gate", "human", "right-out", "left-in"],
];

type AgentData = NodeState & { id: NodeId };
type AgentNode = Node<AgentData, "agent" | "gate">;

function Handles() {
  const sides = { top: Position.Top, bottom: Position.Bottom, left: Position.Left, right: Position.Right };
  return Object.entries(sides).flatMap(([name, position]) => [
    <Handle key={`${name}-in`} id={`${name}-in`} type="target" position={position} className="!opacity-0" />,
    <Handle key={`${name}-out`} id={`${name}-out`} type="source" position={position} className="!opacity-0" />,
  ]);
}

function StatusIcon({ status }: { status: NodeState["status"] }) {
  if (status === "active") return <Loader2 className="size-3.5 animate-spin text-live" aria-label="working" />;
  if (status === "done") return <Check className="size-3.5 text-pass" aria-label="done" />;
  if (status === "alert") return <TriangleAlert className="size-3.5 text-signal" aria-label="attention" />;
  return null;
}

function AgentBox({ data }: NodeProps<AgentNode>) {
  return (
    <div
      className={cn(
        "w-40 rounded-xl border bg-[#0d0f15] px-3 py-2 transition-all duration-300",
        data.status === "idle" && "opacity-45",
        data.status === "active" && "border-live shadow-[0_0_24px_rgb(34_211_238/0.45)]",
        data.status === "done" && "border-pass/50",
        data.status === "alert" && "alarm border-signal",
      )}
    >
      <Handles />
      <div className="flex items-center gap-1.5">
        {data.id === "human" && <User className="size-3.5" aria-hidden />}
        <span className="mr-auto font-heading text-[13px] font-semibold">{label(data.id)}</span>
        <StatusIcon status={data.status} />
      </div>
      <p className="mt-0.5 h-4 truncate font-mono text-[10px] text-muted-foreground">{data.action || "idle"}</p>
    </div>
  );
}

/** The approval gate: a red hexagon every write has to pass. */
function GateNode({ data }: NodeProps<AgentNode>) {
  const waiting = data.status === "alert";
  return (
    <div className={cn("relative h-[74px] w-40", waiting && "drop-shadow-[0_0_14px_rgb(255_45_85/0.8)]")}>
      <Handles />
      <svg viewBox="0 0 160 74" className={cn("absolute inset-0", waiting && "animate-pulse")} aria-hidden>
        <polygon
          points="28,2 132,2 158,37 132,72 28,72 2,37"
          fill={waiting ? "rgb(255 45 85 / 0.22)" : "rgb(255 45 85 / 0.07)"}
          stroke="#ff2d55"
          strokeWidth="2"
        />
      </svg>
      <div className="relative flex h-full flex-col items-center justify-center">
        <span className="flex items-center gap-1.5 font-heading text-[13px] font-semibold">
          <ShieldAlert className="size-3.5 text-signal" aria-hidden /> Approval Gate
        </span>
        <span className="font-mono text-[10px] text-muted-foreground">{data.action || "closed"}</span>
      </div>
    </div>
  );
}

const nodeTypes = { agent: AgentBox, gate: GateNode };

/** Keep the whole graph in view when the panel changes size. */
function AutoFit() {
  const { fitView } = useReactFlow();
  const size = useStore((s) => `${s.width}x${s.height}`);
  const ready = useNodesInitialized();
  useEffect(() => {
    if (ready) void fitView({ padding: 0.06 });
  }, [ready, size, fitView]);
  return null;
}

const IDLE: NodeState = { status: "idle", action: "" };

const INITIAL_NODES: AgentNode[] = (Object.keys(POSITIONS) as NodeId[]).map((id) => ({
  id,
  type: id === "gate" ? "gate" : "agent",
  position: POSITIONS[id],
  data: { ...IDLE, id },
}));

function nodeState(id: NodeId, graph: GraphState, waiting: number): NodeState {
  // The gate follows the live queue, so it calms down once a person decides.
  if (id === "gate" && graph.queued > 0) {
    return waiting > 0 ? { status: "alert", action: `${waiting} waiting` } : { status: "done", action: "cleared" };
  }
  return graph.nodes[id];
}

export function AgentGraph({ graph, waiting }: { graph: GraphState; waiting: number }) {
  // React Flow stores each node's measured size in these objects, so only `data` is replaced.
  const [nodes, setNodes, onNodesChange] = useNodesState<AgentNode>(INITIAL_NODES);

  useEffect(() => {
    setNodes((current) =>
      current.map((node) => {
        const id = node.id as NodeId;
        return { ...node, data: { ...nodeState(id, graph, waiting), id } };
      }),
    );
  }, [graph, waiting, setNodes]);

  const edges = useMemo<Edge[]>(() => {
    const wires = new Map(WIRES.map(([s, t, from, to]) => [`${s}>${t}`, [from, to]]));
    // Escalation lines appear only when someone escalates.
    for (const key of Object.keys(graph.edges)) {
      if (!wires.has(key)) wires.set(key, ["right-out", "top-in"]);
    }
    return [...wires].map(([key, [sourceHandle, targetHandle]]) => {
      const [source, target] = key.split(">");
      const state = graph.edges[key];
      const resolved = target === "gate" && waiting === 0;
      const active = Boolean(state?.active) && !resolved;
      const color = state?.tone === "gate" ? "#ff2d55" : "#22d3ee";
      return {
        id: key,
        source,
        target,
        sourceHandle,
        targetHandle,
        type: "smoothstep",
        animated: active,
        className: state?.reverse ? "flow-reverse" : undefined,
        style: {
          stroke: state ? color : "rgb(255 255 255 / 0.12)",
          strokeWidth: active ? 2 : 1.2,
          opacity: state && !active ? 0.45 : 1,
        },
      };
    });
  }, [graph, waiting]);

  return (
    <section className="glass h-[600px] overflow-hidden" aria-label="Live agent graph">
      <ReactFlowProvider>
        <ReactFlow
          nodes={nodes}
          onNodesChange={onNodesChange}
          edges={edges}
          nodeTypes={nodeTypes}
          colorMode="dark"
          style={{ background: "transparent" }}
          fitView
          nodesDraggable={false}
          nodesConnectable={false}
          elementsSelectable={false}
          nodesFocusable={false}
          edgesFocusable={false}
          panOnDrag={false}
          zoomOnScroll={false}
          zoomOnPinch={false}
          zoomOnDoubleClick={false}
          preventScrolling={false}
        >
          <AutoFit />
        </ReactFlow>
      </ReactFlowProvider>
    </section>
  );
}
