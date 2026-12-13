// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"use client";
import { use } from "react";
import { RunProvider } from "@/components/RunContext";
import { AppShell } from "@/components/Shell";

/** One deal workspace per run ID: every stage below reads the same run and version from the shared store. */
export default function RunLayout({ children, params }: { children: React.ReactNode; params: Promise<{ run: string }> }) {
  const { run } = use(params);
  return <RunProvider runId={decodeURIComponent(run)}><AppShell>{children}</AppShell></RunProvider>;
}
