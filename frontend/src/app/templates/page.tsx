import type { Metadata } from "next";
import { TemplatesClient } from "@/components/TemplatesClient";

export const metadata: Metadata = { title: "Templates" };

export default function TemplatesPage() {
  return <TemplatesClient />;
}
