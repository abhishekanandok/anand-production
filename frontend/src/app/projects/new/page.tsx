import { Suspense } from "react";
import { NewProjectForm } from "@/components/NewProjectForm";

async function NewProjectLoader({
  searchParams,
}: {
  searchParams: Promise<{ style?: string | string[] }>;
}) {
  const { style } = await searchParams;
  const styleId = Array.isArray(style) ? style[0] : style;
  return <NewProjectForm initialStyleSkillId={styleId || undefined} />;
}

export default function NewProjectPage({
  searchParams,
}: {
  searchParams: Promise<{ style?: string | string[] }>;
}) {
  return (
    <Suspense fallback={<div className="h-64 max-w-3xl rounded-2xl bg-[#0d121d] border border-slate-800 animate-pulse" />}>
      <NewProjectLoader searchParams={searchParams} />
    </Suspense>
  );
}
