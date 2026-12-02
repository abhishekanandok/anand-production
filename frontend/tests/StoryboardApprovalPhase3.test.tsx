import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { StoryboardPanel } from "@/components/StoryboardPanel";
import { studioApi } from "@/lib/api";

describe("Phase 3 Storyboard Review & Per-Scene Approval", () => {
  it("approves individual scenes with feedback and renders linked dialogue audio", async () => {
    const sbDoc = {
      id: "sb-1",
      project_id: "p-1",
      script_id: "sc-1",
      total_duration_seconds: 10,
      status: "draft",
      approved_at: null,
      provider: "openai",
      model: "gpt-4o-mini",
      fallback_used: false,
      original_provider: null,
      original_model: null,
      original_error: null,
      estimated_cost_usd: 0.02,
      validation_warnings: [],
      created_at: "2026-12-02T19:00:00Z",
      updated_at: "2026-12-02T19:00:00Z",
      scenes: [
        {
          id: "scene-1",
          project_id: "p-1",
          storyboard_id: "sb-1",
          order_index: 0,
          title: "Opening Cosmos",
          duration_seconds: 10,
          section_id: "intro",
          dialogue_ids: ["dlg-1"],
          characters: ["narrator"],
          visual_type: "remotion_motion_graphics" as const,
          visual_description: "Animated cosmic timeline",
          visual_prompt: "Cosmic scale zoom",
          character_reference: "",
          camera_movement: "Slow push-in",
          camera_angle: "Wide shot",
          animation_type: "Motion graphics",
          lighting: "Nebula glow",
          environment: "Deep space",
          background_music: "Synth swell",
          sound_effects: [],
          transition: "crossfade",
          aspect_ratio: "16:9",
          is_locked: false,
          approval_status: "pending" as const,
          feedback_notes: [],
          production_decision_reason: "Best explained via Remotion typography & scale bars.",
          blender_template: null,
          created_at: "2026-12-02T19:00:00Z",
          updated_at: "2026-12-02T19:00:00Z",
        },
      ],
    };

    vi.spyOn(studioApi, "listDialogues").mockResolvedValueOnce({
      items: [
        {
          id: "dlg-1",
          project_id: "p-1",
          script_id: "sc-1",
          section_id: "intro",
          order_index: 0,
          speaker_id: "ch-1",
          speaker_name: "Narrator",
          speaker_key: "narrator",
          text: "Imagine a cosmic clock ticking for billions of years.",
          emotion: "mysterious",
          pause_after_ms: 350,
          delivery_notes: "",
          voice_id: "onyx",
          voice_provider: "openai_tts",
          voice_model: "tts-1",
          audio_file_path: "storage/projects/p-1/audio/dlg-1.mp3",
          audio_url: "/api/v1/audio/files/p-1/dlg-1.mp3",
          duration_seconds: 3.5,
          audio_status: "completed",
          last_error: null,
          cost_usd: 0.01,
          created_at: "2026-12-02T19:00:00Z",
          updated_at: "2026-12-02T19:00:00Z",
        },
      ],
      total: 1,
    });
    vi.spyOn(studioApi, "getStoryboard")
      .mockResolvedValueOnce(sbDoc)
      .mockResolvedValueOnce({
        ...sbDoc,
        status: "approved",
        scenes: [
          {
            ...sbDoc.scenes[0],
            approval_status: "approved" as const,
            feedback_notes: ["Looks crisp"],
          },
        ],
      });

    const approveSpy = vi.spyOn(studioApi, "approveScene").mockResolvedValueOnce({
      ...sbDoc.scenes[0],
      approval_status: "approved",
      feedback_notes: ["Looks crisp"],
    });

    render(<StoryboardPanel projectId="p-1" />);

    expect(
      await screen.findByText(/Imagine a cosmic clock ticking/i)
    ).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText(/scene feedback note/i), {
      target: { value: "Looks crisp" },
    });
    fireEvent.click(screen.getByRole("button", { name: /approve scene/i }));

    await waitFor(() =>
      expect(approveSpy).toHaveBeenCalledWith("scene-1", {
        approval_status: "approved",
        feedback: "Looks crisp",
      })
    );
    expect(await screen.findByText(/Feedback: Looks crisp/i)).toBeInTheDocument();
  });
});
