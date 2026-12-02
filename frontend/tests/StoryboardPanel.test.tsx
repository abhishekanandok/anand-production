import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { StoryboardPanel } from "@/components/StoryboardPanel";
import { ApiClientError, studioApi } from "@/lib/api";

describe("StoryboardPanel", () => {
  it("generates storyboard scenes and toggles scene lock", async () => {
    vi.spyOn(studioApi, "getStoryboard").mockRejectedValueOnce(
      new ApiClientError("Not found", 404, "NOT_FOUND")
    );
    const scene = {
      id: "sc-1",
      project_id: "p-1",
      storyboard_id: "sb-1",
      order_index: 0,
      title: "Event Horizon Orbit",
      duration_seconds: 12,
      section_id: "hook",
      dialogue_ids: [],
      characters: ["narrator"],
      visual_type: "blender_3d" as const,
      visual_description: "3D orbit around accretion disk.",
      visual_prompt: "Black hole accretion disk in 3D",
      character_reference: "",
      camera_movement: "Orbit",
      animation_type: "3D rotation",
      lighting: "Rim light",
      environment: "Deep space",
      background_music: "Synth drone",
      sound_effects: [],
      transition: "crossfade",
      aspect_ratio: "16:9",
      is_locked: false,
      production_decision_reason: "Blender 3D handles lensing.",
      blender_template: "black_hole",
      created_at: "2026-12-02T10:00:00Z",
      updated_at: "2026-12-02T10:00:00Z",
    };

    vi.spyOn(studioApi, "generateStoryboard").mockResolvedValueOnce({
      id: "sb-1",
      project_id: "p-1",
      script_id: "scr-1",
      total_duration_seconds: 12,
      status: "draft",
      approved_at: null,
      provider: "mock",
      model: "mock-model-v1",
      fallback_used: false,
      original_provider: null,
      original_model: null,
      original_error: null,
      estimated_cost_usd: 0,
      scenes: [scene],
      validation_warnings: [],
      created_at: "2026-12-02T10:00:00Z",
      updated_at: "2026-12-02T10:00:00Z",
    });

    const lockSpy = vi
      .spyOn(studioApi, "setSceneLock")
      .mockResolvedValueOnce({ ...scene, is_locked: true });

    render(<StoryboardPanel projectId="p-1" mode="storyboard" />);

    fireEvent.click(await screen.findByRole("button", { name: /generate storyboard/i }));
    expect(await screen.findByDisplayValue("Event Horizon Orbit")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /lock scene/i }));
    await waitFor(() => {
      expect(lockSpy).toHaveBeenCalledWith("sc-1", true);
      expect(
        screen.getByRole("button", { name: /unlock scene/i })
      ).toBeInTheDocument();
    });
  });
});
