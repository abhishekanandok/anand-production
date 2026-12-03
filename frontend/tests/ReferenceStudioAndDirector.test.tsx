import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { AIDirectorClient } from "@/components/AIDirectorClient";
import { QualityEvaluationCard } from "@/components/QualityEvaluationCard";
import { ReferenceStudioClient } from "@/components/ReferenceStudioClient";
import { studioApi } from "@/lib/api";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
}));

describe("Reference Learning Studio, Skill Library, AI Director & Quality Eval", () => {
  it("renders references, scenes, 3-tier skill evidence, approval, and skill comparison", async () => {
    vi.spyOn(studioApi, "listReferenceCollections").mockResolvedValueOnce([
      {
        id: "col-1",
        name: "Launches",
        description: "",
        reference_count: 1,
        created_at: "2026-12-03T00:00:00Z",
        updated_at: "2026-12-03T00:00:00Z",
      },
    ]);
    vi.spyOn(studioApi, "listReferences").mockResolvedValueOnce({
      total: 1,
      items: [
        {
          id: "ref-1",
          name: "Tech Commercial Benchmark",
          description: "Teal glass commercial",
          collection_id: "col-1",
          source_type: "upload",
          source_url: null,
          source_filename: "spot.mp4",
          status: "analyzed",
          progress_pct: 100,
          current_step: "analyzed",
          detail: "Completed multimodal analysis",
          technical_metadata: {
            duration_seconds: 12.5,
            width: 1920,
            height: 1080,
            fps: 30,
            video_codec: "h264",
            audio_codec: "aac",
            has_audio: true,
            bitrate_kbps: 2400,
            file_size_bytes: 1024000,
          },
          transcript_text: "Meet the new wave.",
          scene_count: 1,
          keyframe_count: 2,
          analysis_artifact_path: "storage/references/ref-1/analysis.json",
          error_message: null,
          recent_logs: [],
          created_at: "2026-12-03T00:00:00Z",
          updated_at: "2026-12-03T00:00:00Z",
        },
      ],
    });
    vi.spyOn(studioApi, "listReferenceScenes").mockResolvedValueOnce({
      reference_id: "ref-1",
      total: 1,
      items: [
        {
          id: "sc-1",
          reference_id: "ref-1",
          scene_index: 1,
          start_seconds: 0,
          end_seconds: 4.5,
          duration_seconds: 4.5,
          motion_score: 0.7,
          needs_temporal_analysis: true,
          keyframe_path: "frames/sc1.jpg",
          keyframe_url: "/api/v1/references/ref-1/files/frames/sc1.jpg",
          sampled_frame_paths: [],
          sampled_frame_urls: [],
          clip_path: null,
          clip_url: null,
          transcript_excerpt: "Meet the new wave.",
          analysis: {
            camera_angle: "Eye-level",
            camera_movement: "push_in",
            lighting: "Soft teal rim lighting",
            editing_rhythm: "Fast 2s beat cut",
            color_palette: ["#087F7F", "#FFD21F"],
          },
        },
      ],
    });
    vi.spyOn(studioApi, "listSkills").mockResolvedValueOnce([
      {
        id: "sk-1",
        skill_id: "sk-1",
        version: 1,
        name: "Teal Glass Hook",
        description: "Frosted glass UI opening hook",
        visual_style: "Glassmorphism",
        camera_language: "Push-in medium",
        composition_rules: [],
        lighting_rules: [],
        animation_techniques: [],
        motion_graphics_techniques: [],
        transition_rules: [],
        editing_rhythm: "Fast cuts",
        audio_design_principles: [],
        reusable_prompts: ["Frosted glass UI"],
        example_scenes: [],
        remotion_templates: ["kinetic_text"],
        blender_templates: [],
        observed_characteristics: ["Teal glow contrast"],
        inferred_techniques: ["Quick cut builds intrigue"],
        verified_methods: ["Remotion kinetic_text"],
        confidence: 0.9,
        validation_status: "draft",
        source_references: [{ reference_id: "ref-1", reference_name: "Tech Commercial Benchmark" }],
        feedback_notes: [],
        created_at: "2026-12-03T00:00:00Z",
        updated_at: "2026-12-03T00:00:00Z",
      },
    ]);
    const approveSpy = vi.spyOn(studioApi, "approveSkill").mockResolvedValueOnce({
      id: "sk-1",
      skill_id: "sk-1",
      version: 1,
      name: "Teal Glass Hook",
      description: "Frosted glass UI opening hook",
      visual_style: "Glassmorphism",
      camera_language: "Push-in medium",
      composition_rules: [],
      lighting_rules: [],
      animation_techniques: [],
      motion_graphics_techniques: [],
      transition_rules: [],
      editing_rhythm: "Fast cuts",
      audio_design_principles: [],
      reusable_prompts: ["Frosted glass UI"],
      example_scenes: [],
      remotion_templates: ["kinetic_text"],
      blender_templates: [],
      observed_characteristics: ["Teal glow contrast"],
      inferred_techniques: ["Quick cut builds intrigue"],
      verified_methods: ["Remotion kinetic_text"],
      confidence: 0.9,
      validation_status: "approved",
      source_references: [],
      feedback_notes: [],
      created_at: "2026-12-03T00:00:00Z",
      updated_at: "2026-12-03T00:00:00Z",
    });

    render(<ReferenceStudioClient />);

    expect(await screen.findByText("Tech Commercial Benchmark")).toBeInTheDocument();
    expect(await screen.findByText(/Teal Glass Hook/i)).toBeInTheDocument();
    expect(screen.getByText(/Teal glow contrast/i)).toBeInTheDocument();
    expect(screen.getByText(/Quick cut builds intrigue/i)).toBeInTheDocument();
    expect(screen.getByText(/Remotion kinetic_text/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /^Approve$/i }));
    await waitFor(() =>
      expect(approveSpy).toHaveBeenCalledWith("sk-1", { status: "approved" })
    );
  });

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
});
