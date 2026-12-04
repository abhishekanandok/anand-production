import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { VideoEditorWorkspace } from "@/components/VideoEditorWorkspace";
import { studioApi } from "@/lib/api";

describe("VideoEditorWorkspace", () => {
  it("renders Live Video Monitor, Scene Inspector, and Multi-Track V1/A1/T1 Timeline", async () => {
    vi.spyOn(studioApi, "getStoryboard").mockResolvedValueOnce({
      id: "sb-1",
      project_id: "proj-editor-1",
      script_id: "scr-1",
      status: "approved",
      total_duration_seconds: 9,
      approved_at: "2026-12-03T10:00:00Z",
      provider: "gemini",
      model: "gemini-3.8-flash",
      fallback_used: false,
      original_provider: null,
      original_model: null,
      original_error: null,
      estimated_cost_usd: 0.01,
      validation_warnings: [],
      created_at: "2026-12-03T10:00:00Z",
      updated_at: "2026-12-03T10:00:00Z",
      scenes: [
        {
          id: "sc-1",
          project_id: "proj-editor-1",
          storyboard_id: "sb-1",
          order_index: 1,
          title: "3D Host Hook",
          duration_seconds: 5,
          section_id: "sec-1",
          dialogue_ids: ["dlg-1"],
          characters: ["Host Maya"],
          visual_type: "character_animation",
          visual_description: "Stylized 3D host speaks to camera in coral-lit studio",
          visual_prompt: "3D host speaking",
          character_reference: "Navy blazer, warm rim light",
          camera_movement: "Slow push-in",
          animation_type: "character_stage",
          lighting: "Studio key + coral rim",
          environment: "Dark holographic studio",
          background_music: "Synth pulse",
          sound_effects: [],
          transition: "crossfade",
          aspect_ratio: "16:9",
          is_locked: false,
          production_decision_reason: "Direct speaking hook",
          blender_template: "character_stage",
          created_at: "2026-12-03T10:00:00Z",
          updated_at: "2026-12-03T10:00:00Z",
        },
        {
          id: "sc-2",
          project_id: "proj-editor-1",
          storyboard_id: "sb-1",
          order_index: 2,
          title: "Orbital Timeline",
          duration_seconds: 4,
          section_id: "sec-2",
          dialogue_ids: [],
          characters: [],
          visual_type: "timeline_animation",
          visual_description: "Animated milestone timeline",
          visual_prompt: "Timeline motion graphic",
          character_reference: "",
          camera_movement: "Pan",
          animation_type: "remotion",
          lighting: "Clean editorial",
          environment: "Infographic",
          background_music: "Synth pulse",
          sound_effects: [],
          transition: "crossfade",
          aspect_ratio: "16:9",
          is_locked: false,
          production_decision_reason: "Chronological clarity",
          blender_template: null,
          created_at: "2026-12-03T10:00:00Z",
          updated_at: "2026-12-03T10:00:00Z",
        },
      ],
    });
    vi.spyOn(studioApi, "listDialogues").mockResolvedValueOnce({
      total: 1,
      items: [
        {
          id: "dlg-1",
          project_id: "proj-editor-1",
          script_id: "scr-1",
          section_id: "sec-1",
          order_index: 1,
          speaker_id: "char-1",
          speaker_name: "Host Maya",
          speaker_key: "host_maya",
          text: "Earth's day is quietly getting longer every century!",
          emotion: "curious",
          pause_after_ms: 200,
          delivery_notes: "",
          voice_id: "Aoede",
          voice_provider: "gemini",
          voice_model: "gemini-3.8-flash-tts",
          audio_file_path: "audio/d1.wav",
          audio_url: "/api/v1/audio/files/proj-editor-1/d1.wav",
          duration_seconds: 5,
          word_timings: [{ word: "Earth's", start: 0.0, end: 0.4 }],
          alignment_provider: "gemini",
          audio_status: "completed",
          last_error: null,
          cost_usd: 0.01,
          created_at: "2026-12-03T10:00:00Z",
          updated_at: "2026-12-03T10:00:00Z",
        },
      ],
    });
    vi.spyOn(studioApi, "listProjectAssets").mockResolvedValueOnce({
      total: 0,
      items: [],
    });
    vi.spyOn(studioApi, "listProjectRenders").mockResolvedValueOnce({
      jobs: [],
      exports: [],
    });

    render(
      <VideoEditorWorkspace
        autopilot={null}
        project={{
          id: "proj-editor-1",
          title: "Earth Rotation",
          topic: "Why Earth is slowing down",
          category: "Science",
          language: "English",
          target_duration_seconds: 120,
          content_style: "Animated storytelling",
          visual_style: "3D character speaking animation + studio lighting",
          narration_preference: "Multiple speakers",
          output_format: "YouTube 16:9",
          humor_level: "Moderate",
          meme_usage_enabled: false,
          current_stage: "assets",
          status: "running",
          estimated_cost_usd: 0.1,
          actual_cost_usd: 0.05,
          completed_tasks: 0,
          pending_tasks: 0,
          created_at: "2026-12-03T10:00:00Z",
          updated_at: "2026-12-03T10:00:00Z",
          storage_dir: "storage/projects/proj-editor-1",
          jobs: [],
          assets: [],
          cost_records: [],
        }}
      />
    );

    expect(await screen.findByText(/Live Multi-Track Timeline/i)).toBeInTheDocument();
    expect((await screen.findAllByText(/#1 3D Host Hook/i)).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/V1 Video/i)).toBeInTheDocument();
    expect(screen.getByText(/A1 Voice/i)).toBeInTheDocument();
    expect(screen.getByText(/T1 Text/i)).toBeInTheDocument();
    expect(screen.getByText(/Character Continuity/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /#2 Orbital Timeline/i }));
    expect(screen.getByText(/Scene #2: Orbital Timeline/i)).toBeInTheDocument();
  });
});
