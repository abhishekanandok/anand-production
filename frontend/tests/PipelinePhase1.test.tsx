import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { NewProjectForm } from "@/components/NewProjectForm";
import { PipelineStatusBar } from "@/components/PipelineStatusBar";
import { studioApi } from "@/lib/api";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
}));

describe("Phase 1 Mode Selector & PipelineStatusBar", () => {
  it("creates a project with Motion Graphics mode and max budget", async () => {
    const createSpy = vi.spyOn(studioApi, "createProject").mockResolvedValueOnce({
      id: "p-mg-1",
      title: "Neural Networks",
      topic: "Neural Networks",
      production_mode: "motion_graphics",
      category: "Technology",
      language: "Hinglish",
      target_duration_seconds: 600,
      content_style: "Documentary",
      visual_style: "3D animation + cinematic AI video",
      narration_preference: "Multiple speakers",
      output_format: "YouTube 16:9",
      humor_level: "Moderate",
      meme_usage_enabled: true,
      current_stage: "research",
      status: "draft",
      estimated_cost_usd: 0,
      actual_cost_usd: 0,
      completed_tasks: 0,
      pending_tasks: 0,
      created_at: "2026-12-02T19:00:00Z",
      updated_at: "2026-12-02T19:00:00Z",
      storage_dir: "storage/projects/p-mg-1",
      jobs: [],
      assets: [],
      cost_records: [],
    });

    render(<NewProjectForm />);

    fireEvent.change(screen.getByLabelText(/topic/i), {
      target: { value: "Neural Networks" },
    });
    fireEvent.click(screen.getByText(/Motion Graphics Studio/i));
    fireEvent.change(screen.getByLabelText(/Max Budget/i), {
      target: { value: "15" },
    });
    fireEvent.click(screen.getByRole("button", { name: /create project/i }));

    await waitFor(() =>
      expect(createSpy).toHaveBeenCalledWith(
        expect.objectContaining({
          topic: "Neural Networks",
          production_mode: "motion_graphics",
          max_budget_usd: 15,
        })
      )
    );
  });

  it("displays pipeline stages, resumes from failed stage, and inspects disk artifacts", async () => {
    const failedPipeline = {
      project_id: "p-1",
      production_mode: "documentary" as const,
      overall_status: "failed",
      current_stage: "script",
      last_completed_stage: "research",
      failed_stage: "script",
      retry_count: 0,
      can_resume: true,
      stages_order: ["research", "script", "voice", "storyboard"],
      stages: {
        research: {
          stage: "research",
          status: "completed",
          started_at: null,
          completed_at: null,
          retry_count: 0,
          error_message: null,
          artifact_path: "research.json",
        },
        script: {
          stage: "script",
          status: "failed",
          started_at: null,
          completed_at: null,
          retry_count: 0,
          error_message: "Timeout",
          artifact_path: null,
        },
      },
      artifacts: [{ name: "status.json", size_bytes: 256, updated_at: 1, exists: true }],
      max_budget_usd: 10,
      spent_usd: 1.5,
      updated_at: "2026-12-02T19:00:00Z",
    };

    vi.spyOn(studioApi, "getPipelineStatus").mockResolvedValueOnce(failedPipeline);
    const resumeSpy = vi.spyOn(studioApi, "resumePipeline").mockResolvedValueOnce({
      ...failedPipeline,
      overall_status: "draft",
      failed_stage: null,
      retry_count: 1,
    });
    vi.spyOn(studioApi, "getArtifactContent").mockResolvedValueOnce({
      project_id: "p-1",
      name: "status.json",
      content_type: "application/json",
      content: '{"overall_status":"draft"}',
    });

    render(<PipelineStatusBar projectId="p-1" />);

    const resumeBtn = await screen.findByRole("button", { name: /resume pipeline/i });
    fireEvent.click(resumeBtn);
    await waitFor(() => expect(resumeSpy).toHaveBeenCalledWith("p-1", {}));

    fireEvent.click(screen.getByRole("button", { name: /artifacts \(1\)/i }));
    fireEvent.click(screen.getByRole("button", { name: /status\.json/i }));
    expect(await screen.findByText(/\{"overall_status":"draft"\}/i)).toBeInTheDocument();
  });
});
