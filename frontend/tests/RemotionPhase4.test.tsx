import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { VisualAssetsPanel } from "@/components/VisualAssetsPanel";
import { studioApi } from "@/lib/api";

describe("Phase 4 Remotion Motion Graphics Panel Actions", () => {
  it("renders full motion graphics and preview frame on a storyboard scene", async () => {
    vi.spyOn(studioApi, "listProjectAssets").mockResolvedValueOnce({
      items: [],
      total: 0,
    });
    vi.spyOn(studioApi, "getStoryboard").mockResolvedValueOnce({
      id: "sb-4",
      project_id: "p-4",
      script_id: "scr-4",
      total_duration_seconds: 12,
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
          id: "sc-remotion-1",
          project_id: "p-4",
          storyboard_id: "sb-4",
          order_index: 0,
          title: "Photon Escape Chart",
          duration_seconds: 12,
          section_id: "hook",
          dialogue_ids: [],
          characters: [],
          visual_type: "remotion_motion_graphics",
          visual_description: "Animated telemetry",
          visual_prompt: "Show escape velocity bar comparison",
          character_reference: "",
          camera_movement: "Slow push-in",
          animation_type: "Motion graphics",
          lighting: "Neon dark",
          environment: "Abstract telemetry",
          background_music: "Synth pulse",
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

    const remotionSpy = vi
      .spyOn(studioApi, "generateSceneRemotion")
      .mockResolvedValueOnce({
        scene_id: "sc-remotion-1",
        asset: {
          id: "asset-remotion-1",
          project_id: "p-4",
          scene_id: "sc-remotion-1",
          asset_type: "motion_graphics",
          provider: "remotion",
          model: "chart",
          prompt: "chart: Escape Velocity",
          reference_asset_ids: [],
          cache_key: "ck-1",
          cache_hit: false,
          output_path: "storage/projects/p-4/assets/scene_sc-remotion-1.mp4",
          file_url: "/api/v1/assets/files/p-4/scene_sc-remotion-1.mp4",
          mime_type: "video/mp4",
          width: 1920,
          height: 1080,
          duration_seconds: 12,
          status: "completed",
          approval_status: "pending",
          cost_usd: 0,
          is_reusable: true,
          created_at: "2026-12-02T10:00:00Z",
          updated_at: "2026-12-02T10:00:00Z",
        },
        spec: { templateType: "chart", headline: "Escape Velocity" },
        generated_tsx_path: "remotion/src/generated/scene_sc_remotion_1.tsx",
        repair_attempts: 1,
        cached: false,
        preview_only: false,
      })
      .mockResolvedValueOnce({
        scene_id: "sc-remotion-1",
        asset: {
          id: "asset-remotion-still-1",
          project_id: "p-4",
          scene_id: "sc-remotion-1",
          asset_type: "image",
          provider: "remotion",
          model: "chart",
          prompt: "chart: Escape Velocity",
          reference_asset_ids: [],
          cache_key: "ck-still-1",
          cache_hit: false,
          output_path: "storage/projects/p-4/assets/scene_sc-remotion-1.png",
          file_url: "/api/v1/assets/files/p-4/scene_sc-remotion-1.png",
          mime_type: "image/png",
          width: 1920,
          height: 1080,
          duration_seconds: null,
          status: "completed",
          approval_status: "pending",
          cost_usd: 0,
          is_reusable: true,
          created_at: "2026-12-02T10:00:00Z",
          updated_at: "2026-12-02T10:00:00Z",
        },
        spec: { templateType: "chart", headline: "Escape Velocity" },
        generated_tsx_path: "remotion/src/generated/scene_sc_remotion_1.tsx",
        repair_attempts: 0,
        cached: false,
        preview_only: true,
      });

    render(<VisualAssetsPanel projectId="p-4" />);
    await waitFor(() =>
      expect(screen.getByText(/Photon Escape Chart/i)).toBeInTheDocument()
    );

    fireEvent.click(screen.getByRole("button", { name: /Render Motion Graphics/i }));
    await waitFor(() =>
      expect(remotionSpy).toHaveBeenCalledWith("sc-remotion-1", {
        preview_only: false,
      })
    );
    expect(
      screen.getByText(/Rendered Remotion motion graphics MP4 \(chart, auto-repaired 1x\)/i)
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Preview Frame/i }));
    await waitFor(() =>
      expect(remotionSpy).toHaveBeenCalledWith("sc-remotion-1", {
        preview_only: true,
      })
    );
    expect(
      screen.getByText(/Rendered Remotion preview frame \(chart\)/i)
    ).toBeInTheDocument();
  });
});
