import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { MetadataPanel } from "@/components/MetadataPanel";
import { SettingsClient } from "@/components/SettingsClient";
import { ApiClientError, studioApi } from "@/lib/api";

describe("MetadataPanel", () => {
  it("generates YouTube metadata, renders 16:9 thumbnail, and approves publishing package", async () => {
    vi.spyOn(studioApi, "getMetadata").mockRejectedValueOnce(
      new ApiClientError("Not generated yet", 404, "NOT_FOUND")
    );
    vi.spyOn(studioApi, "listAuditLogs")
      .mockResolvedValueOnce({ items: [], total: 0 })
      .mockResolvedValue({
        items: [
          {
            id: "log-1",
            project_id: "p-1",
            action: "metadata_approved_for_publishing",
            actor: "creator",
            details: {},
            created_at: "2026-12-02T12:00:00Z",
          },
        ],
        total: 1,
      });
    vi.spyOn(studioApi, "getProjectCosts").mockResolvedValue({
      project_id: "p-1",
      estimated_total_usd: 0.42,
      actual_total_usd: 0.38,
      by_provider: { gemini: 0.12, openai: 0.26 },
      by_model: { "gemini-2.5-flash": 0.12, "gpt-image-1": 0.26 },
    });

    const baseMeta = {
      id: "meta-1",
      project_id: "p-1",
      youtube_title: "Quantum Entanglement Mystery Explained!",
      alternative_titles: ["Spooky Action at a Distance"],
      description: "Deep dive science documentary in Hinglish.",
      tags: ["quantum physics", "science"],
      hashtags: ["#science", "#quantum"],
      pinned_comment: "What topic should we cover next?",
      short_form_captions: ["Space ka sabse ajeeb phenomenon!"],
      thumbnail_overlay_text: "REALITY BROKEN?",
      thumbnail_prompt: "Glowing entangled photons, gold & cyan dark studio style",
      thumbnail_asset_id: null,
      thumbnail_url: null,
      approval_status: "pending",
      provider: "mock",
      model: "mock-model-v1",
      estimated_cost_usd: 0.01,
      created_at: "2026-12-02T12:00:00Z",
      updated_at: "2026-12-02T12:00:00Z",
    };

    vi.spyOn(studioApi, "generateMetadata").mockResolvedValueOnce(baseMeta);
    vi.spyOn(studioApi, "generateThumbnail").mockResolvedValueOnce({
      ...baseMeta,
      thumbnail_asset_id: "asset-thumb-1",
      thumbnail_url: "/api/v1/assets/asset-thumb-1/file",
    });
    const updateSpy = vi.spyOn(studioApi, "updateMetadata").mockResolvedValueOnce({
      ...baseMeta,
      thumbnail_asset_id: "asset-thumb-1",
      thumbnail_url: "/api/v1/assets/asset-thumb-1/file",
      approval_status: "approved",
    });
    const onApproved = vi.fn();

    render(<MetadataPanel projectId="p-1" onApproved={onApproved} />);

    fireEvent.click(
      await screen.findByRole("button", { name: /generate metadata/i })
    );
    expect(
      await screen.findByDisplayValue("Quantum Entanglement Mystery Explained!")
    ).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: /generate 16:9 thumbnail/i })
    );
    expect(
      await screen.findByAltText("Quantum Entanglement Mystery Explained!")
    ).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: /approve for publishing/i })
    );
    await waitFor(() =>
      expect(updateSpy).toHaveBeenCalledWith(
        "p-1",
        expect.objectContaining({ approval_status: "approved" })
      )
    );
    expect(onApproved).toHaveBeenCalled();
    expect(
      await screen.findByText("metadata_approved_for_publishing")
    ).toBeInTheDocument();
  });
});

describe("SettingsClient Cost Analytics", () => {
  it("renders monthly budget analytics and provider/model spend breakdown", async () => {
    vi.spyOn(studioApi, "getProvidersStatus").mockResolvedValueOnce({
      default_provider: "gemini",
      tasks: [],
      system_tools: [],
    });
    vi.spyOn(studioApi, "getProvidersCapabilities").mockResolvedValueOnce({
      providers: [],
    });
    vi.spyOn(studioApi, "getCostSummary").mockResolvedValueOnce({
      cost_tracking_enabled: true,
      monthly_budget_usd: 50,
      current_month_estimated_usd: 3.1,
      current_month_actual_usd: 2.75,
      remaining_budget_usd: 47.25,
      budget_exceeded: false,
      require_approval_before_expensive_generation: true,
      by_provider: { gemini: 0.75, openai: 2.0 },
      by_model: { "gemini-2.5-flash": 0.75, "gpt-image-1": 2.0 },
    });

    render(<SettingsClient />);

    expect(
      await screen.findByText(/Monthly Cost & Budget Analytics/i)
    ).toBeInTheDocument();
    expect(screen.getByText("$2.75")).toBeInTheDocument();
    expect(screen.getByText("$50.00")).toBeInTheDocument();
    expect(screen.getByText("gemini-2.5-flash")).toBeInTheDocument();
    expect(screen.getByText("gpt-image-1")).toBeInTheDocument();
  });
});
