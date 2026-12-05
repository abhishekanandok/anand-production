import type { Metadata } from "next";
import { Suspense } from "react";
import { NewProjectForm } from "@/components/NewProjectForm";

export const metadata: Metadata = { title: "New video" };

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
    <Suspense fallback={<div className="h-96 rounded-2xl border border-border bg-card/50 animate-pulse" />}>
      <NewProjectLoader searchParams={searchParams} />
    </Suspense>
  );
}
