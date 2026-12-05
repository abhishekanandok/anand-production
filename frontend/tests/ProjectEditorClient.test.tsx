import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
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
        order_index: 0,
        speaker_key: "kittu",
        speaker_name: "Kittu",
        text: "Meow! Dekho mera kamaal!",
        duration_seconds: 2.4,
        pause_after_ms: 300,
        audio_url: "/api/v1/assets/files/p-1/d1.wav",
        audio_status: "completed",
      },
    ] as never,
  });
  vi.spyOn(studioApi, "listProjectCharacters").mockResolvedValue({ total: 0, items: [] });
  vi.spyOn(studioApi, "listProjectAssets").mockResolvedValue({ total: 0, items: [] });
  vi.spyOn(studioApi, "listProjectRenders").mockResolvedValue({ jobs: [], exports: [] });
  vi.spyOn(studioApi, "getProjectCosts").mockResolvedValue({
    project_id: "p-1",
    estimated_total_usd: 1.25,
    actual_total_usd: 0,
    by_provider: { gemini: 1.25 },
    by_model: { "gemini-omni-1.2-flash": 1.0 },
  });
  vi.spyOn(studioApi, "getProjectCaptions").mockResolvedValue({
    project_id: "p-1",
    burned_in_by_default: true,
    chunks: [
      {
        start: 0,
        end: 2.2,
        speaker_key: "kittu",
        text: "Dekho mera kamaal!",
        words: [
          { word: "Dekho", start: 0, end: 0.5 },
          { word: "mera", start: 0.6, end: 1.0 },
          { word: "kamaal!", start: 1.1, end: 2.0 },
        ],
      },
    ],
  });
  vi.spyOn(studioApi, "getProjectContext").mockResolvedValue({
    project_id: "p-1",
    faceless: true,
    brief: "A teal bottle brand. Visual direction: clean studio shots.",
    sources: [{ kind: "website", ref: "https://mockbottle.com/", ok: true, title: "Mock Bottle Co", detail: "4200 characters read" }],
    images: [{ id: "i1", file_url: "/api/v1/assets/files/p-1/ref_1.png", filename: "bottle.png", role: "subject", description: "teal bottle" }],
    reference_urls: ["https://mockbottle.com/"],
  });
  vi.spyOn(studioApi, "getWebKnowledge").mockResolvedValue({
    project_id: "p-1",
    mode: "auto",
    wanted: false,
    today: "2026-12-05",
    gathered_on: null,
    items: [],
  });
  vi.spyOn(studioApi, "getProjectSoundEffects").mockResolvedValue({
    project_id: "p-1",
    enabled_by_default: true,
    cues: [
      { sound: "impact", label: "Impact", at: 0, duration: 0.7, scene_id: "s1", reason: "Hook hit" },
      { sound: "boing", label: "Boing", at: 3.4, duration: 0.75, scene_id: "s2", reason: "boing" },
    ],
    library: [],
  });
}

const runningStatus: AutopilotStatusResponse = {
  project_id: "p-1",
  status: "running",
  current_step: "visual_assets",
  stage_label: "Animate shots",
  detail: "Animating 2 shots in parallel",
  progress_pct: 62,
  completed_steps: ["research", "script", "voice_and_alignment", "storyboard"],
  trend_plan: null,
  export_id: null,
  export_url: null,
  error_message: null,
  warnings: [],
  recent_logs: ["00:39:10 · Shot 'Jump': ready"],
  started_at: "2026-12-05T10:00:00Z",
  events: [
    {
      kind: "retry",
      label: "video clip 'Landing'",
      model: "gemini-omni-1.2-flash",
      detail: "rate limit (attempt 1/4): 429 RESOURCE_EXHAUSTED",
      delay_seconds: 15,
      at: "2026-12-05T10:03:00Z",
    },
    {
      kind: "fallback",
      label: "video clip 'Landing'",
      model: "gemini-omni-1.1-flash",
      detail: "switched from gemini-omni-1.2-flash to gemini-omni-1.1-flash",
      delay_seconds: null,
      at: "2026-12-05T10:04:00Z",
    },
  ],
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
      engine: "ai_video",
      model: "gemini-omni-1.2-flash",
      clip_seconds: 4,
      started_at: "2026-12-05T10:01:00Z",
      finished_at: "2026-12-05T10:02:30Z",
    },
    {
      scene_id: "s2",
      index: 2,
      title: "Landing",
      duration: 3,
      start: 2.7,
      spoken: "",
      stage: "animating",
      image_url: "/api/v1/assets/files/p-1/b.jpg",
      clip_url: null,
      error: null,
      engine: "ai_video",
      started_at: "2026-12-05T10:01:00Z",
    },
    {
      scene_id: "s3",
      index: 3,
      title: "Stat card",
      duration: 2,
      start: 5.7,
      spoken: "",
      stage: "ready",
      image_url: null,
      clip_url: "/api/v1/assets/files/p-1/c.mp4",
      error: null,
      engine: "motion_graphics",
      model: "remotion",
    },
  ],
  characters: [
    { id: "c1", name: "Kittu", role: "Curious kitten", voice_id: "Leda", on_camera: true, image_url: null },
  ],
  music_url: "/api/v1/assets/files/p-1/music.mp3",
};

afterEach(() => vi.restoreAllMocks());

describe("ProjectEditorClient (NLE editor)", () => {
  it("shows a layered timeline, live stages, cost and retry/fallback telemetry", async () => {
    mockMedia();
    vi.spyOn(studioApi, "getProjectAutopilotStatus").mockResolvedValue(runningStatus);

    render(<ProjectEditorClient projectId="p-1" />);

    expect(
      await screen.findByRole("heading", { level: 1, name: "Why cats land on their feet" })
    ).toBeInTheDocument();
    // Live status + overall progress
    expect(screen.getAllByText(/Animate shots/).length).toBeGreaterThan(0);
    expect(screen.getByText("LIVE")).toBeInTheDocument();
    // Layered tracks
    const timeline = screen.getByRole("region", { name: "Timeline" });
    for (const t of ["Captions", "Graphics", "Video", "Voice", "Music", "SFX"]) {
      expect(within(timeline).getByText(t)).toBeInTheDocument();
    }
    expect(within(timeline).getByRole("button", { name: "Shot 3: Stat card" })).toBeInTheDocument();
    expect(within(timeline).getByText(/Lyria score/)).toBeInTheDocument();
    // Caption layer (from our own word alignment) and SFX layer.
    expect(await within(timeline).findByTitle("Dekho mera kamaal!")).toBeInTheDocument();
    expect(within(timeline).getByRole("button", { name: /Sound effect Boing at 3.4s/ })).toBeInTheDocument();
    // The monitor previews the caption with the spoken word highlighted.
    expect(screen.getByLabelText("Caption preview")).toHaveTextContent("Dekho mera kamaal!");
    expect(within(timeline).getByRole("button", { name: "Play line: Kittu" })).toBeInTheDocument();
    // Creator context: reference image role, website read, the brief.
    const inspector = screen.getByRole("complementary", { name: "Inspector" });
    expect(await within(inspector).findByText("Mock Bottle Co")).toBeInTheDocument();
    expect(within(inspector).getByText("subject")).toBeInTheDocument();
    expect(within(inspector).getByText(/Brief the studio is following/)).toBeInTheDocument();
    // Project inspector: cast, cost
    expect(screen.getByText(/Curious kitten · Leda/)).toBeInTheDocument();
    expect((await screen.findAllByText("$1.25")).length).toBe(2); // header + inspector
    // Activity: retries & fallbacks are visible
    fireEvent.click(screen.getByRole("tab", { name: /Retries & fallbacks/ }));
    expect(screen.getAllByText(/Switched model/).length).toBeGreaterThan(0);
    // No manual phase tabs on this page.
    expect(screen.queryByRole("button", { name: /^Research$/ })).not.toBeInTheDocument();
  });

  it("inspects a shot: engine, model, timings and its own retries", async () => {
    mockMedia();
    vi.spyOn(studioApi, "getProjectAutopilotStatus").mockResolvedValue(runningStatus);
    render(<ProjectEditorClient projectId="p-1" />);

    fireEvent.click(await screen.findByRole("button", { name: "Shot 1: Jump" }));
    const inspector = screen.getByRole("complementary", { name: "Inspector" });
    expect(within(inspector).getByText("Jump")).toBeInTheDocument();
    expect(within(inspector).getByText("gemini-omni-1.2-flash")).toBeInTheDocument();
    expect(within(inspector).getByText("1m 30s")).toBeInTheDocument();
    expect(within(inspector).getByText(/None for this shot/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Shot 2: Landing" }));
    expect(within(inspector).getByText(/Retries & fallbacks \(2\)/)).toBeInTheDocument();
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

  it("invites feedback once the video is complete", async () => {
    mockMedia();
    vi.spyOn(studioApi, "getProjectAutopilotStatus").mockResolvedValue({
      ...runningStatus,
      status: "completed",
      current_step: "completed",
    });
    render(<ProjectEditorClient projectId="p-1" />);
    expect(await screen.findByRole("region", { name: /Teach the studio/i })).toBeInTheDocument();
  });
});

describe("Re-render honours the caption and SFX tracks", () => {
  it("turns captions off and keeps SFX when S1 is hidden", async () => {
    mockMedia();
    vi.spyOn(studioApi, "getProjectAutopilotStatus").mockResolvedValue({
      ...runningStatus,
      status: "completed",
      current_step: "completed",
    });
    vi.spyOn(studioApi, "listProjectRenders").mockResolvedValue({
      jobs: [],
      exports: [
        {
          id: "e1",
          file_url: "/api/v1/exports/e1/download?kind=video",
          created_at: "2026-12-05T10:10:00Z",
          is_preview: false,
          resolution: "1080x1920",
          duration_seconds: 8,
        } as never,
      ],
    });
    const startRender = vi.spyOn(studioApi, "startRender").mockResolvedValue({
      id: "job-1",
      status: "queued",
      progress: 0,
    } as never);
    vi.spyOn(studioApi, "getRenderJob").mockResolvedValue({ id: "job-1", status: "running", progress: 10 } as never);

    render(<ProjectEditorClient projectId="p-1" />);
    fireEvent.click(await screen.findByRole("button", { name: "Hide Captions" }));
    fireEvent.click(await screen.findByRole("button", { name: /Re-render with changes/ }));
    await waitFor(() =>
      expect(startRender).toHaveBeenCalledWith(
        "p-1",
        expect.objectContaining({
          subtitle_config: expect.objectContaining({ enabled: false, style: "karaoke" }),
          sound_effects: true,
        })
      )
    );
  });
});

describe("Storyboard review gate", () => {
  it("shows the planned shots and lines, and approves or revises with feedback", async () => {
    mockMedia();
    vi.spyOn(studioApi, "getProject").mockResolvedValue({
      ...project,
      review_notes: ["(shots) Open on the sky"],
    } as ProjectDetail);
    vi.spyOn(studioApi, "getStoryboard").mockResolvedValue({
      storyboard: {} as never,
      scenes: [
        {
          id: "s1",
          title: "Blue sky",
          duration_seconds: 3.2,
          start_seconds: 0,
          visual_description: "Wide shot of a clear blue sky over the city",
          spoken_lines: [
            { dialogue_id: "d1", speaker_key: "n", speaker_name: "Narrator", text: "The sky looks blue because of the ocean.", on_camera: false },
          ],
        },
      ] as never,
    } as never);
    vi.spyOn(studioApi, "getProjectAutopilotStatus").mockResolvedValue({
      ...runningStatus,
      status: "awaiting_review",
      current_step: "storyboard_review",
      scenes: [],
    });
    const review = vi.spyOn(studioApi, "reviewStoryboard").mockResolvedValue({
      ...runningStatus,
      status: "running",
      current_step: "research",
    });

    render(<ProjectEditorClient projectId="p-1" />);
    const panel = await screen.findByRole("region", { name: "Review the shot plan" });
    expect(within(panel).getByText("Blue sky")).toBeInTheDocument();
    expect(within(panel).getByText(/because of the ocean/)).toBeInTheDocument();
    expect(within(panel).getByText("(shots) Open on the sky")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Waiting for your review/ })).toBeDisabled();

    const revise = within(panel).getByRole("button", { name: /Revise with my feedback/ });
    expect(revise).toBeDisabled();
    fireEvent.change(within(panel).getByLabelText("Feedback"), {
      target: { value: "Wrong fact: it is Rayleigh scattering, not the ocean." },
    });
    fireEvent.click(within(panel).getByRole("radio", { name: /Facts & script/ }));
    fireEvent.click(revise);
    await waitFor(() =>
      expect(review).toHaveBeenCalledWith("p-1", {
        action: "revise",
        scope: "facts",
        feedback: "Wrong fact: it is Rayleigh scattering, not the ocean.",
      })
    );
    // Production resumed: the review panel goes away.
    await waitFor(() =>
      expect(screen.queryByRole("region", { name: "Review the shot plan" })).not.toBeInTheDocument()
    );
  });

  it("approves the plan with one click", async () => {
    mockMedia();
    vi.spyOn(studioApi, "getProjectAutopilotStatus").mockResolvedValue({
      ...runningStatus,
      status: "awaiting_review",
      current_step: "storyboard_review",
    });
    vi.spyOn(studioApi, "getStoryboard").mockResolvedValue({
      storyboard: {} as never,
      scenes: [{ id: "s1", title: "Shot", duration_seconds: 2, spoken_lines: [] }] as never,
    } as never);
    const review = vi.spyOn(studioApi, "reviewStoryboard").mockResolvedValue({ ...runningStatus });
    render(<ProjectEditorClient projectId="p-1" />);
    fireEvent.click(await screen.findByRole("button", { name: /Approve & animate/ }));
    await waitFor(() =>
      expect(review).toHaveBeenCalledWith("p-1", { action: "approve", scope: "shots", feedback: "" })
    );
  });
});

describe("Stop button", () => {
  it("stops a running production after confirmation and offers to resume", async () => {
    mockMedia();
    vi.spyOn(studioApi, "getProjectAutopilotStatus").mockResolvedValue(runningStatus);
    const stop = vi.spyOn(studioApi, "stopAutopilot").mockResolvedValue({
      ...runningStatus,
      status: "stopped",
      detail: "Stopped by you during Generating Visuals & Motion.",
    });
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);

    render(<ProjectEditorClient projectId="p-1" />);
    fireEvent.click(await screen.findByRole("button", { name: "Stop production" }));
    expect(confirm).toHaveBeenCalled();
    await waitFor(() => expect(stop).toHaveBeenCalledWith("p-1"));
    expect(await screen.findByRole("button", { name: /Resume production/ })).toBeEnabled();
    expect(screen.queryByRole("button", { name: "Stop production" })).not.toBeInTheDocument();
  });

  it("does nothing when the confirmation is declined", async () => {
    mockMedia();
    vi.spyOn(studioApi, "getProjectAutopilotStatus").mockResolvedValue(runningStatus);
    const stop = vi.spyOn(studioApi, "stopAutopilot");
    vi.spyOn(window, "confirm").mockReturnValue(false);
    render(<ProjectEditorClient projectId="p-1" />);
    fireEvent.click(await screen.findByRole("button", { name: "Stop production" }));
    expect(stop).not.toHaveBeenCalled();
  });
});
