import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { VisualAssetsPanel } from "@/components/VisualAssetsPanel";
import { studioApi } from "@/lib/api";

describe("VisualAssetsPanel", () => {
  it("generates scene image and displays cache hit indicator", async () => {
    vi.spyOn(studioApi, "listProjectAssets").mockResolvedValueOnce({
      items: [],
      total: 0,
    });
    vi.spyOn(studioApi, "getStoryboard").mockResolvedValueOnce({
      id: "sb-1",
      project_id: "p-1",
      script_id: "scr-1",
      total_duration_seconds: 10,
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
          id: "sc-1",
          project_id: "p-1",
          storyboard_id: "sb-1",
          order_index: 0,
          title: "Accretion Disk",
          duration_seconds: 10,
          section_id: "hook",
          dialogue_ids: [],
          characters: [],
          visual_type: "ai_image",
          visual_description: "Disk",
          visual_prompt: "Glowing accretion disk",
          character_reference: "",
          camera_movement: "Orbit",
          animation_type: "3D",
          lighting: "Rim",
          environment: "Space",
          background_music: "Ambient",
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

    const genSpy = vi.spyOn(studioApi, "generateSceneVisual").mockResolvedValueOnce({
      id: "a-1",
      project_id: "p-1",
      scene_id: "sc-1",
      asset_type: "image",
      provider: "mock",
      model: "mock-image-v1",
      prompt: "Glowing accretion disk",
      reference_asset_ids: [],
      cache_key: "abc",
      cache_hit: true,
      output_path: "storage/projects/p-1/assets/a.png",
      file_url: "/api/v1/assets/files/p-1/a.png",
      mime_type: "image/png",
      width: 320,
      height: 180,
      duration_seconds: null,
      status: "completed",
      approval_status: "pending",
      cost_usd: 0,
      is_reusable: true,
      created_at: "2026-12-02T10:00:00Z",
      updated_at: "2026-12-02T10:00:00Z",
    });

    render(<VisualAssetsPanel projectId="p-1" />);
    fireEvent.click(await screen.findByRole("button", { name: /generate image/i }));

    await waitFor(() => {
      expect(genSpy).toHaveBeenCalledWith("sc-1", { force_regenerate: false });
      expect(screen.getByText("Cache Hit")).toBeInTheDocument();
    });
  });
});
