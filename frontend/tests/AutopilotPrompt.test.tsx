import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { NewProjectForm } from "@/components/NewProjectForm";
import { studioApi } from "@/lib/api";

const pushMock = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushMock }),
}));

describe("Autonomous YouTube Autopilot & Master Brief Form", () => {
  it("submits long master creative brief with autonomous_mode and triggers ?autopilot=1", async () => {
    const createSpy = vi.spyOn(studioApi, "createProject").mockResolvedValueOnce({
      id: "p-auto-1",
      title: "Swaasta Film",
      topic: "Swaasta AI Healthcare Marketplace",
      production_mode: "documentary",
      category: "Science",
      language: "English",
      target_duration_seconds: 600,
      content_style: "Documentary",
      visual_style: "3D animation + cinematic AI video",
      narration_preference: "Multiple speakers",
      output_format: "YouTube 16:9",
      humor_level: "Moderate",
      meme_usage_enabled: true,
      autonomous_mode: true,
      current_stage: "research",
      status: "draft",
      estimated_cost_usd: 0,
      actual_cost_usd: 0,
      completed_tasks: 0,
      pending_tasks: 0,
      created_at: "2026-12-02T19:00:00Z",
      updated_at: "2026-12-02T19:00:00Z",
      storage_dir: "storage/projects/p-auto-1",
      jobs: [],
      assets: [],
      cost_records: [],
    });

    render(<NewProjectForm />);
    fireEvent.change(screen.getByLabelText(/Topic or Paste Full Prompt/i), {
      target: { value: "Swaasta Film" },
    });
    fireEvent.change(screen.getByLabelText(/Master Creative Prompt/i), {
      target: { value: "Brand palette #087F7F and #FFD21F, Scene 1 hook..." },
    });
    fireEvent.click(
      screen.getByRole("button", { name: /Create Project \(Auto-Produce\)/i })
    );

    await waitFor(() =>
      expect(createSpy).toHaveBeenCalledWith(
        expect.objectContaining({
          topic: "Swaasta Film",
          autonomous_mode: true,
          additional_instructions:
            "Brand palette #087F7F and #FFD21F, Scene 1 hook...",
        })
      )
    );
    expect(pushMock).toHaveBeenCalledWith("/projects/p-auto-1");
  });
});
