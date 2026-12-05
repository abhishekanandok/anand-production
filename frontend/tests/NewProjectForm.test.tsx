import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { NewProjectForm } from "@/components/NewProjectForm";
import { studioApi } from "@/lib/api";
import type { VideoTemplate } from "@/types/studio";

const pushMock = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushMock }),
}));

const dataStory: VideoTemplate = {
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
};

type Created = Awaited<ReturnType<typeof studioApi.createProject>>;

afterEach(() => {
  vi.restoreAllMocks();
  pushMock.mockReset();
});

describe("NewProjectForm (3-step wizard)", () => {
  it("requires a title before moving on", async () => {
    const spy = vi.spyOn(studioApi, "createProject");
    render(<NewProjectForm />);

    fireEvent.click(screen.getByRole("button", { name: /continue/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/give the video a title/i);
    expect(screen.getByLabelText(/video title/i)).toBeInTheDocument();
    expect(spy).not.toHaveBeenCalled();
  });

  it("asks only for title, description, template and configuration, then creates and produces", async () => {
    vi.spyOn(studioApi, "listVideoTemplates").mockResolvedValue([dataStory]);
    const create = vi.spyOn(studioApi, "createProject").mockResolvedValueOnce({ id: "proj-123" } as Created);
    const start = vi
      .spyOn(studioApi, "startProjectAutopilot")
      .mockResolvedValueOnce({} as Awaited<ReturnType<typeof studioApi.startProjectAutopilot>>);

    render(<NewProjectForm />);
    // No legacy knobs.
    expect(screen.queryByLabelText(/max budget/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/humor/i)).not.toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/video title/i), {
      target: { value: "The Mystery of Black Holes" },
    });
    fireEvent.change(screen.getByLabelText(/description/i), {
      target: { value: "Explain event horizons for teens, end with a question." },
    });
    fireEvent.click(screen.getByRole("button", { name: /continue/i }));

    fireEvent.click(await screen.findByRole("radio", { name: "Data Story" }));
    fireEvent.click(screen.getByRole("button", { name: /continue/i }));

    // Template defaults are applied, and can be changed.
    expect(screen.getByRole("radio", { name: /YouTube 16:9/ })).toHaveAttribute("aria-checked", "true");
    fireEvent.click(screen.getByRole("radio", { name: "English" }));
    fireEvent.click(screen.getByRole("button", { name: /create & produce/i }));

    await waitFor(() =>
      expect(create).toHaveBeenCalledWith(
        expect.objectContaining({
          title: "The Mystery of Black Holes",
          topic: "The Mystery of Black Holes",
          additional_instructions: "Explain event horizons for teens, end with a question.",
          template_id: "data-story",
          output_format: "YouTube 16:9",
          target_duration_seconds: 90,
          language: "English",
          autonomous_mode: true,
        })
      )
    );
    await waitFor(() => expect(pushMock).toHaveBeenCalledWith("/projects/proj-123"));
    expect(start).toHaveBeenCalledWith("proj-123", { youtube_trend_strategy: true, override_budget: true });
  });

  it("applies a template passed in the URL and can create without starting", async () => {
    vi.spyOn(studioApi, "getVideoTemplate").mockResolvedValue(dataStory);
    vi.spyOn(studioApi, "listVideoTemplates").mockResolvedValue([dataStory]);
    const create = vi.spyOn(studioApi, "createProject").mockResolvedValueOnce({ id: "proj-9" } as Created);
    const start = vi.spyOn(studioApi, "startProjectAutopilot");

    render(<NewProjectForm initialTemplateId="data-story" />);
    fireEvent.change(screen.getByLabelText(/video title/i), {
      target: { value: "How UPI took over payments" },
    });
    fireEvent.click(screen.getByRole("button", { name: /continue/i }));
    expect(await screen.findByRole("radio", { name: "Data Story" })).toHaveAttribute("aria-checked", "true");
    fireEvent.click(screen.getByRole("button", { name: /continue/i }));
    fireEvent.click(screen.getByRole("checkbox", { name: /start production right away/i }));
    fireEvent.click(screen.getByRole("button", { name: /create video/i }));

    await waitFor(() =>
      expect(create).toHaveBeenCalledWith(
        expect.objectContaining({ template_id: "data-story", output_format: "YouTube 16:9", target_duration_seconds: 90 })
      )
    );
    await waitFor(() => expect(pushMock).toHaveBeenCalledWith("/projects/proj-9"));
    expect(start).not.toHaveBeenCalled();
  });

  it("attaches reference images and websites, defaulting to faceless narration", async () => {
    vi.spyOn(studioApi, "listVideoTemplates").mockResolvedValue([dataStory]);
    const create = vi.spyOn(studioApi, "createProject").mockResolvedValueOnce({ id: "proj-ref" } as Created);
    const upload = vi
      .spyOn(studioApi, "uploadReferenceImage")
      .mockResolvedValue({ id: "img-1" } as Awaited<ReturnType<typeof studioApi.uploadReferenceImage>>);
    vi.spyOn(studioApi, "startProjectAutopilot").mockResolvedValue(
      {} as Awaited<ReturnType<typeof studioApi.startProjectAutopilot>>
    );
    const createObjectURL = vi.fn(() => "blob:preview");
    Object.assign(URL, { createObjectURL, revokeObjectURL: vi.fn() });

    render(<NewProjectForm />);
    fireEvent.change(screen.getByLabelText(/video title/i), { target: { value: "Our cold bottle" } });

    // Website: bare domains are normalised; bad input is refused.
    fireEvent.change(screen.getByLabelText(/^Websites/i), { target: { value: "not a url" } });
    fireEvent.click(screen.getByRole("button", { name: "Add" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/website address/i);
    fireEvent.change(screen.getByLabelText(/^Websites/i), { target: { value: "mockbottle.com/product" } });
    fireEvent.click(screen.getByRole("button", { name: "Add" }));
    expect(screen.getByText("mockbottle.com/product")).toBeInTheDocument();

    // Images: PNG accepted, a PDF refused.
    const png = new File(["png"], "bottle.png", { type: "image/png" });
    const pdf = new File(["pdf"], "deck.pdf", { type: "application/pdf" });
    fireEvent.change(screen.getByLabelText("Reference images"), { target: { files: [png, pdf] } });
    expect(await screen.findByAltText("bottle.png")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent(/deck.pdf: use PNG, JPEG or WEBP/);

    fireEvent.click(screen.getByRole("button", { name: /continue/i }));
    await screen.findByRole("radio", { name: "Data Story" });
    fireEvent.click(screen.getByRole("button", { name: /continue/i }));
    expect(screen.getByRole("radio", { name: /Faceless narration/ })).toHaveAttribute("aria-checked", "true");
    fireEvent.click(screen.getByRole("button", { name: /create & produce/i }));

    await waitFor(() =>
      expect(create).toHaveBeenCalledWith(
        expect.objectContaining({
          faceless: true,
          reference_urls: ["https://mockbottle.com/product"],
        })
      )
    );
    await waitFor(() => expect(upload).toHaveBeenCalledWith("proj-ref", png));
    await waitFor(() => expect(pushMock).toHaveBeenCalledWith("/projects/proj-ref"));
  });
});
