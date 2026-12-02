import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { VisualAssetsPanel } from "@/components/VisualAssetsPanel";
import { ApiClientError, studioApi } from "@/lib/api";

describe("Phase 6 Character Lip-Sync Capability Gating UI", () => {
  it("surfaces explicit recovery hint when lip-sync provider is unconfigured", async () => {
    vi.spyOn(studioApi, "listProjectAssets").mockResolvedValueOnce({
      items: [],
      total: 0,
    });
    vi.spyOn(studioApi, "getStoryboard").mockResolvedValueOnce({
      id: "sb-6",
      project_id: "p-6",
      script_id: "scr-6",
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
          id: "sc-lip-1",
          project_id: "p-6",
          storyboard_id: "sb-6",
          order_index: 0,
          title: "Host Monologue",
          duration_seconds: 10,
          section_id: "hook",
          dialogue_ids: ["dlg-1"],
          characters: ["dr_meera"],
          visual_type: "character_animation",
          visual_description: "Dr. Meera speaking to camera",
          visual_prompt: "Close-up of Dr. Meera in observatory",
          character_reference: "",
          camera_movement: "Close-up",
          animation_type: "Character",
          lighting: "Studio",
          environment: "Lab",
          background_music: "Soft",
          sound_effects: [],
          transition: "cut",
          aspect_ratio: "16:9",
          is_locked: false,
          production_decision_reason: "",
          blender_template: null,
          created_at: "2026-12-02T10:00:00Z",
          updated_at: "2026-12-02T10:00:00Z",
        },
      ],
    });

    const lipSpy = vi
      .spyOn(studioApi, "generateSceneLipSync")
      .mockRejectedValueOnce(
        new ApiClientError(
          "Lip-sync generation is disabled because no dedicated lip-sync provider is configured.",
          422,
          "LIPSYNC_NOT_CONFIGURED",
          "Configure LIPSYNC_PROVIDER and LIPSYNC_API_KEY in .env."
        )
      );

    render(<VisualAssetsPanel projectId="p-6" />);
    await waitFor(() =>
      expect(screen.getByText(/Host Monologue/i)).toBeInTheDocument()
    );

    fireEvent.click(
      screen.getByRole("button", { name: /Lip-Sync \(dr_meera\)/i })
    );
    await waitFor(() => expect(lipSpy).toHaveBeenCalledWith("sc-lip-1", {}));
    expect(screen.getByRole("alert")).toHaveTextContent(
      /LIPSYNC_PROVIDER and LIPSYNC_API_KEY/i
    );
  });
});
