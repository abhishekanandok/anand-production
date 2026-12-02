import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ShortsPanel } from "@/components/ShortsPanel";
import { studioApi } from "@/lib/api";

describe("ShortsPanel", () => {
  it("extracts vertical 9:16 shorts and triggers vertical render", async () => {
    vi.spyOn(studioApi, "listShorts").mockResolvedValueOnce({
      items: [],
      total: 0,
    });

    const shortItem = {
      id: "sh-1",
      project_id: "p-1",
      title: "Light Cannot Escape Black Holes!",
      caption: "Event Horizon mystery #space",
      hashtags: ["#blackhole", "#space"],
      hook_text: "Imagine karo...",
      middle_summary: "Gravity insight",
      ending_curiosity_gap: "Does time stop?",
      platform_preset: "youtube_shorts" as const,
      target_duration_seconds: 30,
      source_start_seconds: 0,
      source_end_seconds: 30,
      scene_ids: ["sc-1"],
      reframing_strategy: "vertical_rerender",
      approval_status: "pending",
      aspect_ratio: "9:16",
      resolution: "1080x1920",
      render_status: "draft",
      export_id: null,
      file_url: null,
      subtitle_srt_url: null,
      subtitle_ass_url: null,
      qa_passed: null,
      created_at: "2026-12-02T10:00:00Z",
      updated_at: "2026-12-02T10:00:00Z",
    };

    vi.spyOn(studioApi, "extractShorts").mockResolvedValueOnce({
      items: [shortItem],
      total: 1,
    });
    const renderSpy = vi.spyOn(studioApi, "renderShort").mockResolvedValueOnce({
      ...shortItem,
      render_status: "completed",
      export_id: "exp-1",
      file_url: "/api/v1/exports/exp-1/download?kind=video",
      subtitle_ass_url: "/api/v1/exports/exp-1/download?kind=ass",
      qa_passed: true,
    });

    render(<ShortsPanel projectId="p-1" />);

    fireEvent.click(
      await screen.findByRole("button", { name: /extract vertical shorts/i })
    );
    expect(
      await screen.findByDisplayValue("Light Cannot Escape Black Holes!")
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /render 9:16/i }));
    await waitFor(() => {
      expect(renderSpy).toHaveBeenCalledWith("sh-1");
      expect(screen.getByText(/download 9:16 mp4/i)).toBeInTheDocument();
    });
  });
});
