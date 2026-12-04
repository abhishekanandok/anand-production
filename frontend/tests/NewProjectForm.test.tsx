import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { NewProjectForm } from "@/components/NewProjectForm";
import { studioApi } from "@/lib/api";

const pushMock = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushMock }),
}));

describe("NewProjectForm", () => {
  it("validates empty topic before calling API", async () => {
    const spy = vi.spyOn(studioApi, "createProject");
    render(<NewProjectForm />);

    fireEvent.click(screen.getByRole("button", { name: /create project/i }));

    expect(
      await screen.findByText(/please enter a video topic/i)
    ).toBeInTheDocument();
    expect(spy).not.toHaveBeenCalled();
    spy.mockRestore();
  });

  it("submits valid project and navigates to workspace", async () => {
    const spy = vi.spyOn(studioApi, "createProject").mockResolvedValueOnce({
      id: "proj-123",
      title: "The Mystery of Black Holes",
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
      storage_dir: "storage/projects/proj-123",
      jobs: [],
      assets: [],
      cost_records: [],
    });

    render(<NewProjectForm />);
    fireEvent.change(screen.getByLabelText(/topic/i), {
      target: { value: "The Mystery of Black Holes" },
    });
    fireEvent.click(screen.getByRole("button", { name: /create project/i }));

    await waitFor(() => {
      expect(spy).toHaveBeenCalledTimes(1);
      expect(pushMock).toHaveBeenCalledWith("/projects/proj-123");
    });
    spy.mockRestore();
  });

  it("applies a style chosen in Style Studio to the new project", async () => {
    vi.spyOn(studioApi, "listSkills").mockResolvedValueOnce([
      {
        id: "style-1",
        skill_id: "style-1",
        version: 3,
        name: "Cinematic Object Documentary",
        description: "Warm photoreal object storytelling",
        visual_style: "",
        camera_language: "",
        composition_rules: [],
        lighting_rules: [],
        animation_techniques: [],
        motion_graphics_techniques: [],
        transition_rules: [],
        editing_rhythm: "",
        audio_design_principles: [],
        reusable_prompts: [],
        example_scenes: [],
        remotion_templates: [],
        blender_templates: [],
        observed_characteristics: [],
        inferred_techniques: [],
        verified_methods: [],
        skill_kind: "master_style",
        learned_lessons: ["Hook in the first second"],
        confidence: 0.9,
        validation_status: "approved",
        source_references: [],
        feedback_notes: [],
        created_at: "2026-12-02T09:00:00Z",
        updated_at: "2026-12-02T09:00:00Z",
      },
    ]);
    const spy = vi
      .spyOn(studioApi, "createProject")
      .mockResolvedValueOnce({ id: "proj-9" } as Awaited<ReturnType<typeof studioApi.createProject>>);

    render(<NewProjectForm initialStyleSkillId="style-1" />);
    const styleBtn = await screen.findByRole("button", { name: /Cinematic Object Documentary/i });
    expect(styleBtn).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText(/1 lessons learned/i)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/topic/i), {
      target: { value: "The woman who invented the compiler" },
    });
    fireEvent.click(screen.getByRole("button", { name: /create project/i }));
    await waitFor(() =>
      expect(spy).toHaveBeenCalledWith(
        expect.objectContaining({ style_skill_ids: ["style-1"] })
      )
    );
    spy.mockRestore();
  });
});
