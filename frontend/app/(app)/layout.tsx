// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
import { Session } from "@/components/SessionGate";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return <Session>{children}</Session>;
}
