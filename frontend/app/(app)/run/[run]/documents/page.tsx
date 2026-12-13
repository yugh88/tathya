"use client";
import { PageHead, Loading } from "@/components/ui";
import { useRun } from "@/components/RunContext";

export default function Page() {
  const { run } = useRun();
  if (!run) return <Loading />;
  return <PageHead title="Documents & market snapshots" purpose="Built in the next step." />;
}
