import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { VideoLibraryClient } from "@/components/VideoLibraryClient";
import { studioApi } from "@/lib/api";
import type { ProjectSummary } from "@/types/studio";

function project(id: string, title: string, status: ProjectSummary["status"]): ProjectSummary {
  return {
    id,
    title,
    topic: title,
    category: "Science",
    language: "Hinglish",
    target_duration_seconds: 60,
    content_style: "Documentary",
    visual_style: "",
    narration_preference: "Multiple speakers",
    output_format: "Shorts 9:16",
    humor_level: "Moderate",
    meme_usage_enabled: false,
    current_stage: "research",
    status,
    estimated_cost_usd: 0,
    actual_cost_usd: 0,
    completed_tasks: 0,
    pending_tasks: 0,
    created_at: "2026-12-02T09:00:00Z",
    updated_at: "2026-12-02T09:00:00Z",
  };
}

afterEach(() => vi.restoreAllMocks());

describe("VideoLibraryClient", () => {
  it("lists every video and filters by status and search", async () => {
    vi.spyOn(studioApi, "listProjects").mockResolvedValueOnce({
      total: 2,
      items: [project("a", "Black Holes", "completed"), project("b", "Photosynthesis", "draft")],
    });
    render(<VideoLibraryClient />);

    expect(await screen.findByText("Black Holes")).toBeInTheDocument();
    expect(screen.getByText("Photosynthesis")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: /Ready/ }));
    expect(screen.getByText("Black Holes")).toBeInTheDocument();
    expect(screen.queryByText("Photosynthesis")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: /All/ }));
    fireEvent.change(screen.getByLabelText("Search videos"), { target: { value: "photo" } });
    expect(screen.queryByText("Black Holes")).not.toBeInTheDocument();
    expect(screen.getByText("Photosynthesis")).toBeInTheDocument();
  });
});
