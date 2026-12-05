import { Suspense } from "react";
import { ProjectEditorClient } from "@/components/ProjectEditorClient";

async function ProjectWorkspaceLoader({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <ProjectEditorClient projectId={id} />;
}

export default function ProjectDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  return (
    <Suspense fallback={<div className="h-[80vh] rounded-2xl border border-border bg-card/50 animate-pulse" />}>
      <ProjectWorkspaceLoader params={params} />
    </Suspense>
  );
}
