import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { RenderPanel } from "@/components/RenderPanel";
import { studioApi } from "@/lib/api";

describe("Phase 7 Draft Preview & Music/Transition Render Controls", () => {
  it("submits fast draft preview render and displays Draft Preview export badge", async () => {
    vi.spyOn(studioApi, "listProjectRenders").mockResolvedValueOnce({
      jobs: [],
      exports: [
        {
          id: "exp-prev-1",
          project_id: "p-7",
          render_job_id: "job-prev-1",
          export_type: "preview_draft",
          file_path: "storage/exports/p-7_preview.mp4",
          file_url: "/api/v1/exports/exp-prev-1/download?kind=video",
          subtitle_srt_path: null,
          subtitle_ass_path: null,
          subtitle_srt_url: null,
          subtitle_ass_url: null,
          resolution: "1280x720",
          aspect_ratio: "16:9",
          duration_seconds: 12,
          file_size_bytes: 2048,
          is_preview: true,
          qa_passed: true,
          qa_checks: [{ name: "output_file_exists", passed: true, detail: "OK" }],
          created_at: "2026-12-02T10:00:00Z",
        },
      ],
    });

    const startSpy = vi.spyOn(studioApi, "startRender").mockResolvedValueOnce({
      id: "job-prev-2",
      project_id: "p-7",
      job_type: "render_preview_draft",
      status: "completed",
      progress: 100,
      current_stage: "completed",
      resolution: "1280x720",
      aspect_ratio: "16:9",
      fps: 30,
      quality: "draft",
      intermediate_scene_paths: [],
      logs: ["Preview complete."],
      error_message: null,
      export_id: "exp-prev-1",
      export: null,
      started_at: null,
      completed_at: null,
      created_at: "2026-12-02T10:00:00Z",
      updated_at: "2026-12-02T10:00:00Z",
    });

    render(<RenderPanel projectId="p-7" />);
    expect(await screen.findByText("Draft Preview", { selector: "span" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Draft Preview/i }));
    await waitFor(() =>
      expect(startSpy).toHaveBeenCalledWith(
        "p-7",
        expect.objectContaining({
          quality: "draft",
          preview_only: true,
          enable_transitions: true,
          duck_background_music: true,
        })
      )
    );
  });
});
