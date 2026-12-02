import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { VisualAssetsPanel } from "@/components/VisualAssetsPanel";
import { studioApi } from "@/lib/api";

describe("Phase 5 Animate Image Ken Burns Controls", () => {
  it("triggers Ken Burns image-to-motion animation and adds MP4 clip", async () => {
    vi.spyOn(studioApi, "listProjectAssets").mockResolvedValueOnce({
      items: [],
      total: 0,
    });
    vi.spyOn(studioApi, "getStoryboard").mockResolvedValueOnce({
      id: "sb-5",
      project_id: "p-5",
      script_id: "scr-5",
      total_duration_seconds: 8,
      status: "approved",
      approved_at: null,
      provider: "mock",
      model: "mock-model-v1",
      fallback_used: false,
      original_provider: null,
      original_model: null,
      original_error: null,
      estimated_cost_usd: 0,
      validation_warnings: [],
      created_at: "2026-12-02T10:00:00Z",
      updated_at: "2026-12-02T10:00:00Z",
      scenes: [
        {
          id: "sc-kb-1",
          project_id: "p-5",
          storyboard_id: "sb-5",
          order_index: 0,
          title: "Solar Flare Still",
          duration_seconds: 8,
          section_id: "hook",
          dialogue_ids: [],
          characters: [],
          visual_type: "ai_image",
          visual_description: "Solar corona",
          visual_prompt: "Glowing solar flare eruption",
          character_reference: "",
          camera_movement: "Slow push-in",
          animation_type: "Ken Burns",
          lighting: "Fiery",
          environment: "Space",
          background_music: "Drone",
          sound_effects: [],
          transition: "crossfade",
          aspect_ratio: "16:9",
          is_locked: false,
          production_decision_reason: "",
          blender_template: null,
          created_at: "2026-12-02T10:00:00Z",
          updated_at: "2026-12-02T10:00:00Z",
        },
      ],
    });

    const animSpy = vi
      .spyOn(studioApi, "animateSceneImage")
      .mockResolvedValueOnce({
        id: "asset-kb-1",
        project_id: "p-5",
        scene_id: "sc-kb-1",
        asset_type: "video_clip",
        provider: "ffmpeg_ken_burns",
        model: "Slow push-in",
        prompt: "Ken Burns (Slow push-in) from image",
        reference_asset_ids: ["img-1"],
        cache_key: "ck-kb-1",
        cache_hit: false,
        output_path: "storage/projects/p-5/assets/motion_sc-kb-1.mp4",
        file_url: "/api/v1/assets/files/p-5/motion_sc-kb-1.mp4",
        mime_type: "video/mp4",
        width: 1920,
        height: 1080,
        duration_seconds: 8,
        status: "completed",
        approval_status: "pending",
        cost_usd: 0,
        is_reusable: true,
        created_at: "2026-12-02T10:00:00Z",
        updated_at: "2026-12-02T10:00:00Z",
      });

    render(<VisualAssetsPanel projectId="p-5" />);
    await waitFor(() =>
      expect(screen.getByText(/Solar Flare Still/i)).toBeInTheDocument()
    );

    fireEvent.click(screen.getByRole("button", { name: /Animate Image/i }));
    await waitFor(() =>
      expect(animSpy).toHaveBeenCalledWith("sc-kb-1", {
        camera_movement: "Slow push-in",
      })
    );
    expect(
      screen.getByText(/Animated scene image \(Slow push-in Ken Burns MP4\)/i)
    ).toBeInTheDocument();
  });
});
