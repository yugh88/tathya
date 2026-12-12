"use client";
import { use } from "react";
import { RunProvider } from "@/components/RunContext";
import { WorkspaceShell } from "@/components/Workspace";

/** One IPO workspace per run ID: every section below reads the same run and version. */
export default function RunLayout({ children, params }: { children: React.ReactNode; params: Promise<{ run: string }> }) {
  const { run } = use(params);
  return <RunProvider runId={decodeURIComponent(run)}><WorkspaceShell>{children}</WorkspaceShell></RunProvider>;
}
