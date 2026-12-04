"use client";

import { useMemo } from "react";
import {
  Background,
  Controls,
  Edge,
  Handle,
  Node,
  NodeProps,
  Position,
  ReactFlow,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { Check, AlertTriangle, Loader2, ShieldAlert, AlertCircle } from "lucide-react";

export type NodeStatus = "idle" | "running" | "done" | "partial" | "waiting_approval" | "failed" | "skipped";

type RathNodeData = {
  label: string;
  status: NodeStatus;
  model?: string;
  subtitle?: string;
};

function RathNode({ data }: NodeProps<Node<RathNodeData>>) {
  const statusStyles: Record<NodeStatus, string> = {
    idle: "border-[var(--line)] bg-[var(--surface)] text-[var(--text-muted)]",
    running: "border-[var(--teal-600)] bg-[var(--surface)] text-[var(--text)] ring-2 ring-[var(--teal-600)]/30",
    done: "border-[var(--teal-600)] bg-[var(--teal-600)] text-white",
    partial: "border-amber-600 bg-amber-50 text-amber-900",
    waiting_approval:
      "border-[var(--marigold-500)] bg-[var(--marigold-500)] text-[var(--indigo-900)] shadow-lg",
    failed: "border-[var(--sindoor-600)] bg-[var(--sindoor-600)] text-white",
    skipped: "border-dashed border-[var(--line)] bg-transparent text-[var(--text-muted)]",
  };

  return (
    <div className={`px-3.5 py-2 rounded-[10px] border-2 min-w-[130px] max-w-[210px] text-xs ${statusStyles[data.status]}`}>
      <Handle type="target" position={Position.Left} className="!bg-transparent !border-0" />
      <div className="flex items-center justify-between gap-2 font-semibold">
        <span>{data.label}</span>
        {data.status === "running" && <Loader2 className="w-3.5 h-3.5 animate-spin text-[var(--teal-600)]" />}
        {data.status === "done" && <Check className="w-3.5 h-3.5" />}
        {data.status === "partial" && <AlertCircle className="w-3.5 h-3.5 text-amber-700" />}
        {data.status === "waiting_approval" && <ShieldAlert className="w-3.5 h-3.5" />}
        {data.status === "failed" && <AlertTriangle className="w-3.5 h-3.5" />}
      </div>
      {data.model && <div className="text-[10px] opacity-80 mt-0.5 font-mono">{data.model}</div>}
      {data.subtitle && <div className="text-[10px] opacity-85 mt-0.5 leading-tight">{data.subtitle}</div>}
      <Handle type="source" position={Position.Right} className="!bg-transparent !border-0" />
    </div>
  );
}

const nodeTypes = { rath: RathNode };

export function RathGraph({
  nodeStates,
  nodeModels,
  verifierSummary,
}: {
  nodeStates: Record<string, NodeStatus>;
  nodeModels?: Record<string, string>;
  verifierSummary?: string;
}) {
  const nodes: Node<RathNodeData>[] = useMemo(
    () => [
      { id: "router", type: "rath", position: { x: 20, y: 120 }, data: { label: "Router", status: nodeStates.router || "idle", model: nodeModels?.router } },
      { id: "planner", type: "rath", position: { x: 190, y: 120 }, data: { label: "Planner", status: nodeStates.planner || "idle", model: nodeModels?.planner } },
      { id: "gmail", type: "rath", position: { x: 380, y: 20 }, data: { label: "Gmail", status: nodeStates.gmail || "idle", model: nodeModels?.gmail } },
      { id: "browser", type: "rath", position: { x: 380, y: 90 }, data: { label: "Browser", status: nodeStates.browser || "idle", model: nodeModels?.browser } },
      { id: "route", type: "rath", position: { x: 380, y: 160 }, data: { label: "Route", status: nodeStates.route || "idle", model: nodeModels?.route } },
      { id: "github", type: "rath", position: { x: 380, y: 230 }, data: { label: "GitHub", status: nodeStates.github || "idle", model: nodeModels?.github } },
      { id: "verifier", type: "rath", position: { x: 570, y: 120 }, data: { label: "Verifier", status: nodeStates.verifier || "idle", subtitle: verifierSummary } },
      { id: "approval_gate", type: "rath", position: { x: 810, y: 120 }, data: { label: "Approval Gate", status: nodeStates.approval_gate || "idle" } },
      { id: "executor", type: "rath", position: { x: 990, y: 120 }, data: { label: "Executor", status: nodeStates.executor || "idle" } },
    ],
    [nodeStates, nodeModels, verifierSummary]
  );

  const edges: Edge[] = useMemo(
    () => [
      { id: "e1", source: "router", target: "planner", animated: nodeStates.router === "running" },
      { id: "e2", source: "planner", target: "gmail", animated: nodeStates.gmail === "running" },
      { id: "e3", source: "planner", target: "browser", animated: nodeStates.browser === "running" },
      { id: "e4", source: "planner", target: "route", animated: nodeStates.route === "running" },
      { id: "e5", source: "planner", target: "github", animated: nodeStates.github === "running" },
      { id: "e6", source: "gmail", target: "verifier" },
      { id: "e7", source: "browser", target: "verifier" },
      { id: "e8", source: "route", target: "verifier" },
      { id: "e9", source: "github", target: "verifier" },
      { id: "e10", source: "verifier", target: "approval_gate" },
      { id: "e11", source: "approval_gate", target: "executor", animated: nodeStates.executor === "running" },
    ],
    [nodeStates]
  );

  return (
    <div className="h-[320px] w-full rounded-[16px] border border-[var(--line)] bg-[var(--surface)] overflow-hidden">
      <ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} fitView proOptions={{ hideAttribution: true }}>
        <Background gap={16} size={1} />
        <Controls showInteractive={false} />
      </ReactFlow>
    </div>
  );
}
