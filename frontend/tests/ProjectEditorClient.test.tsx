import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ProjectEditorClient } from "@/components/ProjectEditorClient";
import { studioApi } from "@/lib/api";
import type { AutopilotStatusResponse, ProjectDetail } from "@/types/studio";

const project = {
  id: "p-1",
  title: "Why cats land on their feet",
  topic: "Why cats land on their feet",
  language: "Hinglish",
  output_format: "Shorts 9:16",
  target_duration_seconds: 30,
} as unknown as ProjectDetail;

function mockMedia() {
  vi.spyOn(studioApi, "getProject").mockResolvedValue(project);
  vi.spyOn(studioApi, "getStoryboard").mockRejectedValue(new Error("none"));
  vi.spyOn(studioApi, "listDialogues").mockResolvedValue({
    total: 1,
    items: [
      {
        id: "d1",
        speaker_key: "kittu",
        speaker_name: "Kittu",
        text: "Meow! Dekho mera kamaal!",
        duration_seconds: 2.4,
        pause_after_ms: 300,
      },
    ] as never,
  });
  vi.spyOn(studioApi, "listProjectCharacters").mockResolvedValue({ total: 0, items: [] });
  vi.spyOn(studioApi, "listProjectAssets").mockResolvedValue({ total: 0, items: [] });
  vi.spyOn(studioApi, "listProjectRenders").mockResolvedValue({ jobs: [], exports: [] });
}

describe("ProjectEditorClient", () => {
  it("shows live shots, cast, activity and stage progress without manual panels", async () => {
    mockMedia();
    const status: AutopilotStatusResponse = {
      project_id: "p-1",
      status: "completed",
      current_step: "completed",
      stage_label: "Completed",
      progress_pct: 100,
      completed_steps: ["research", "script", "voice_and_alignment", "storyboard", "visual_assets"],
      trend_plan: null,
      export_id: null,
      export_url: null,
      error_message: null,
      warnings: ["1 shot(s) failed and will render as plain frames."],
      recent_logs: ["00:39:10 · Shot 'Jump': ready"],
      scenes: [
        {
          scene_id: "s1",
          index: 1,
          title: "Jump",
          duration: 2.7,
          start: 0,
          spoken: "Meow! Dekho mera kamaal!",
          stage: "ready",
          image_url: "/api/v1/assets/files/p-1/a.jpg",
          clip_url: "/api/v1/assets/files/p-1/a.mp4",
          error: null,
        },
        {
          scene_id: "s2",
          index: 2,
          title: "Landing",
          duration: 3,
          start: 2.7,
          spoken: "",
          stage: "failed",
          image_url: null,
          clip_url: null,
          error: "blocked",
        },
      ],
      characters: [
        {
          id: "c1",
          name: "Kittu",
          role: "Curious kitten",
          voice_id: "Leda",
          on_camera: true,
          image_url: null,
        },
      ],
      music_url: "/api/v1/assets/files/p-1/music.mp3",
    };
    vi.spyOn(studioApi, "getProjectAutopilotStatus").mockResolvedValue(status);

    render(<ProjectEditorClient projectId="p-1" />);

    expect(await screen.findByText("Why cats land on their feet")).toBeInTheDocument();
    expect((await screen.findAllByText("Kittu")).length).toBe(2); // cast card + voice track
    expect(screen.getByText(/Curious kitten · Leda/)).toBeInTheDocument();
    expect(screen.getByText(/Shot 'Jump': ready/)).toBeInTheDocument();
    expect(screen.getByText(/1 shot\(s\) failed/)).toBeInTheDocument();
    expect(screen.getByText(/Lyria score/)).toBeInTheDocument();
    // No manual phase tabs (research/script/storyboard editors) on this page.
    expect(screen.queryByRole("button", { name: /^Research$/ })).not.toBeInTheDocument();

    // Selecting a shot previews its clip and shows the spoken line.
    fireEvent.click(screen.getByTitle("1. Jump (2.7s)"));
    expect(await screen.findByText(/Shot 1 · Jump/)).toBeInTheDocument();
    expect(screen.getByText(/Dekho mera kamaal/, { selector: "p" })).toBeInTheDocument();

    // Completed videos invite feedback for Studio Memory.
    expect(screen.getByRole("region", { name: /Teach the studio/i })).toBeInTheDocument();
  });

  it("starts production with one click", async () => {
    mockMedia();
    vi.spyOn(studioApi, "getProjectAutopilotStatus").mockResolvedValue({
      project_id: "p-1",
      status: "idle",
      current_step: "idle",
      completed_steps: [],
      trend_plan: null,
      export_id: null,
      export_url: null,
      error_message: null,
      warnings: [],
    });
    const start = vi.spyOn(studioApi, "startProjectAutopilot").mockResolvedValue({
      project_id: "p-1",
      status: "running",
      current_step: "research",
      completed_steps: [],
      trend_plan: null,
      export_id: null,
      export_url: null,
      error_message: null,
      warnings: [],
    });
    render(<ProjectEditorClient projectId="p-1" />);
    fireEvent.click(await screen.findByRole("button", { name: /Produce video/i }));
    await waitFor(() =>
      expect(start).toHaveBeenCalledWith("p-1", {
        youtube_trend_strategy: true,
        override_budget: true,
      })
    );
  });
});
