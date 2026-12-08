import { RunProvider } from "@/components/RunContext";
import { Shell } from "@/components/Shell";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return <RunProvider><Shell>{children}</Shell></RunProvider>;
}
