import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ResearchPanel } from "@/components/ResearchPanel";
import { ScriptPanel } from "@/components/ScriptPanel";
import { ApiClientError, studioApi } from "@/lib/api";

describe("ResearchPanel", () => {
  it("generates research and displays verification badges and approve button", async () => {
    vi.spyOn(studioApi, "getResearch").mockRejectedValueOnce(
      new ApiClientError("Not found", 404, "NOT_FOUND")
    );
    const genSpy = vi.spyOn(studioApi, "generateResearch").mockResolvedValueOnce({
      id: "res-1",
      project_id: "p-1",
      overview: "Black hole research overview grounded in NASA sources.",
      important_facts: [
        {
          claim: "EHT captured M87* shadow in 2019.",
          verification_status: "verified",
          source_urls: ["https://www.nasa.gov/black-holes"],
        },
      ],
      timeline: [{ date_or_period: "2019", event: "First image released." }],
      key_people_and_orgs: [
        { name: "NASA", role: "Space Agency", significance: "Space research" },
      ],
      interesting_discoveries: ["LIGO gravitational waves"],
      supporting_evidence: ["Chirp signals"],
      potential_controversies: ["Information paradox"],
      important_caveats: ["No direct interior observation"],
      sources: [
        {
          title: "NASA Black Holes",
          url: "https://www.nasa.gov/black-holes",
          publisher: "NASA",
          snippet: "Overview",
        },
      ],
      rejected_source_urls: [],
      status: "draft",
      approved_at: null,
      provider: "gemini",
      model: "gemini-2.5-flash",
      fallback_used: false,
      original_provider: null,
      original_model: null,
      original_error: null,
      estimated_cost_usd: 0.0012,
      created_at: "2026-12-02T10:00:00Z",
      updated_at: "2026-12-02T10:00:00Z",
    });

    render(<ResearchPanel projectId="p-1" />);
    const genBtn = await screen.findByRole("button", { name: /generate research/i });
    fireEvent.click(genBtn);

    expect(
      await screen.findByText(/EHT captured M87\* shadow in 2019/i)
    ).toBeInTheDocument();
    expect(screen.getByText("Verified")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /approve research/i })
    ).toBeInTheDocument();
    genSpy.mockRestore();
  });
});

describe("ScriptPanel", () => {
  it("shows precondition error if research is not approved yet", async () => {
    vi.spyOn(studioApi, "getScript").mockRejectedValueOnce(
      new ApiClientError("Not found", 404, "NOT_FOUND")
    );
    vi.spyOn(studioApi, "listScriptVersions").mockResolvedValueOnce({
      items: [],
      total: 0,
    });
    vi.spyOn(studioApi, "generateScript").mockRejectedValueOnce(
      new ApiClientError(
        "Research must be reviewed and approved before generating a script.",
        409,
        "RESEARCH_NOT_APPROVED",
        "Approve research first."
      )
    );

    render(<ScriptPanel projectId="p-1" language="Hinglish" />);
    const btn = await screen.findByRole("button", { name: /generate script/i });
    fireEvent.click(btn);

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        "Research must be reviewed and approved before generating a script."
      );
    });
  });

  it("transforms a single section without altering other sections", async () => {
    const initialDoc = {
      id: "sc-1",
      project_id: "p-1",
      research_id: "res-1",
      language: "Hinglish",
      hinglish_script_style: "roman" as const,
      title: "Black Holes",
      hook: "Imagine karo...",
      sections: [
        {
          section_id: "hook",
          title: "Opening Hook",
          purpose: "Hook",
          narration_text: "Hook stays untouched.",
          curiosity_moment: "Why?",
          estimated_duration_seconds: 30,
        },
        {
          section_id: "body",
          title: "Main Story",
          purpose: "Explain",
          narration_text: "Original body.",
          curiosity_moment: "How?",
          estimated_duration_seconds: 60,
        },
      ],
      full_text: "Hook stays untouched.\n\nOriginal body.",
      word_count: 5,
      estimated_duration_seconds: 3,
      target_duration_seconds: 180,
      duration_fit_note: "Shorter than target",
      current_version: 1,
      status: "draft",
      approved_at: null,
      provider: "openai",
      model: "gpt-4o-mini",
      fallback_used: false,
      original_provider: null,
      original_model: null,
      original_error: null,
      estimated_cost_usd: 0.002,
      created_at: "2026-12-02T10:00:00Z",
      updated_at: "2026-12-02T10:00:00Z",
    };

    vi.spyOn(studioApi, "getScript").mockResolvedValueOnce(initialDoc);
    vi.spyOn(studioApi, "listScriptVersions").mockResolvedValue({
      items: [],
      total: 0,
    });
    vi.spyOn(studioApi, "transformScriptSection").mockResolvedValueOnce({
      ...initialDoc,
      current_version: 2,
      sections: [
        initialDoc.sections[0],
        {
          ...initialDoc.sections[1],
          narration_text: "Expanded body narration.",
        },
      ],
    });

    render(<ScriptPanel projectId="p-1" language="Hinglish" />);
    expect(await screen.findByDisplayValue("Original body.")).toBeInTheDocument();

    const expandButtons = screen.getAllByRole("button", { name: /expand/i });
    fireEvent.click(expandButtons[1]);

    expect(
      await screen.findByDisplayValue("Expanded body narration.")
    ).toBeInTheDocument();
    expect(screen.getByDisplayValue("Hook stays untouched.")).toBeInTheDocument();
  });
});
