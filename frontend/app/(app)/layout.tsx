import { Session } from "@/components/SessionGate";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return <Session>{children}</Session>;
}
