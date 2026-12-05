import type { Metadata } from "next";
import { VideoLibraryClient } from "@/components/VideoLibraryClient";

export const metadata: Metadata = { title: "Videos" };

export default function ProjectsPage() {
  return <VideoLibraryClient />;
}
