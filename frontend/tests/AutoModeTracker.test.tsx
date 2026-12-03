import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { AutoModeStageTracker } from "@/components/AutoModeStageTracker";

describe("AutoModeStageTracker", () => {
  it("renders live stage progress, detail action, and 8-step pills", () => {
    render(
      <AutoModeStageTracker
        projectTitle="Swaasta Film"
        projectHref="/projects/p-1"
        autopilot={{
          project_id: "p-1",
          status: "running",
          current_step: "visual_assets",
          stage_label: "Generating Visuals & Motion",
          detail: "Scene 2/6: Generating visual via gemini-nano-banana-2.1...",
          progress_pct: 68,
          step_index: 6,
          total_steps: 8,
          completed_steps: [
            "youtube_trend_strategy",
            "research",
            "script",
            "voice_and_alignment",
            "storyboard",
          ],
          trend_plan: null,
          export_id: null,
          export_url: null,
          error_message: null,
          warnings: [],
          recent_logs: ["07:10:01 · Storyboard ready (6 scenes)"],
        }}
      />
    );

    expect(
      screen.getByText(/Swaasta Film · Auto Mode Worker \(running\) · Generating Visuals & Motion/i)
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Scene 2\/6: Generating visual via gemini-nano-banana-2.1/i)
    ).toBeInTheDocument();
    expect(screen.getByText("68%")).toBeInTheDocument();
    expect(screen.getByText("6. Visuals")).toBeInTheDocument();
    expect(screen.getByText(/Storyboard ready \(6 scenes\)/i)).toBeInTheDocument();
  });

  it("renders a Resume button when Auto Mode fails and triggers callback on click", () => {
    const onResume = vi.fn();
    render(
      <AutoModeStageTracker
        onResume={onResume}
        autopilot={{
          project_id: "p-1",
          status: "failed",
          current_step: "voice_and_alignment",
          stage_label: "Gemini Voice & Alignment",
          detail: "Failed at voice and alignment: timeout",
          progress_pct: 49,
          step_index: 4,
          total_steps: 8,
          completed_steps: ["youtube_trend_strategy", "research", "script"],
          trend_plan: null,
          export_id: null,
          export_url: null,
          error_message: "Gemini audio alignment timed out after 120s.",
          warnings: [],
          recent_logs: [],
        }}
      />
    );

    const btn = screen.getByRole("button", { name: /Resume 4\. Voice/i });
    fireEvent.click(btn);
    expect(onResume).toHaveBeenCalledTimes(1);
  });
});
