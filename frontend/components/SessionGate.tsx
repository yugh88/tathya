"use client";
import { QueryProvider } from "@/lib/store";
import { SessionProvider } from "./Session";

export function Session({ children }: { children: React.ReactNode }) {
  return <QueryProvider><SessionProvider>{children}</SessionProvider></QueryProvider>;
}
