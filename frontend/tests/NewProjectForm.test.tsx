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

  it("applies a template chosen from the gallery, including its defaults", async () => {
    vi.spyOn(studioApi, "listVideoTemplates").mockResolvedValueOnce([
      {
        id: "data-story",
        name: "Data Story",
        tagline: "Animated charts",
        description: "",
        category: "Data",
        engine: "hybrid",
        default_format: "YouTube 16:9",
        default_seconds: 90,
        style_skill_id: "builtin-style-data-story",
        shot_mix: "",
        motion_graphics_kinds: [],
        craft_skills: [],
        example_topics: [],
        accent: "#0ea5e9",
      },
    ]);
    const spy = vi
      .spyOn(studioApi, "createProject")
      .mockResolvedValueOnce({ id: "proj-9" } as Awaited<ReturnType<typeof studioApi.createProject>>);

    render(<NewProjectForm initialTemplateId="data-story" />);
    const card = await screen.findByRole("radio", { name: "Data Story" });
    expect(card).toHaveAttribute("aria-checked", "true");

    fireEvent.change(screen.getByLabelText(/topic/i), {
      target: { value: "How UPI took over payments" },
    });
    fireEvent.click(screen.getByRole("button", { name: /create project/i }));
    await waitFor(() =>
      expect(spy).toHaveBeenCalledWith(
        expect.objectContaining({
          template_id: "data-story",
          output_format: "YouTube 16:9",
          target_duration_seconds: 90,
        })
      )
    );
    spy.mockRestore();
  });
});
