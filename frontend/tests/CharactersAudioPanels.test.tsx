import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { AudioDialoguePanel } from "@/components/AudioDialoguePanel";
import { CharactersPanel } from "@/components/CharactersPanel";
import { studioApi } from "@/lib/api";

describe("CharactersPanel", () => {
  it("lists characters and creates a new character with assigned voice", async () => {
    vi.spyOn(studioApi, "listProjectCharacters").mockResolvedValueOnce({
      items: [],
      total: 0,
    });
    vi.spyOn(studioApi, "listReusableCharacters").mockResolvedValueOnce({
      items: [],
      total: 0,
    });
    vi.spyOn(studioApi, "listVoices").mockResolvedValueOnce({
      provider: "elevenlabs",
      api_key_configured: false,
      voices: [
        {
          voice_id: "v-1",
          name: "George",
          provider: "elevenlabs",
          gender: "male",
          languages: ["Hinglish", "English"],
          supports_emotion: true,
          supports_speed: true,
          supports_pitch: false,
          sample_description: "Narrator",
        },
      ],
    });
    const createSpy = vi.spyOn(studioApi, "createProjectCharacter").mockResolvedValueOnce({
      id: "char-1",
      project_id: "p-1",
      speaker_key: "narrator",
      name: "Aarav",
      role: "Male narrator",
      description: "",
      gender_presentation: "male",
      age_range: "Adult",
      personality: "",
      language: "Hinglish",
      voice_id: "v-1",
      voice_provider: "elevenlabs",
      voice_model: null,
      voice_settings: {
        speed: 1,
        pitch: 0,
        stability: 0.5,
        similarity_boost: 0.75,
        style: 0,
      },
      visual_reference: "",
      consistency_instructions: "",
      is_reusable: true,
      created_at: "2026-12-02T10:00:00Z",
      updated_at: "2026-12-02T10:00:00Z",
    });

    render(<CharactersPanel projectId="p-1" language="Hinglish" />);

    fireEvent.change(
      await screen.findByPlaceholderText(/character name/i),
      { target: { value: "Aarav" } }
    );
    fireEvent.click(screen.getByRole("button", { name: /add character/i }));

    expect(await screen.findByText("Aarav")).toBeInTheDocument();
    expect(createSpy).toHaveBeenCalledTimes(1);
  });
});

describe("AudioDialoguePanel", () => {
  it("converts script to multi-speaker dialogues and triggers single audio generation", async () => {
    vi.spyOn(studioApi, "listDialogues").mockResolvedValueOnce({
      items: [],
      total: 0,
    });
    vi.spyOn(studioApi, "listProjectCharacters").mockResolvedValue({
      items: [],
      total: 0,
    });
    const dialogue = {
      id: "d-1",
      project_id: "p-1",
      script_id: "sc-1",
      section_id: "hook",
      order_index: 0,
      speaker_id: "c-1",
      speaker_name: "Dr. Meera",
      speaker_key: "scientist_female",
      text: "Black hole ke andar kya hota hai?",
      emotion: "curious",
      pause_after_ms: 350,
      delivery_notes: "",
      voice_id: "mock_scientist_female",
      voice_provider: "mock",
      voice_model: "mock-voice-v1",
      audio_file_path: null,
      audio_url: null,
      duration_seconds: null,
      audio_status: "pending",
      last_error: null,
      cost_usd: 0,
      created_at: "2026-12-02T10:00:00Z",
      updated_at: "2026-12-02T10:00:00Z",
    };

    vi.spyOn(studioApi, "convertScriptToDialogues").mockResolvedValueOnce({
      items: [dialogue],
      total: 1,
    });
    const genSpy = vi.spyOn(studioApi, "generateDialogueAudio").mockResolvedValueOnce({
      ...dialogue,
      audio_status: "completed",
      audio_url: "/api/v1/audio/files/p-1/d-1.wav",
      duration_seconds: 2.1,
    });

    render(<AudioDialoguePanel projectId="p-1" />);
    const convBtn = await screen.findByRole("button", {
      name: /convert script to dialogues/i,
    });
    fireEvent.click(convBtn);

    expect(await screen.findByText("Dr. Meera")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /generate audio/i }));
    await waitFor(() => {
      expect(genSpy).toHaveBeenCalledWith("d-1");
      expect(screen.getByText("2.1s")).toBeInTheDocument();
    });
  });
});
