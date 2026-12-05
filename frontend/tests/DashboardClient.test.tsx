import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { DashboardClient } from "@/components/DashboardClient";
import { ApiClientError, studioApi } from "@/lib/api";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
}));

describe("DashboardClient", () => {
  it("renders projects returned from API", async () => {
    vi.spyOn(studioApi, "listProjects").mockResolvedValueOnce({
      total: 1,
      items: [
        {
          id: "p-1",
          title: "Black Holes Mystery",
          topic: "The Mystery of Black Holes",
          category: "Science",
          language: "Hinglish",
          target_duration_seconds: 600,
          content_style: "Documentary",
          visual_style: "3D animation + cinematic AI video",
          narration_preference: "Multiple speakers",
          output_format: "YouTube 16:9",
          humor_level: "Moderate",
          meme_usage_enabled: true,
          current_stage: "research",
          status: "draft",
          estimated_cost_usd: 0,
          actual_cost_usd: 0,
          completed_tasks: 0,
          pending_tasks: 0,
          created_at: "2026-12-02T09:00:00Z",
          updated_at: "2026-12-02T09:00:00Z",
        },
      ],
    });
    vi.spyOn(studioApi, "getCostSummary").mockResolvedValueOnce({
      cost_tracking_enabled: true,
      monthly_budget_usd: 50,
      current_month_estimated_usd: 0,
      current_month_actual_usd: 0,
      remaining_budget_usd: 50,
      budget_exceeded: false,
      require_approval_before_expensive_generation: true,
      by_provider: {},
      by_model: {},
    });
    vi.spyOn(studioApi, "getProvidersStatus").mockResolvedValueOnce({
      default_provider: "gemini",
      tasks: [],
      system_tools: [],
    });

    vi.spyOn(studioApi, "listSkills").mockResolvedValue([]);
    render(<DashboardClient />);

    expect(await screen.findByText("Black Holes Mystery")).toBeInTheDocument();
    expect(screen.getAllByText(/Hinglish/i).length).toBeGreaterThanOrEqual(1);
  });

  it("displays clear recovery alert when backend or database is unavailable", async () => {
    vi.spyOn(studioApi, "listProjects").mockRejectedValueOnce(
      new ApiClientError(
        "Cloud MongoDB is unreachable.",
        503,
        "DATABASE_UNAVAILABLE",
        "Verify MONGODB_URI in .env."
      )
    );
    vi.spyOn(studioApi, "getCostSummary").mockResolvedValueOnce({
      cost_tracking_enabled: true,
      monthly_budget_usd: 50,
      current_month_estimated_usd: 0,
      current_month_actual_usd: 0,
      remaining_budget_usd: 50,
      budget_exceeded: false,
      require_approval_before_expensive_generation: true,
      by_provider: {},
      by_model: {},
    });
    vi.spyOn(studioApi, "getProvidersStatus").mockResolvedValueOnce({
      default_provider: "gemini",
      tasks: [],
      system_tools: [],
    });

    vi.spyOn(studioApi, "listSkills").mockResolvedValue([]);
    render(<DashboardClient />);

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        "Cloud MongoDB is unreachable."
      );
    });
  });
});
