import { Suspense } from "react";
import { NewProjectForm } from "@/components/NewProjectForm";

async function NewProjectLoader({
  searchParams,
}: {
  searchParams: Promise<{ template?: string | string[] }>;
}) {
  const { template } = await searchParams;
  const templateId = Array.isArray(template) ? template[0] : template;
  return <NewProjectForm initialTemplateId={templateId || undefined} />;
}

export default function NewProjectPage({
  searchParams,
}: {
  searchParams: Promise<{ template?: string | string[] }>;
}) {
  return (
    <Suspense fallback={<div className="h-64 max-w-3xl rounded-2xl bg-[#0d121d] border border-slate-800 animate-pulse" />}>
      <NewProjectLoader searchParams={searchParams} />
    </Suspense>
  );
}
