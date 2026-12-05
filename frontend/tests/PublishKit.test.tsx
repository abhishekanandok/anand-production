import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PublishKit } from "@/components/editor/PublishKit";
import { studioApi } from "@/lib/api";
import type { PublishingMetadataItem } from "@/types/studio";

const meta: PublishingMetadataItem = {
  id: "m1",
  project_id: "p-1",
  youtube_title: "Billi hamesha pairon pe kyun girti hai?",
  alternative_titles: ["The cat righting reflex"],
  description: "Ever wondered how cats always land on their feet?\n\nWatch till the end!",
  tags: ["cat physics", "righting reflex"],
  hashtags: ["#shorts", "science"],
  pinned_comment: "Which animal next?",
  short_form_captions: [],
  thumbnail_overlay_text: "ALWAYS LANDS?!",
  thumbnail_prompt: "A cartoon kitten mid-flip",
  thumbnail_asset_id: "asset-thumb",
  thumbnail_url: "/api/v1/assets/files/p-1/thumbnail_ab.png",
  approval_status: "approved",
  provider: "gemini",
  model: "gemini-3.6-flash",
  estimated_cost_usd: 0.01,
  created_at: "2026-12-05T10:00:00Z",
  updated_at: "2026-12-05T10:00:00Z",
};

afterEach(() => vi.restoreAllMocks());

describe("PublishKit", () => {
  it("shows the thumbnail with a download link and copies SEO title, description and tags", async () => {
    vi.spyOn(studioApi, "getMetadata").mockResolvedValue(meta);
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    const onThumb = vi.fn();

    render(<PublishKit projectId="p-1" format="Shorts 9:16" refreshKey="completed" busy={false} onThumbnail={onThumb} />);

    expect(await screen.findByText(meta.youtube_title)).toBeInTheDocument();
    expect(onThumb).toHaveBeenCalledWith(meta.thumbnail_url);
    expect(screen.getByAltText(/Thumbnail for/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Download thumbnail/ })).toHaveAttribute(
      "href",
      expect.stringContaining("/assets/asset-thumb/download")
    );

    fireEvent.click(screen.getByRole("button", { name: "Copy title" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(meta.youtube_title));
    expect(await screen.findByText("Copied")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Copy description" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(meta.description));

    fireEvent.click(screen.getByRole("button", { name: "Copy tags" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith("cat physics, righting reflex"));

    fireEvent.click(screen.getByRole("button", { name: "Copy hashtags" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith("#shorts #science"));
  });

  it("regenerates the thumbnail on demand", async () => {
    vi.spyOn(studioApi, "getMetadata").mockResolvedValue(meta);
    const regen = vi
      .spyOn(studioApi, "generateThumbnail")
      .mockResolvedValue({ ...meta, thumbnail_url: "/api/v1/assets/files/p-1/thumbnail_new.png" });
    render(<PublishKit projectId="p-1" format="YouTube 16:9" refreshKey="completed" busy={false} />);

    fireEvent.click(await screen.findByRole("button", { name: /Regenerate/ }));
    await waitFor(() => expect(regen).toHaveBeenCalledWith("p-1", { override_budget: true }));
    expect(await screen.findByAltText(/Thumbnail for/)).toHaveAttribute(
      "src",
      expect.stringContaining("thumbnail_new.png")
    );
  });

  it("offers to generate when nothing exists yet", async () => {
    vi.spyOn(studioApi, "getMetadata").mockRejectedValue(new Error("404"));
    render(<PublishKit projectId="p-1" format="YouTube 16:9" refreshKey="idle" busy={false} />);
    expect(await screen.findByRole("button", { name: /Generate SEO & thumbnail/ })).toBeInTheDocument();
  });
});
