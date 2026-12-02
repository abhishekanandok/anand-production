import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { AudioDialoguePanel } from "@/components/AudioDialoguePanel";
import { ScriptPanel } from "@/components/ScriptPanel";
import { studioApi } from "@/lib/api";

describe("Phase 2 Voice Word Alignment & Script Outline", () => {
  it("runs Whisper word alignment and displays word timestamp chips", async () => {
    const baseDialogue = {
      id: "dlg-1",
      project_id: "p-1",
      script_id: "sc-1",
      section_id: "intro",
      order_index: 0,
      speaker_id: "ch-1",
      speaker_name: "Narrator",
      speaker_key: "narrator",
      text: "Imagine discovering light.",
      emotion: "neutral",
      pause_after_ms: 350,
      delivery_notes: "",
      voice_id: "onyx",
      voice_provider: "openai_tts",
      voice_model: "tts-1",
      audio_file_path: "storage/projects/p-1/audio/dlg-1.mp3",
      audio_url: "/api/v1/audio/files/p-1/dlg-1.mp3",
      duration_seconds: 2.1,
      word_timings: [],
      alignment_provider: null,
      audio_status: "completed",
      last_error: null,
      cost_usd: 0.01,
      created_at: "2026-12-02T19:00:00Z",
      updated_at: "2026-12-02T19:00:00Z",
    };

    vi.spyOn(studioApi, "listDialogues")
      .mockResolvedValueOnce({ items: [baseDialogue], total: 1 })
      .mockResolvedValueOnce({
        items: [
          {
            ...baseDialogue,
            alignment_provider: "whisper",
            word_timings: [
              { word: "Imagine", start: 0.1, end: 0.65 },
              { word: "discovering", start: 0.68, end: 1.4 },
            ],
          },
        ],
        total: 1,
      });
    vi.spyOn(studioApi, "listProjectCharacters").mockResolvedValue({
      items: [],
      total: 0,
    });

    const alignSpy = vi.spyOn(studioApi, "alignProjectAudio").mockResolvedValueOnce({
      project_id: "p-1",
      total_duration_seconds: 2.1,
      alignment_provider: "whisper",
      segments: [
        {
          id: "segment-001",
          dialogue_id: "dlg-1",
          speaker_id: "ch-1",
          speaker_key: "narrator",
          speaker_name: "Narrator",
          text: "Imagine discovering light.",
          audio_file: "storage/projects/p-1/audio/dlg-1.mp3",
          start: 0,
          end: 2.1,
          duration_seconds: 2.1,
          words: [
            { word: "Imagine", start: 0.1, end: 0.65 },
            { word: "discovering", start: 0.68, end: 1.4 },
          ],
          alignment_source: "whisper",
        },
      ],
    });

    render(<AudioDialoguePanel projectId="p-1" />);

    const alignBtn = await screen.findByRole("button", { name: /align words/i });
    fireEvent.click(alignBtn);

    await waitFor(() =>
      expect(alignSpy).toHaveBeenCalledWith("p-1", { overwrite_existing: false })
    );
    expect(await screen.findByText(/Imagine \(0\.10s\)/i)).toBeInTheDocument();
  });

  it("displays video premise, story outline, and music/sfx cues in ScriptPanel", async () => {
    vi.spyOn(studioApi, "getScript").mockResolvedValueOnce({
      id: "scr-1",
      project_id: "p-1",
      research_id: "res-1",
      language: "Hinglish",
      hinglish_script_style: "roman",
      title: "Dark Matter Story",
      video_premise: "Invisible mass bends starlight across galaxies.",
      hook: "Universe ka 85% hissa dikhta hi nahi!",
      story_outline: ["Hook", "Observation", "Mystery"],
      sections: [
        {
          section_id: "intro",
          title: "Opening",
          purpose: "Hook",
          narration_text: "Aaj hum invisible universe ki baat karenge.",
          curiosity_moment: "",
          estimated_duration_seconds: 30,
        },
      ],
      music_cues: ["Deep cosmic synth"],
      sfx_cues: ["Sub bass whoosh"],
      full_text: "Aaj hum invisible universe ki baat karenge.",
      word_count: 8,
      estimated_duration_seconds: 30,
      target_duration_seconds: 180,
      duration_fit_note: "On target",
      current_version: 1,
      status: "draft",
      approved_at: null,
      provider: "openai",
      model: "gpt-4o-mini",
      fallback_used: false,
      original_provider: null,
      original_model: null,
      original_error: null,
      estimated_cost_usd: 0.01,
      created_at: "2026-12-02T19:00:00Z",
      updated_at: "2026-12-02T19:00:00Z",
    });
    vi.spyOn(studioApi, "listScriptVersions").mockResolvedValueOnce({
      items: [],
      total: 0,
    });

    render(<ScriptPanel projectId="p-1" language="Hinglish" />);

    expect(
      await screen.findByText(/Invisible mass bends starlight/i)
    ).toBeInTheDocument();
    expect(screen.getByText(/Hook -> Observation -> Mystery/i)).toBeInTheDocument();
  });
});
