import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { MemesPanel } from "@/components/MemesPanel";
import { studioApi } from "@/lib/api";

describe("MemesPanel", () => {
  it("suggests scene-aware memes and approves placement", async () => {
    vi.spyOn(studioApi, "listMemes").mockResolvedValueOnce({ items: [], total: 0 });
    vi.spyOn(studioApi, "listProjectMemes").mockResolvedValueOnce({
      items: [],
      total: 0,
    });

    const placement = {
      id: "mp-1",
      project_id: "p-1",
      scene_id: "sc-1",
      scene_title: "Light Escape Hook",
      meme_asset_id: null,
      meme_asset_name: null,
      category: "Shock" as const,
      reaction_preset: "dramatic_zoom",
      caption_text: "Wait... light bhi escape nahi kar sakti?!",
      rationale: "Comedic pause",
      start_offset_seconds: 2,
      duration_seconds: 2.5,
      audio_sync_mode: "sfx_overlay" as const,
      approval_status: "pending",
      created_at: "2026-12-02T10:00:00Z",
      updated_at: "2026-12-02T10:00:00Z",
    };

    vi.spyOn(studioApi, "suggestProjectMemes").mockResolvedValueOnce({
      items: [placement],
      total: 1,
    });
    const approveSpy = vi
      .spyOn(studioApi, "approveMemePlacement")
      .mockResolvedValueOnce({ ...placement, approval_status: "approved" });

    render(<MemesPanel projectId="p-1" memeEnabled />);

    fireEvent.click(
      await screen.findByRole("button", { name: /suggest scene memes/i })
    );
    expect(
      await screen.findByText(/Wait\.\.\. light bhi escape nahi kar sakti/i)
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /approve meme/i }));
    await waitFor(() => {
      expect(approveSpy).toHaveBeenCalledWith("mp-1", {
        approval_status: "approved",
      });
    });
  });
});
