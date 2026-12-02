import { Suspense } from "react";
import { ProjectWorkspaceClient } from "@/components/ProjectWorkspaceClient";

async function ProjectWorkspaceLoader({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <ProjectWorkspaceClient projectId={id} />;
}

export default function ProjectDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  return (
    <Suspense fallback={<div className="h-64 rounded-2xl bg-[#0d121d] border border-slate-800 animate-pulse" />}>
      <ProjectWorkspaceLoader params={params} />
    </Suspense>
  );
}
