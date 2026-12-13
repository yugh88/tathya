// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"use client";
import { QueryProvider } from "@/lib/store";
import { SessionProvider } from "./Session";

export function Session({ children }: { children: React.ReactNode }) {
  return <QueryProvider><SessionProvider>{children}</SessionProvider></QueryProvider>;
}
