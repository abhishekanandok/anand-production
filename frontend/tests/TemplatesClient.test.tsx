import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { TemplatesClient } from "@/components/TemplatesClient";
import { studioApi } from "@/lib/api";
import type { VideoTemplate } from "@/types/studio";

const TEMPLATES: VideoTemplate[] = [
  {
    id: "data-story",
    name: "Data Story",
    tagline: "Animated charts and big numbers.",
    description: "Data-journalism format.",
    category: "Data",
    engine: "hybrid",
    default_format: "YouTube 16:9",
    default_seconds: 60,
    style_skill_id: "builtin-style-data-story",
    shot_mix: "About 70% code-animated charts.",
    motion_graphics_kinds: ["bar chart race", "big number counter"],
    craft_skills: [{ id: "data-animation-skills/chart-animation", name: "chart-animation", description: "" }],
    example_topics: ["How UPI took over payments"],
    accent: "#0ea5e9",
  },
  {
    id: "talking-cartoon-story",
    name: "Talking Cartoon Story",
    tagline: "3D cartoon characters talk on camera.",
    description: "Pixar-style characters.",
    category: "Story",
    engine: "ai_video",
    default_format: "Shorts 9:16",
    default_seconds: 45,
    style_skill_id: "builtin-style-talking-cartoon",
    shot_mix: "Every shot is an animated clip.",
    motion_graphics_kinds: [],
    craft_skills: [],
    example_topics: [],
    accent: "#f59e0b",
  },
];

describe("TemplatesClient", () => {
  it("lists production templates with engine, skills and a use link", async () => {
    vi.spyOn(studioApi, "listVideoTemplates").mockResolvedValueOnce(TEMPLATES);
    vi.spyOn(studioApi, "listLearnings").mockResolvedValueOnce([]);
    render(<TemplatesClient />);

    expect(await screen.findByText("Data Story")).toBeInTheDocument();
    expect(screen.getByText("AI animation + motion graphics")).toBeInTheDocument();
    expect(screen.getByText("chart-animation")).toBeInTheDocument();
    expect(screen.getByText(/bar chart race/)).toBeInTheDocument();
    const links = screen.getAllByRole("link", { name: /Use this template/i });
    expect(links[0]).toHaveAttribute("href", "/projects/new?template=data-story");
    expect(screen.getByRole("region", { name: "Studio Memory" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Story" }));
    expect(screen.queryByText("Data Story")).not.toBeInTheDocument();
    expect(screen.getByText("Talking Cartoon Story")).toBeInTheDocument();
  });
});
