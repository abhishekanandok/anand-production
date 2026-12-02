import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { RenderPanel } from "@/components/RenderPanel";
import { studioApi } from "@/lib/api";

describe("RenderPanel", () => {
  it("starts render and displays QA check badges for completed export", async () => {
    vi.spyOn(studioApi, "listProjectRenders").mockResolvedValueOnce({
      jobs: [],
      exports: [
        {
          id: "exp-1",
          project_id: "p-1",
          render_job_id: "job-1",
          export_type: "youtube_16_9",
          file_path: "storage/exports/p-1.mp4",
          file_url: "/api/v1/exports/exp-1/download?kind=video",
          subtitle_srt_path: "sub.srt",
          subtitle_ass_path: "sub.ass",
          subtitle_srt_url: "/api/v1/exports/exp-1/download?kind=srt",
          subtitle_ass_url: "/api/v1/exports/exp-1/download?kind=ass",
          resolution: "1920x1080",
          aspect_ratio: "16:9",
          duration_seconds: 12,
          file_size_bytes: 1024,
          qa_passed: true,
          qa_checks: [
            { name: "output_file_exists", passed: true, detail: "OK" },
            { name: "audio_stream_exists", passed: true, detail: "OK" },
          ],
          created_at: "2026-12-02T10:00:00Z",
        },
      ],
    });

    const startSpy = vi.spyOn(studioApi, "startRender").mockResolvedValueOnce({
      id: "job-2",
      project_id: "p-1",
      job_type: "render_youtube_16_9",
      status: "completed",
      progress: 100,
      current_stage: "completed",
      resolution: "1920x1080",
      aspect_ratio: "16:9",
      fps: 30,
      quality: "standard",
      intermediate_scene_paths: [],
      logs: ["Render completed."],
      error_message: null,
      export_id: "exp-1",
      export: null,
      started_at: null,
      completed_at: null,
      created_at: "2026-12-02T10:00:00Z",
      updated_at: "2026-12-02T10:00:00Z",
    });

    render(<RenderPanel projectId="p-1" />);

    expect(await screen.findByText("QA Passed")).toBeInTheDocument();
    expect(screen.getByText("output_file_exists")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /render full video/i }));
    await waitFor(() => {
      expect(startSpy).toHaveBeenCalledTimes(1);
    });
  });
});
