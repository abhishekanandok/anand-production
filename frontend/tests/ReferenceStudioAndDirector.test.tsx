import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { AIDirectorClient } from "@/components/AIDirectorClient";
import { QualityEvaluationCard } from "@/components/QualityEvaluationCard";
import { studioApi } from "@/lib/api";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
}));

describe("AI Director, Quality Eval and creator feedback", () => {
  it("generates AI Director Plan and runs Quality Evaluation card", async () => {
    vi.spyOn(studioApi, "listSkills").mockResolvedValueOnce([]);
    const planSpy = vi.spyOn(studioApi, "generateDirectorPlan").mockResolvedValueOnce({
      id: "dp-1",
      project_id: "proj-1",
      topic: "Swaasta Healthcare AI",
      target_audience: "Founders",
      status: "awaiting_approval",
      selected_skills: [{ id: "sk-1", name: "Teal Glass Hook", version: 1 }],
      creative_direction: "Unified glassmorphic healthcare commercial.",
      target_audience_profile: "Founders",
      hook_strategy: "Contrast friction vs clarity",
      visual_language: "Teal frosted cards",
      audio_and_music_direction: "Dual voices over modern synth",
      script_title: "Swaasta Launch Film",
      script_hook: "Why is healthcare still fragmented?",
      script_sections: [],
      scenes: [
        {
          order_index: 1,
          section_id: "hook",
          title: "Opening Hook",
          narration_excerpt: "Why is healthcare still fragmented?",
          production_engine: "remotion",
          visual_prompt: "Kinetic glass typography",
          camera_movement: "push_in",
          transition_to_next: "crossfade",
          duration_seconds: 6,
          applied_skill_names: ["Teal Glass Hook"],
          style_notes: "",
        },
      ],
      regeneration_attempts: 0,
      created_at: "2026-12-03T00:00:00Z",
      updated_at: "2026-12-03T00:00:00Z",
    });

    render(<AIDirectorClient />);
    fireEvent.change(screen.getByLabelText("Director Topic"), {
      target: { value: "Swaasta Healthcare AI" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: /Generate Creative Direction & Plan/i })
    );

    expect(await screen.findByText("Swaasta Launch Film")).toBeInTheDocument();
    expect(planSpy).toHaveBeenCalled();

    vi.spyOn(studioApi, "listProjectQualityEvaluations").mockResolvedValueOnce([]);
    const evalSpy = vi.spyOn(studioApi, "evaluateProjectQuality").mockResolvedValueOnce({
      id: "qe-1",
      project_id: "proj-1",
      export_id: "exp-1",
      director_plan_id: "dp-1",
      overall_score: 0.92,
      visual_consistency_score: 0.93,
      character_consistency_score: 0.9,
      continuity_score: 0.91,
      narration_sync_score: 0.94,
      pacing_score: 0.9,
      technical_checks: [],
      black_frame_segments: [],
      flagged_scenes: [],
      skill_improvement_notes: [],
      summary: "Strong visual cohesion.",
      passed: true,
      regeneration_attempts: 0,
      max_regeneration_attempts: 3,
      feedback_applied_skill_versions: [],
      created_at: "2026-12-03T00:00:00Z",
    });

    render(<QualityEvaluationCard projectId="proj-1" />);
    fireEvent.click(screen.getByRole("button", { name: /Run Quality Evaluation/i }));
    expect(await screen.findByText(/Strong visual cohesion/i)).toBeInTheDocument();
    expect(evalSpy).toHaveBeenCalledWith("proj-1");
  });

  it("sends creator feedback as studio memory", async () => {
    const { CreativeFeedbackCard } = await import("@/components/CreativeFeedbackCard");
    const fbSpy = vi.spyOn(studioApi, "submitCreativeFeedback").mockResolvedValueOnce({
      project_id: "p-1",
      stored_lessons: [
        {
          id: "l-2",
          text: "Creator asked: faster hook",
          source: "creator_feedback",
          category: "creator_improve",
          project_id: "p-1",
          skill_ids: ["sk-1"],
          score: 0.8,
          pinned: false,
          created_at: "2026-12-03T00:00:00Z",
        },
      ],
      updated_skill_ids: ["sk-1"],
    });
    render(<CreativeFeedbackCard projectId="p-1" />);
    fireEvent.click(screen.getByRole("radio", { name: "4 stars" }));
    fireEvent.change(screen.getByLabelText("What to improve"), {
      target: { value: "faster hook" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Save feedback/i }));
    await waitFor(() =>
      expect(fbSpy).toHaveBeenCalledWith("p-1", {
        rating: 4,
        what_worked: "",
        what_to_improve: "faster hook",
      })
    );
    expect(await screen.findByText(/Learned 1 lesson\(s\) and updated 1 style/)).toBeInTheDocument();
  });
});
