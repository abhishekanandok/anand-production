import type { Metadata } from "next";
import { VoiceLibraryClient } from "@/components/VoiceLibraryClient";

export const metadata: Metadata = { title: "Voices" };

export default function VoicesPage() {
  return <VoiceLibraryClient />;
}
