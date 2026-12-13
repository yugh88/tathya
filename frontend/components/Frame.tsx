"use client";
import { AppShell } from "./Shell";

/** Screens outside a deal (the deals list, a new appraisal): the same shell, rail without stages. */
export function Frame({ children }: { children: React.ReactNode }) {
  return <AppShell>{children}</AppShell>;
}
