export type ProjectCategory =
  | "Mystery"
  | "Science"
  | "Technology"
  | "History"
  | "Interesting Stories"
  | "Real-life Stories"
  | "Other";

export type ProjectLanguage = "Hinglish" | "Hindi" | "English" | "Bhojpuri";

export type ContentStyle =
  | "Documentary"
  | "Cinematic storytelling"
  | "Educational explanation"
  | "Mystery narration"
  | "Animated storytelling"
  | "Comedy and entertainment";

export type NarrationPreference = "Male" | "Female" | "Multiple speakers";

export type OutputFormat =
  | "YouTube 16:9"
  | "Shorts 9:16"
  | "Reels 9:16"
  | "Square 1:1";

export type VideoFocus =
  | "auto"
  | "character_speaking"
  | "documentary"
  | "storytelling";

export const VIDEO_FOCUS_OPTIONS: {
  id: VideoFocus;
  label: string;
  tagline: string;
}[] = [
  {
    id: "auto",
    label: "Auto (Best Way)",
    tagline: "AI picks the ideal animation, cast & pacing for your topic",
  },
  {
    id: "character_speaking",
    label: "3D Character Speaking",
    tagline: "Animated 3D host talking directly in the video with gestures",
  },
  {
    id: "documentary",
    label: "Documentary",
    tagline: "Fact-researched story with 3D reconstructions & motion graphics",
  },
  {
    id: "storytelling",
    label: "Storytelling",
    tagline: "Continuous narrative scenes with recurring character continuity",
  },
];

export type ProductionMode =
  | "documentary"
  | "motion_graphics"
  | "cinematic_ai"
  | "audio_to_video";

export const PRODUCTION_MODES: {
  id: ProductionMode;
  label: string;
  description: string;
}[] = [
  {
    id: "documentary",
    label: "AI Documentary Studio",
    description: "Research, script, multi-speaker voice, motion graphics & cinematic scenes.",
  },
  {
    id: "motion_graphics",
    label: "Motion Graphics Studio",
    description: "Script, voice alignment & deterministic Remotion explainer visuals.",
  },
  {
    id: "cinematic_ai",
    label: "Cinematic AI Video Studio",
    description: "Character & scene references, shot planning & AI cinematic footage.",
  },
  {
    id: "audio_to_video",
    label: "Audio-to-Video Studio",
    description: "Upload voice/audio, align word beats & build synced scenes.",
  },
];

export type ProductionStage =
  | "research"
  | "script"
  | "characters"
  | "storyboard"
  | "assets"
  | "audio"
  | "timeline"
  | "render"
  | "shorts"
  | "metadata"
  | "completed";

export type GenerationStatus =
  | "draft"
  | "pending"
  | "running"
  | "waiting_for_approval"
  | "completed"
  | "failed"
  | "cancelled";

export interface ProjectSummary {
  id: string;
  title: string;
  topic: string;
  production_mode?: ProductionMode;
  category: ProjectCategory;
  language: ProjectLanguage;
  target_duration_seconds: number;
  content_style: ContentStyle;
  visual_style: string;
  narration_preference: NarrationPreference;
  output_format: OutputFormat;
  humor_level: string;
  meme_usage_enabled: boolean;
  autonomous_mode?: boolean;
  target_audience?: string;
  tone?: string;
  additional_instructions?: string;
  style_skill_ids?: string[];
  template_id?: string | null;
  /** Poster image: the generated thumbnail, else the first keyframe. */
  cover_url?: string | null;
  /** Faceless = voice-over narration, nobody talks on screen (no lip-sync). */
  faceless?: boolean;
  reference_urls?: string[];
  context_brief?: string;
  /** Pause after the shot plan for human approval (null = studio default). */
  review_storyboard?: boolean | null;
  review_notes?: string[];
  voice_clone_id?: string | null;
  /** Live internet knowledge: auto = only when the brief is about current events. */
  live_web?: LiveWebMode;
  max_budget_usd?: number | null;
  current_stage: ProductionStage;
  status: GenerationStatus;
  estimated_cost_usd: number;
  actual_cost_usd: number;
  completed_tasks: number;
  pending_tasks: number;
  created_at: string;
  updated_at: string;
}

export interface GenerationJob {
  id: string;
  project_id: string;
  scene_id: string | null;
  job_type: string;
  status: GenerationStatus;
  progress: number;
  provider: string;
  model: string;
  retry_count: number;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface AssetItem {
  id: string;
  project_id: string;
  scene_id: string | null;
  asset_type: string;
  provider: string;
  model: string;
  prompt: string | null;
  output_path: string;
  status: string;
  approval_status: string;
  cost_usd: number;
  created_at: string;
  updated_at: string;
}

export interface CostRecord {
  id: string;
  project_id: string;
  job_id: string | null;
  provider: string;
  model: string;
  task_type: string;
  input_units: number;
  output_units: number;
  estimated_cost_usd: number;
  actual_cost_usd: number | null;
  created_at: string;
}

export interface ProjectDetail extends ProjectSummary {
  storage_dir: string;
  jobs: GenerationJob[];
  assets: AssetItem[];
  cost_records: CostRecord[];
}

export interface ProjectCreatePayload {
  topic: string;
  title?: string;
  video_focus?: VideoFocus;
  production_mode?: ProductionMode;
  category?: ProjectCategory;
  language?: ProjectLanguage;
  target_duration_seconds?: number;
  content_style?: ContentStyle;
  visual_style?: string;
  narration_preference?: NarrationPreference;
  output_format?: OutputFormat;
  humor_level?: string;
  meme_usage_enabled?: boolean;
  autonomous_mode?: boolean;
  target_audience?: string;
  tone?: string;
  additional_instructions?: string;
  style_skill_ids?: string[];
  template_id?: string;
  max_budget_usd?: number | null;
  idempotency_key?: string;
  faceless?: boolean;
  reference_urls?: string[];
  review_storyboard?: boolean;
  voice_clone_id?: string;
  live_web?: LiveWebMode;
}

export interface StoryboardReviewPayload {
  action: "approve" | "revise";
  scope?: "shots" | "facts";
  feedback?: string;
}

export interface AutopilotTrendPlan {
  viral_hook_angle: string;
  pacing_tempo: string;
  visual_direction: string;
  music_vibe: string;
  scene_mix_guidance: string;
}

export interface AutopilotStatusResponse {
  project_id: string;
  status: string;
  current_step: string;
  stage_label?: string;
  detail?: string;
  progress_pct?: number;
  step_index?: number;
  total_steps?: number;
  completed_steps: string[];
  trend_plan: AutopilotTrendPlan | null;
  export_id: string | null;
  export_url: string | null;
  error_message: string | null;
  warnings: string[];
  recent_logs?: string[];
  updated_at?: string | null;
  scenes?: AutopilotSceneProgress[];
  characters?: AutopilotCastMember[];
  music_url?: string | null;
  /** Live resilience telemetry: retries, model fallbacks, pacing waits, refusals. */
  events?: ProductionEvent[];
  started_at?: string | null;
}

export type ProductionEventKind =
  | "retry"
  | "fallback"
  | "pacing"
  | "refused"
  | "unavailable"
  | "recovered"
  | "skipped"
  | "exhausted"
  | "rate_limited";

export interface VoiceClone {
  id: string;
  name: string;
  language_code: string;
  reference_seconds: number;
  created_at: string;
}

export interface VoiceCloneCatalog {
  configured: boolean;
  detail: string;
  languages: string[];
  consent_scripts: Record<string, string>;
  price_per_million_chars_usd: number;
  voices: VoiceClone[];
}

export interface ReferenceImage {
  id: string;
  file_url: string;
  filename: string;
  role: "subject" | "style" | "logo" | "person" | "other" | string;
  description: string;
}

export interface ContextSource {
  kind: "website" | "image";
  ref: string;
  ok: boolean;
  title: string;
  detail: string;
}

export type LiveWebMode = "auto" | "always" | "off";

export type WebKnowledgeKind = "news" | "paper" | "stat" | "meme" | "quote" | "trend";

export interface WebKnowledgeItem {
  id: string;
  kind: WebKnowledgeKind | string;
  title: string;
  publisher: string;
  published: string;
  url: string;
  summary: string;
  how_to_use: string;
  verified: boolean;
  /** Older news that the video will not present as current. */
  stale: boolean;
}

export interface WebKnowledge {
  project_id: string;
  mode: LiveWebMode;
  /** Whether production searches the live web for this video. */
  wanted: boolean;
  today: string;
  gathered_on: string | null;
  items: WebKnowledgeItem[];
}

export interface ProjectContext {
  project_id: string;
  faceless: boolean;
  brief: string;
  sources: ContextSource[];
  images: ReferenceImage[];
  reference_urls: string[];
}

export interface CaptionWord {
  word: string;
  start: number;
  end: number;
}

export interface CaptionChunk {
  start: number;
  end: number;
  speaker_key: string;
  text: string;
  words: CaptionWord[];
}

export interface ProjectCaptions {
  project_id: string;
  burned_in_by_default: boolean;
  chunks: CaptionChunk[];
}

export interface SoundEffectCue {
  sound: string;
  label: string;
  at: number;
  duration: number;
  scene_id: string | null;
  reason: string;
}

export interface ProjectSoundEffects {
  project_id: string;
  enabled_by_default: boolean;
  cues: SoundEffectCue[];
  library: { sound: string; label: string; duration: number }[];
}

export interface ProductionEvent {
  kind: ProductionEventKind | string;
  /** What was being generated, e.g. "video clip 'Jump'" or "voice line 3". */
  label: string;
  model: string;
  detail: string;
  delay_seconds: number | null;
  at: string;
}

export type ShotStage = "queued" | "keyframe" | "animating" | "ready" | "failed";

export interface AutopilotSceneProgress {
  scene_id: string;
  index: number;
  title: string;
  duration: number;
  start: number;
  spoken: string;
  stage: ShotStage;
  image_url: string | null;
  clip_url: string | null;
  error: string | null;
  fallback?: boolean;
  engine?: "ai_video" | "motion_graphics";
  model?: string | null;
  clip_seconds?: number | null;
  started_at?: string | null;
  finished_at?: string | null;
}

export interface AutopilotCastMember {
  id: string;
  name: string;
  role: string;
  voice_id: string | null;
  on_camera: boolean;
  image_url: string | null;
}

export interface ProjectUpdatePayload {
  title?: string;
  topic?: string;
  production_mode?: ProductionMode;
  category?: ProjectCategory;
  language?: ProjectLanguage;
  target_duration_seconds?: number;
  content_style?: ContentStyle;
  visual_style?: string;
  narration_preference?: NarrationPreference;
  output_format?: OutputFormat;
  humor_level?: string;
  meme_usage_enabled?: boolean;
  target_audience?: string;
  tone?: string;
  max_budget_usd?: number | null;
}

export interface TaskProviderStatus {
  task_type: string;
  provider: string;
  model: string;
  api_key_configured: boolean;
  supported_capabilities: string[];
  is_valid: boolean;
  status: string;
  message: string;
  fallback_provider: string | null;
  fallback_model: string | null;
  fallback_ready: boolean;
}

export interface SystemToolStatus {
  name: string;
  installed: boolean;
  executable: string | null;
  required_from_phase: string;
  note: string;
}

export interface ProvidersStatusResponse {
  default_provider: string;
  tasks: TaskProviderStatus[];
  system_tools: SystemToolStatus[];
}

export interface ProviderCapabilityItem {
  provider: string;
  display_name: string;
  capabilities: string[];
  requires_api_key: boolean;
  api_key_configured: boolean;
  sample_models: string[];
  notes: string;
}

export interface GlobalCostSummary {
  cost_tracking_enabled: boolean;
  monthly_budget_usd: number;
  current_month_estimated_usd: number;
  current_month_actual_usd: number;
  remaining_budget_usd: number;
  budget_exceeded: boolean;
  require_approval_before_expensive_generation: boolean;
  by_provider: Record<string, number>;
  by_model: Record<string, number>;
}

export interface ApiErrorEnvelope {
  error: {
    code: string;
    message: string;
    details?: Record<string, unknown>;
    recovery_hint?: string | null;
  };
}

export const CATEGORIES: ProjectCategory[] = [
  "Mystery",
  "Science",
  "Technology",
  "History",
  "Interesting Stories",
  "Real-life Stories",
  "Other",
];

export const LANGUAGES: ProjectLanguage[] = ["Hinglish", "Hindi", "Bhojpuri", "English"];

export const CONTENT_STYLES: ContentStyle[] = [
  "Documentary",
  "Cinematic storytelling",
  "Educational explanation",
  "Mystery narration",
  "Animated storytelling",
  "Comedy and entertainment",
];

export const NARRATION_PREFERENCES: NarrationPreference[] = [
  "Multiple speakers",
  "Male",
  "Female",
];

export const OUTPUT_FORMATS: OutputFormat[] = [
  "YouTube 16:9",
  "Shorts 9:16",
  "Reels 9:16",
  "Square 1:1",
];

export const DURATION_PRESETS = [
  { label: "1 minute", seconds: 60 },
  { label: "3 minutes", seconds: 180 },
  { label: "5 minutes", seconds: 300 },
  { label: "8 minutes", seconds: 480 },
  { label: "10 minutes", seconds: 600 },
  { label: "15 minutes", seconds: 900 },
] as const;

export type VerificationStatus =
  | "verified"
  | "reasonable_interpretation"
  | "speculation"
  | "fictional_storytelling";

export interface SourceItem {
  id?: string;
  project_id?: string;
  research_id?: string;
  title: string;
  url: string;
  publisher: string;
  snippet: string;
  is_verified?: boolean;
  created_at?: string;
}

export interface ResearchFact {
  claim: string;
  verification_status: VerificationStatus;
  source_urls: string[];
}

export interface ResearchTimelineItem {
  date_or_period: string;
  event: string;
}

export interface ResearchEntity {
  name: string;
  role: string;
  significance: string;
}

export interface ResearchDocument {
  id: string;
  project_id: string;
  overview: string;
  important_facts: ResearchFact[];
  timeline: ResearchTimelineItem[];
  key_people_and_orgs: ResearchEntity[];
  interesting_discoveries: string[];
  supporting_evidence: string[];
  potential_controversies: string[];
  important_caveats: string[];
  sources: SourceItem[];
  rejected_source_urls: string[];
  status: string;
  approved_at: string | null;
  provider: string;
  model: string;
  fallback_used: boolean;
  original_provider: string | null;
  original_model: string | null;
  original_error: string | null;
  estimated_cost_usd: number;
  created_at: string;
  updated_at: string;
}

export type HinglishScriptStyle = "roman" | "devanagari";

export type SectionTransformAction =
  | "regenerate"
  | "expand"
  | "shorten"
  | "improve_hook"
  | "improve_storytelling"
  | "change_tone";

export interface ScriptSection {
  section_id: string;
  title: string;
  purpose: string;
  narration_text: string;
  curiosity_moment: string;
  estimated_duration_seconds: number;
}

export interface ScriptVersion {
  id: string;
  project_id: string;
  script_id: string;
  version_number: number;
  change_summary: string;
  title: string;
  hook: string;
  sections: ScriptSection[];
  word_count: number;
  estimated_duration_seconds: number;
  created_at: string;
}

export interface ScriptDocument {
  id: string;
  project_id: string;
  research_id: string | null;
  language: string;
  hinglish_script_style: HinglishScriptStyle;
  title: string;
  video_premise?: string;
  hook: string;
  story_outline?: string[];
  sections: ScriptSection[];
  music_cues?: string[];
  sfx_cues?: string[];
  full_text: string;
  word_count: number;
  estimated_duration_seconds: number;
  target_duration_seconds: number;
  duration_fit_note: string;
  current_version: number;
  status: string;
  approved_at: string | null;
  provider: string;
  model: string;
  fallback_used: boolean;
  original_provider: string | null;
  original_model: string | null;
  original_error: string | null;
  estimated_cost_usd: number;
  created_at: string;
  updated_at: string;
}

export type GenderPresentation = "male" | "female" | "non_binary" | "unspecified";

export interface VoiceSettings {
  speed: number;
  pitch: number;
  stability: number;
  similarity_boost: number;
  style: number;
}

export interface CharacterItem {
  id: string;
  project_id: string | null;
  speaker_key: string;
  name: string;
  role: string;
  description: string;
  gender_presentation: GenderPresentation;
  age_range: string;
  personality: string;
  language: string;
  voice_id: string | null;
  voice_provider: string | null;
  voice_model: string | null;
  voice_settings: VoiceSettings;
  visual_reference: string;
  consistency_instructions: string;
  on_camera?: boolean;
  voice_direction?: string;
  is_reusable: boolean;
  created_at: string;
  updated_at: string;
}

export interface CharacterCreatePayload {
  speaker_key: string;
  name: string;
  role: string;
  description?: string;
  gender_presentation: GenderPresentation;
  age_range?: string;
  personality?: string;
  language: string;
  voice_id?: string | null;
  voice_provider?: string | null;
  voice_model?: string | null;
  voice_settings?: VoiceSettings;
  visual_reference?: string;
  consistency_instructions?: string;
  is_reusable?: boolean;
}

export interface VoiceProfile {
  voice_id: string;
  name: string;
  provider: string;
  gender: string;
  languages: string[];
  supports_emotion: boolean;
  supports_speed: boolean;
  supports_pitch: boolean;
  sample_description: string;
}

export interface VoiceListResponse {
  provider: string;
  api_key_configured: boolean;
  voices: VoiceProfile[];
}

export interface VoicePreviewResponse {
  provider: string;
  voice_id: string;
  mime_type: string;
  duration_seconds: number;
  audio_base64: string;
  warnings: string[];
}

export interface WordTimingItem {
  word: string;
  start: number;
  end: number;
}

export interface VoiceSegmentManifest {
  id: string;
  dialogue_id: string | null;
  speaker_id: string;
  speaker_key: string;
  speaker_name: string;
  text: string;
  audio_file: string | null;
  start: number;
  end: number;
  duration_seconds: number;
  words: WordTimingItem[];
  alignment_source: string;
}

export interface VoiceManifestResponse {
  project_id: string;
  total_duration_seconds: number;
  alignment_provider: string | null;
  segments: VoiceSegmentManifest[];
}

export interface DialogueItem {
  id: string;
  project_id: string;
  script_id: string | null;
  section_id: string;
  order_index: number;
  speaker_id: string;
  speaker_name: string;
  speaker_key: string;
  text: string;
  emotion: string;
  pause_after_ms: number;
  delivery_notes: string;
  voice_id: string | null;
  voice_provider: string | null;
  voice_model: string | null;
  audio_file_path: string | null;
  audio_url: string | null;
  duration_seconds: number | null;
  word_timings?: WordTimingItem[];
  alignment_provider?: string | null;
  audio_status: string;
  last_error: string | null;
  cost_usd: number;
  created_at: string;
  updated_at: string;
}

export interface BatchAudioGenerationResponse {
  project_id: string;
  succeeded: number;
  failed: number;
  results: {
    dialogue_id: string;
    status: string;
    audio_url: string | null;
    duration_seconds: number | null;
    error: string | null;
  }[];
}

export type SceneVisualType =
  | "ai_video"
  | "ai_image"
  | "blender_3d"
  | "remotion_motion_graphics"
  | "infographic"
  | "map_animation"
  | "timeline_animation"
  | "data_visualization"
  | "ui_demo"
  | "motion_graphics_2d"
  | "text_animation"
  | "stock_footage"
  | "user_uploaded"
  | "meme_reaction"
  | "character_animation";

export const SCENE_VISUAL_TYPES: { value: SceneVisualType; label: string }[] = [
  { value: "remotion_motion_graphics", label: "Remotion Motion Graphics" },
  { value: "infographic", label: "Remotion Infographic" },
  { value: "data_visualization", label: "Remotion Data Visualization" },
  { value: "timeline_animation", label: "Remotion Timeline" },
  { value: "map_animation", label: "Remotion Map Animation" },
  { value: "ui_demo", label: "Remotion UI / Tech Demo" },
  { value: "blender_3d", label: "Blender 3D Animation" },
  { value: "ai_video", label: "AI-Generated Video" },
  { value: "ai_image", label: "AI-Generated Image" },
  { value: "character_animation", label: "Character Animation" },
  { value: "motion_graphics_2d", label: "2D Motion Graphics" },
  { value: "text_animation", label: "Text Animation" },
  { value: "meme_reaction", label: "Meme / Reaction Scene" },
  { value: "stock_footage", label: "Stock Footage" },
  { value: "user_uploaded", label: "User-Uploaded Footage" },
];

export const CAMERA_MOVEMENTS = [
  "Slow push-in",
  "Pull-out",
  "Orbit",
  "Pan",
  "Tilt",
  "Tracking",
  "Dolly",
  "Aerial fly-through",
  "Close-up",
  "Wide shot",
  "Over-the-shoulder",
  "Establishing shot",
  "Static",
] as const;

export interface SceneItem {
  id: string;
  project_id: string;
  storyboard_id: string;
  order_index: number;
  title: string;
  duration_seconds: number;
  section_id: string;
  dialogue_ids: string[];
  characters: string[];
  visual_type: SceneVisualType;
  visual_description: string;
  visual_prompt: string;
  character_reference: string;
  camera_movement: string;
  camera_angle?: string;
  animation_type: string;
  character_actions?: string;
  facial_expressions?: string;
  lighting: string;
  environment: string;
  foreground_elements?: string;
  background_elements?: string;
  on_screen_text?: string;
  /** Burned-in citation of a live-web fact, e.g. "Source: Reuters · 4 Dec 2026". */
  source_card?: string;
  source_url?: string;
  background_music: string;
  sound_effects: string[];
  transition: string;
  aspect_ratio: string;
  is_locked: boolean;
  approval_status?: "pending" | "approved" | "needs_revision";
  feedback_notes?: string[];
  audio_segment_ids?: string[];
  production_decision_reason: string;
  blender_template: string | null;
  start_seconds?: number;
  spoken_lines?: SpokenLine[];
  created_at: string;
  updated_at: string;
}

export interface SpokenLine {
  dialogue_id: string;
  speaker_key: string;
  speaker_name: string;
  text: string;
  on_camera: boolean;
}

export interface SceneValidationWarning {
  scene_id: string;
  code: string;
  message: string;
}

export interface StoryboardDocument {
  id: string;
  project_id: string;
  script_id: string;
  total_duration_seconds: number;
  status: string;
  approved_at: string | null;
  provider: string;
  model: string;
  fallback_used: boolean;
  original_provider: string | null;
  original_model: string | null;
  original_error: string | null;
  estimated_cost_usd: number;
  scenes: SceneItem[];
  validation_warnings: SceneValidationWarning[];
  created_at: string;
  updated_at: string;
}

export interface AssetDetail {
  id: string;
  project_id: string;
  scene_id: string | null;
  asset_type: string;
  provider: string;
  model: string;
  prompt: string | null;
  reference_asset_ids: string[];
  cache_key: string | null;
  cache_hit: boolean;
  output_path: string;
  file_url: string;
  mime_type: string;
  width: number | null;
  height: number | null;
  duration_seconds: number | null;
  status: string;
  approval_status: string;
  cost_usd: number;
  is_reusable: boolean;
  created_at: string;
  updated_at: string;
}

export interface TemplateInfo {
  template_id: string;
  name: string;
  category: string;
  description: string;
  supported_aspect_ratios: string[];
  default_parameters: Record<string, string | number | boolean>;
}

export interface TemplateCatalogResponse {
  blender_installed: boolean;
  blender_executable: string | null;
  templates: TemplateInfo[];
}

export type MemeCategory =
  | "Reaction"
  | "Confusion"
  | "Shock"
  | "Comedy"
  | "Sarcasm"
  | "Suspense"
  | "Dramatic"
  | "Celebration"
  | "Failure"
  | "Surprise";

export interface MemeAsset {
  id: string;
  name: string;
  category: MemeCategory;
  file_path: string;
  file_url: string;
  mime_type: string;
  duration_seconds: number;
  aspect_ratio: string;
  tags: string[];
  has_audio: boolean;
  license_type: string;
  source_info: string;
  usage_restrictions: string;
  is_original_animation: boolean;
  reaction_preset: string | null;
  created_at: string;
  updated_at: string;
}

export interface MemePlacement {
  id: string;
  project_id: string;
  scene_id: string;
  scene_title: string;
  meme_asset_id: string | null;
  meme_asset_name: string | null;
  category: MemeCategory;
  reaction_preset: string;
  caption_text: string;
  rationale: string;
  start_offset_seconds: number;
  duration_seconds: number;
  audio_sync_mode: "duck_narration" | "sfx_overlay" | "insert_pause";
  approval_status: string;
  created_at: string;
  updated_at: string;
}

export interface QACheckResult {
  name: string;
  passed: boolean;
  detail: string;
}

export interface ExportItem {
  id: string;
  project_id: string;
  render_job_id: string;
  export_type: string;
  file_path: string;
  file_url: string;
  subtitle_srt_path: string | null;
  subtitle_ass_path: string | null;
  subtitle_srt_url: string | null;
  subtitle_ass_url: string | null;
  resolution: string;
  aspect_ratio: string;
  duration_seconds: number;
  file_size_bytes: number;
  is_preview?: boolean;
  qa_passed: boolean;
  qa_checks: QACheckResult[];
  created_at: string;
}

export interface RenderJobItem {
  id: string;
  project_id: string;
  job_type: string;
  status: string;
  progress: number;
  current_stage: string;
  resolution: string;
  aspect_ratio: string;
  fps: number;
  quality: "draft" | "standard" | "high";
  intermediate_scene_paths: string[];
  logs: string[];
  error_message: string | null;
  export_id: string | null;
  export: ExportItem | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export type ShortPlatformPreset =
  | "youtube_shorts"
  | "instagram_reels"
  | "facebook_reels";

export interface ShortClipItem {
  id: string;
  project_id: string;
  title: string;
  caption: string;
  hashtags: string[];
  hook_text: string;
  middle_summary: string;
  ending_curiosity_gap: string;
  platform_preset: ShortPlatformPreset;
  target_duration_seconds: number;
  source_start_seconds: number;
  source_end_seconds: number;
  scene_ids: string[];
  reframing_strategy: string;
  approval_status: string;
  aspect_ratio: string;
  resolution: string;
  render_status: string;
  export_id: string | null;
  file_url: string | null;
  subtitle_srt_url: string | null;
  subtitle_ass_url: string | null;
  qa_passed: boolean | null;
  created_at: string;
  updated_at: string;
}

export interface PublishingMetadataItem {
  id: string;
  project_id: string;
  youtube_title: string;
  alternative_titles: string[];
  description: string;
  tags: string[];
  hashtags: string[];
  pinned_comment: string;
  short_form_captions: string[];
  thumbnail_overlay_text: string;
  thumbnail_prompt: string;
  thumbnail_asset_id: string | null;
  thumbnail_url: string | null;
  approval_status: string;
  provider: string;
  model: string;
  estimated_cost_usd: number;
  created_at: string;
  updated_at: string;
}

export interface AuditLogItem {
  id: string;
  project_id: string;
  action: string;
  actor: string;
  details: Record<string, unknown>;
  created_at: string;
}

export interface ProjectCostSummary {
  project_id: string;
  estimated_total_usd: number;
  actual_total_usd: number;
  by_provider: Record<string, number>;
  by_model: Record<string, number>;
}

export interface PipelineStageRecord {
  stage: string;
  status: string;
  started_at: string | null;
  completed_at: string | null;
  retry_count: number;
  error_message: string | null;
  artifact_path: string | null;
}

export interface ArtifactInfo {
  name: string;
  size_bytes: number;
  updated_at: number;
  exists: boolean;
}

export interface ArtifactContent {
  project_id: string;
  name: string;
  content_type: string;
  content: string;
}

export interface PipelineStatusResponse {
  project_id: string;
  production_mode: ProductionMode;
  overall_status: string;
  current_stage: string;
  last_completed_stage: string | null;
  failed_stage: string | null;
  retry_count: number;
  can_resume: boolean;
  stages_order: string[];
  stages: Record<string, PipelineStageRecord>;
  artifacts: ArtifactInfo[];
  max_budget_usd: number | null;
  spent_usd: number;
  updated_at: string | null;
}

export type RemotionTemplateType =
  | "kinetic_text"
  | "diagram"
  | "chart"
  | "timeline"
  | "map"
  | "ui_demo"
  | "infographic";

export interface RemotionRenderRequest {
  preview_only?: boolean;
  frame?: number;
  template_override?: RemotionTemplateType;
  force_refresh?: boolean;
  fps?: number;
}

export interface RemotionRenderResponse {
  scene_id: string;
  asset: AssetDetail;
  spec: Record<string, unknown>;
  generated_tsx_path: string;
  repair_attempts: number;
  cached: boolean;
  preview_only: boolean;
}

// Reference Video Learning Studio, Skill Library, AI Director & Quality Evaluation







export interface StudioLearning {
  id: string;
  text: string;
  source: string;
  category: string;
  project_id: string | null;
  skill_ids: string[];
  score: number | null;
  pinned: boolean;
  created_at: string;
}

export interface CreativeFeedbackResult {
  project_id: string;
  stored_lessons: StudioLearning[];
  updated_skill_ids: string[];
}

export interface CreativeSkill {
  id: string;
  skill_id: string;
  version: number;
  name: string;
  description: string;
  visual_style: string;
  camera_language: string;
  composition_rules: string[];
  lighting_rules: string[];
  animation_techniques: string[];
  motion_graphics_techniques: string[];
  transition_rules: string[];
  editing_rhythm: string;
  audio_design_principles: string[];
  reusable_prompts: string[];
  example_scenes: string[];
  remotion_templates: string[];
  blender_templates: string[];
  observed_characteristics: string[];
  inferred_techniques: string[];
  verified_methods: string[];
  skill_kind?: "master_style" | "technique" | string;
  image_prompt_style?: string;
  negative_prompt?: string;
  grade_preset?: string;
  preferred_transitions?: string[];
  preferred_visual_types?: string[];
  target_shot_seconds?: number | null;
  narration_style?: string;
  hook_formula?: string;
  script_structure?: string[];
  signature_moves?: string[];
  do_rules?: string[];
  dont_rules?: string[];
  learned_lessons?: string[];
  style_profile?: Record<string, unknown>;
  usage_count?: number;
  confidence: number;
  validation_status: "draft" | "approved" | "rejected";
  source_references: { reference_id: string; reference_name: string }[];
  feedback_notes: string[];
  created_at: string;
  updated_at: string;
}

export interface CreativeSkillVersion {
  id: string;
  skill_id: string;
  version_number: number;
  snapshot: Record<string, unknown>;
  change_note: string;
  created_at: string;
}


export interface DirectorSceneSpec {
  order_index: number;
  section_id: string;
  title: string;
  narration_excerpt: string;
  production_engine: string;
  visual_prompt: string;
  camera_movement: string;
  transition_to_next: string;
  duration_seconds: number;
  applied_skill_names: string[];
  style_notes: string;
}

export interface DirectorPlan {
  id: string;
  project_id: string;
  topic: string;
  target_audience: string;
  status: string;
  selected_skills: { id: string; name: string; version: number }[];
  creative_direction: string;
  target_audience_profile: string;
  hook_strategy: string;
  visual_language: string;
  audio_and_music_direction: string;
  script_title: string;
  script_hook: string;
  script_sections: {
    section_id: string;
    title: string;
    purpose: string;
    narration_text: string;
    curiosity_moment: string;
    estimated_duration_seconds: number;
  }[];
  scenes: DirectorSceneSpec[];
  regeneration_attempts: number;
  created_at: string;
  updated_at: string;
}

export interface QualityEvaluation {
  id: string;
  project_id: string;
  export_id: string | null;
  director_plan_id: string | null;
  overall_score: number;
  visual_consistency_score: number;
  character_consistency_score: number;
  continuity_score: number;
  narration_sync_score: number;
  pacing_score: number;
  technical_checks: { name: string; passed: boolean; detail: string }[];
  black_frame_segments: {
    start_seconds: number;
    end_seconds: number;
    duration_seconds: number;
  }[];
  flagged_scenes: {
    scene_index: number;
    issue_type: string;
    severity: string;
    explanation: string;
    recommended_action: string;
  }[];
  skill_improvement_notes: string[];
  summary: string;
  passed: boolean;
  regeneration_attempts: number;
  max_regeneration_attempts: number;
  feedback_applied_skill_versions: {
    skill_id: string;
    skill_name: string;
    new_version: number;
  }[];
  created_at: string;
}

export type TemplateEngine = "ai_video" | "hybrid" | "motion_graphics";

export interface VideoTemplate {
  id: string;
  name: string;
  tagline: string;
  description: string;
  category: string;
  engine: TemplateEngine;
  default_format: OutputFormat;
  default_seconds: number;
  style_skill_id: string | null;
  shot_mix: string;
  motion_graphics_kinds: string[];
  craft_skills: { id: string; name: string; description: string }[];
  example_topics: string[];
  accent: string;
}
