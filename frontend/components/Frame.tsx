// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"use client";
import { AppShell } from "./Shell";

/** Screens outside a deal (the deals list, a new appraisal): the same shell, rail without stages. */
export function Frame({ children }: { children: React.ReactNode }) {
  return <AppShell>{children}</AppShell>;
}
