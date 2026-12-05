import type {
  ApiErrorEnvelope,
  ArtifactContent,
  ArtifactInfo,
  AssetDetail,
  AuditLogItem,
  AutopilotStatusResponse,
  BatchAudioGenerationResponse,
  CharacterCreatePayload,
  CharacterItem,
  CreativeFeedbackResult,
  CreativeSkill,
  CreativeSkillVersion,
  DialogueItem,
  DirectorPlan,
  ExportItem,
  GlobalCostSummary,
  HinglishScriptStyle,
  MemeAsset,
  MemeCategory,
  MemePlacement,
  PipelineStatusResponse,
  ProjectCaptions,
  ProjectContext,
  WebKnowledge,
  ReferenceImage,
  VoiceClone,
  VoiceCloneCatalog,
  StoryboardReviewPayload,
  ProjectCostSummary,
  ProjectSoundEffects,
  ProjectCreatePayload,
  ProjectDetail,
  ProjectSummary,
  ProjectUpdatePayload,
  ProviderCapabilityItem,
  ProvidersStatusResponse,
  PublishingMetadataItem,
  QualityEvaluation,
  RemotionRenderRequest,
  RemotionRenderResponse,
  RenderJobItem,
  ResearchDocument,
  SceneItem,
  SceneVisualType,
  ScriptDocument,
  ScriptSection,
  ScriptVersion,
  SectionTransformAction,
  ShortClipItem,
  ShortPlatformPreset,
  StudioLearning,
  SourceItem,
  StoryboardDocument,
  TemplateCatalogResponse,
  VideoTemplate,
  VoiceListResponse,
  VoiceManifestResponse,
  VoicePreviewResponse,
} from "@/types/studio";

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000/api/v1";

export const BACKEND_ORIGIN = API_BASE_URL.replace(/\/api\/v1\/?$/, "");

export function resolveBackendUrl(path: string | null): string | undefined {
  if (!path) return undefined;
  if (path.startsWith("http://") || path.startsWith("https://")) return path;
  return `${BACKEND_ORIGIN}${path}`;
}

/** Playable preview of a synthesized sound effect. */
export function soundEffectUrl(name: string): string {
  return `${API_BASE_URL}/sound-effects/${encodeURIComponent(name)}`;
}

/** URL that downloads an asset as a file (Content-Disposition: attachment). */
export function assetDownloadUrl(assetId: string): string {
  return `${API_BASE_URL}/assets/${encodeURIComponent(assetId)}/download`;
}

export class ApiClientError extends Error {
  code: string;
  statusCode: number;
  recoveryHint?: string | null;

  constructor(
    message: string,
    statusCode: number,
    code = "API_ERROR",
    recoveryHint?: string | null
  ) {
    super(message);
    this.name = "ApiClientError";
    this.statusCode = statusCode;
    this.code = code;
    this.recoveryHint = recoveryHint;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const isFormData = typeof FormData !== "undefined" && init?.body instanceof FormData;
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers: {
        ...(isFormData ? {} : { "Content-Type": "application/json" }),
        ...(init?.headers ?? {}),
      },
      cache: "no-store",
    });
  } catch {
    throw new ApiClientError(
      "Cannot connect to the AI Creator Studio backend server.",
      0,
      "NETWORK_ERROR",
      "Ensure the FastAPI backend is running on port 8000."
    );
  }

  if (response.status === 204) {
    return undefined as T;
  }

  const text = await response.text();
  const parsed = text ? JSON.parse(text) : null;

  if (!response.ok) {
    const err = (parsed as ApiErrorEnvelope | null)?.error;
    throw new ApiClientError(
      err?.message ?? `Request failed with status ${response.status}`,
      response.status,
      err?.code ?? "HTTP_ERROR",
      err?.recovery_hint
    );
  }

  return parsed as T;
}

export const studioApi = {
  health: () =>
    request<{ status: string; app_name: string; database: { type: string; connected: boolean } }>(
      "/health"
    ),

  listProjects: () =>
    request<{ items: ProjectSummary[]; total: number }>("/projects"),

  getProject: (id: string) => request<ProjectDetail>(`/projects/${id}`),

  createProject: (payload: ProjectCreatePayload, idempotencyKey?: string) =>
    request<ProjectDetail>("/projects", {
      method: "POST",
      headers: idempotencyKey ? { "Idempotency-Key": idempotencyKey } : undefined,
      body: JSON.stringify(payload),
    }),

  updateProject: (id: string, payload: ProjectUpdatePayload) =>
    request<ProjectDetail>(`/projects/${id}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  deleteProject: (id: string) =>
    request<void>(`/projects/${id}`, { method: "DELETE" }),

  getProvidersStatus: () => request<ProvidersStatusResponse>("/providers/status"),

  getProvidersCapabilities: () =>
    request<{ providers: ProviderCapabilityItem[] }>("/providers/capabilities"),

  getCostSummary: () => request<GlobalCostSummary>("/costs/summary"),

  generateResearch: (
    projectId: string,
    payload: { focus_instructions?: string; override_budget?: boolean } = {}
  ) =>
    request<ResearchDocument>(`/projects/${projectId}/research`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getResearch: (projectId: string) =>
    request<ResearchDocument>(`/projects/${projectId}/research`),

  updateResearch: (
    projectId: string,
    payload: { overview?: string; sources?: SourceItem[] }
  ) =>
    request<ResearchDocument>(`/projects/${projectId}/research`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  approveResearch: (projectId: string) =>
    request<ResearchDocument>(`/projects/${projectId}/research/approve`, {
      method: "POST",
    }),

  generateScript: (
    projectId: string,
    payload: {
      hinglish_script_style?: HinglishScriptStyle;
      additional_instructions?: string;
      override_budget?: boolean;
    } = {}
  ) =>
    request<ScriptDocument>(`/projects/${projectId}/script`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getScript: (projectId: string) =>
    request<ScriptDocument>(`/projects/${projectId}/script`),

  updateScript: (
    projectId: string,
    payload: {
      title: string;
      hook: string;
      sections: ScriptSection[];
      change_summary?: string;
    }
  ) =>
    request<ScriptDocument>(`/projects/${projectId}/script`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  transformScriptSection: (
    projectId: string,
    sectionId: string,
    payload: {
      action: SectionTransformAction;
      tone?: string;
      instructions?: string;
      override_budget?: boolean;
    }
  ) =>
    request<ScriptDocument>(
      `/projects/${projectId}/script/sections/${sectionId}/transform`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    ),

  listScriptVersions: (projectId: string) =>
    request<{ items: ScriptVersion[]; total: number }>(
      `/projects/${projectId}/script/versions`
    ),

  restoreScriptVersion: (projectId: string, versionNumber: number) =>
    request<ScriptDocument>(
      `/projects/${projectId}/script/versions/${versionNumber}/restore`,
      { method: "POST" }
    ),

  approveScript: (projectId: string) =>
    request<ScriptDocument>(`/projects/${projectId}/script/approve`, {
      method: "POST",
    }),

  // Phase 3: Characters, Voices & Dialogues
  listProjectCharacters: (projectId: string) =>
    request<{ items: CharacterItem[]; total: number }>(
      `/projects/${projectId}/characters`
    ),

  createProjectCharacter: (projectId: string, payload: CharacterCreatePayload) =>
    request<CharacterItem>(`/projects/${projectId}/characters`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listReusableCharacters: () =>
    request<{ items: CharacterItem[]; total: number }>("/characters"),

  createReusableCharacter: (payload: CharacterCreatePayload) =>
    request<CharacterItem>("/characters", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  importCharacterToProject: (projectId: string, characterId: string) =>
    request<CharacterItem>(`/projects/${projectId}/characters/import/${characterId}`, {
      method: "POST",
    }),

  updateCharacter: (characterId: string, payload: Partial<CharacterCreatePayload>) =>
    request<CharacterItem>(`/characters/${characterId}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  deleteCharacter: (characterId: string) =>
    request<void>(`/characters/${characterId}`, { method: "DELETE" }),

  listVoices: (provider?: string, language?: string) => {
    const params = new URLSearchParams();
    if (provider) params.set("provider", provider);
    if (language) params.set("language", language);
    const qs = params.toString();
    return request<VoiceListResponse>(`/voices${qs ? `?${qs}` : ""}`);
  },

  previewVoice: (payload: {
    provider: string;
    voice_id: string;
    text?: string;
    language?: string;
  }) =>
    request<VoicePreviewResponse>("/voices/preview", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  convertScriptToDialogues: (projectId: string) =>
    request<{ items: DialogueItem[]; total: number }>(
      `/projects/${projectId}/dialogues/from-script`,
      { method: "POST", body: JSON.stringify({}) }
    ),

  listDialogues: (projectId: string) =>
    request<{ items: DialogueItem[]; total: number }>(
      `/projects/${projectId}/dialogues`
    ),

  createDialogue: (
    projectId: string,
    payload: {
      section_id: string;
      speaker_id: string;
      text: string;
      emotion?: string;
      pause_after_ms?: number;
    }
  ) =>
    request<DialogueItem>(`/projects/${projectId}/dialogues`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateDialogue: (
    dialogueId: string,
    payload: {
      speaker_id?: string;
      text?: string;
      emotion?: string;
      pause_after_ms?: number;
    }
  ) =>
    request<DialogueItem>(`/dialogues/${dialogueId}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  reorderDialogues: (projectId: string, dialogueIds: string[]) =>
    request<{ items: DialogueItem[]; total: number }>(
      `/projects/${projectId}/dialogues/reorder`,
      {
        method: "PUT",
        body: JSON.stringify({ dialogue_ids: dialogueIds }),
      }
    ),

  deleteDialogue: (dialogueId: string) =>
    request<void>(`/dialogues/${dialogueId}`, { method: "DELETE" }),

  generateDialogueAudio: (dialogueId: string) =>
    request<DialogueItem>(`/dialogues/${dialogueId}/generate-audio`, {
      method: "POST",
    }),

  generateAllDialogueAudio: (projectId: string) =>
    request<BatchAudioGenerationResponse>(
      `/projects/${projectId}/dialogues/generate-audio`,
      { method: "POST" }
    ),

  getVoiceManifest: (projectId: string) =>
    request<VoiceManifestResponse>(`/projects/${projectId}/voice/manifest`),

  alignProjectAudio: (
    projectId: string,
    payload: { overwrite_existing?: boolean; override_budget?: boolean } = {}
  ) =>
    request<VoiceManifestResponse>(`/projects/${projectId}/voice/align`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  uploadAudioTrack: (projectId: string, file: File, speakerName = "Narrator") => {
    const form = new FormData();
    form.append("file", file);
    form.append("speaker_name", speakerName);
    return request<VoiceManifestResponse>(
      `/projects/${projectId}/voice/upload-audio`,
      { method: "POST", body: form }
    );
  },

  // Phase 4: Storyboard & Scene Planning
  generateStoryboard: (
    projectId: string,
    payload: { preserve_locked_scenes?: boolean; additional_instructions?: string } = {}
  ) =>
    request<StoryboardDocument>(`/projects/${projectId}/storyboard`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getStoryboard: (projectId: string) =>
    request<StoryboardDocument>(`/projects/${projectId}/storyboard`),

  approveStoryboard: (projectId: string) =>
    request<StoryboardDocument>(`/projects/${projectId}/storyboard/approve`, {
      method: "POST",
    }),

  approveAllStoryboardScenes: (projectId: string) =>
    request<StoryboardDocument>(`/projects/${projectId}/storyboard/approve-all`, {
      method: "POST",
    }),

  approveScene: (
    sceneId: string,
    payload: {
      approval_status: "pending" | "approved" | "needs_revision";
      feedback?: string;
    }
  ) =>
    request<SceneItem>(`/scenes/${sceneId}/approve`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  createScene: (
    projectId: string,
    payload: {
      title: string;
      duration_seconds?: number;
      visual_type?: SceneVisualType;
      visual_prompt?: string;
    }
  ) =>
    request<SceneItem>(`/projects/${projectId}/scenes`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateScene: (sceneId: string, payload: Partial<SceneItem>) =>
    request<SceneItem>(`/scenes/${sceneId}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  setSceneLock: (sceneId: string, locked: boolean) =>
    request<SceneItem>(`/scenes/${sceneId}/lock`, {
      method: "PUT",
      body: JSON.stringify({ locked }),
    }),

  regenerateScene: (sceneId: string, instructions?: string) =>
    request<SceneItem>(`/scenes/${sceneId}/regenerate`, {
      method: "POST",
      body: JSON.stringify({ instructions }),
    }),

  reorderScenes: (projectId: string, sceneIds: string[]) =>
    request<StoryboardDocument>(`/projects/${projectId}/scenes/reorder`, {
      method: "PUT",
      body: JSON.stringify({ scene_ids: sceneIds }),
    }),

  deleteScene: (sceneId: string) =>
    request<void>(`/scenes/${sceneId}`, { method: "DELETE" }),

  // Phase 5: Visual Assets
  generateSceneVisual: (
    sceneId: string,
    payload: { force_regenerate?: boolean; prompt_override?: string } = {}
  ) =>
    request<AssetDetail>(`/scenes/${sceneId}/generate-visual`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  generateSceneVideo: (
    sceneId: string,
    payload: {
      force_regenerate?: boolean;
      confirm_expensive?: boolean;
      reference_asset_id?: string;
    } = {}
  ) =>
    request<AssetDetail>(`/scenes/${sceneId}/generate-video`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  generateSceneRemotion: (
    sceneId: string,
    payload: RemotionRenderRequest = {}
  ) =>
    request<RemotionRenderResponse>(`/scenes/${sceneId}/generate-remotion`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  animateSceneImage: (
    sceneId: string,
    payload: {
      image_asset_id?: string;
      camera_movement?: string;
      duration_seconds?: number;
      fps?: number;
      force_regenerate?: boolean;
    } = {}
  ) =>
    request<AssetDetail>(`/scenes/${sceneId}/animate-image`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listProjectAssets: (projectId: string) =>
    request<{ items: AssetDetail[]; total: number }>(
      `/projects/${projectId}/assets`
    ),

  listReusableAssets: () =>
    request<{ items: AssetDetail[]; total: number }>("/assets"),

  uploadProjectAsset: (projectId: string, file: File, sceneId?: string) => {
    const form = new FormData();
    form.append("file", file);
    if (sceneId) form.append("scene_id", sceneId);
    return request<AssetDetail>(`/projects/${projectId}/assets/upload`, {
      method: "POST",
      body: form,
    });
  },

  approveAsset: (assetId: string, approvalStatus: "approved" | "rejected") =>
    request<AssetDetail>(`/assets/${assetId}/approve`, {
      method: "PUT",
      body: JSON.stringify({ approval_status: approvalStatus }),
    }),

  deleteAsset: (assetId: string) =>
    request<void>(`/assets/${assetId}`, { method: "DELETE" }),

  // Phase 6: 3D Animation & Character References
  list3DTemplates: () => request<TemplateCatalogResponse>("/templates"),

  generateScene3D: (
    sceneId: string,
    payload: { template_id?: string; force_regenerate?: boolean } = {}
  ) =>
    request<AssetDetail>(`/scenes/${sceneId}/generate-3d`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  generateCharacterReference: (characterId: string) =>
    request<AssetDetail>(`/characters/${characterId}/generate-reference`, {
      method: "POST",
      body: JSON.stringify({}),
    }),

  generateSceneLipSync: (
    sceneId: string,
    payload: {
      character_id?: string;
      dialogue_id?: string;
      avatar_asset_id?: string;
      force_regenerate?: boolean;
    } = {}
  ) =>
    request<AssetDetail>(`/scenes/${sceneId}/lip-sync`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Phase 7: Memes & Reactions
  listMemes: (category?: string, tag?: string) => {
    const params = new URLSearchParams();
    if (category) params.set("category", category);
    if (tag) params.set("tag", tag);
    const qs = params.toString();
    return request<{ items: MemeAsset[]; total: number }>(
      `/memes${qs ? `?${qs}` : ""}`
    );
  },

  createOriginalMeme: (payload: {
    name: string;
    category: MemeCategory;
    reaction_preset: string;
    duration_seconds?: number;
  }) =>
    request<MemeAsset>("/memes/original", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  deleteMemeAsset: (memeId: string) =>
    request<void>(`/memes/${memeId}`, { method: "DELETE" }),

  suggestProjectMemes: (projectId: string) =>
    request<{ items: MemePlacement[]; total: number }>(
      `/projects/${projectId}/memes/suggest`,
      { method: "POST", body: JSON.stringify({}) }
    ),

  listProjectMemes: (projectId: string) =>
    request<{ items: MemePlacement[]; total: number }>(
      `/projects/${projectId}/memes`
    ),

  approveMemePlacement: (
    placementId: string,
    payload: {
      approval_status: "approved" | "rejected";
      caption_text?: string;
      audio_sync_mode?: "duck_narration" | "sfx_overlay" | "insert_pause";
    }
  ) =>
    request<MemePlacement>(`/meme-placements/${placementId}/approve`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  // Phase 8: FFmpeg Video Rendering & Exports
  startRender: (
    projectId: string,
    payload: {
      quality?: "draft" | "standard" | "high";
      preview_only?: boolean;
      enable_transitions?: boolean;
      background_music_asset_id?: string;
      resolution?: string;
      fps?: number;
      normalize_audio?: boolean;
      duck_background_music?: boolean;
      subtitle_config?: {
        enabled: boolean;
        format?: "ass" | "srt";
        position?: "bottom" | "top" | "center";
        show_speaker_labels?: boolean;
        use_speaker_colors?: boolean;
        style?: "karaoke" | "classic";
        font_name?: string;
        highlight_color?: string;
        max_words?: number;
      };
      sound_effects?: boolean;
    } = {}
  ) =>
    request<RenderJobItem>(`/projects/${projectId}/render`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listProjectRenders: (projectId: string) =>
    request<{ jobs: RenderJobItem[]; exports: ExportItem[] }>(
      `/projects/${projectId}/renders`
    ),

  getRenderJob: (jobId: string) => request<RenderJobItem>(`/jobs/${jobId}`),

  cancelRenderJob: (jobId: string) =>
    request<RenderJobItem>(`/jobs/${jobId}/cancel`, { method: "POST" }),

  resumeRenderJob: (jobId: string) =>
    request<RenderJobItem>(`/jobs/${jobId}/resume`, { method: "POST" }),

  // Phase 9: Shorts & Social Media Repurposing
  extractShorts: (
    projectId: string,
    payload: {
      target_duration_seconds: number;
      platform_preset: ShortPlatformPreset;
      count?: number;
    }
  ) =>
    request<{ items: ShortClipItem[]; total: number }>(
      `/projects/${projectId}/shorts`,
      { method: "POST", body: JSON.stringify(payload) }
    ),

  listShorts: (projectId: string) =>
    request<{ items: ShortClipItem[]; total: number }>(
      `/projects/${projectId}/shorts`
    ),

  updateShort: (
    shortId: string,
    payload: {
      title?: string;
      caption?: string;
      hashtags?: string[];
      approval_status?: "pending" | "approved" | "rejected";
    }
  ) =>
    request<ShortClipItem>(`/shorts/${shortId}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  renderShort: (shortId: string) =>
    request<ShortClipItem>(`/shorts/${shortId}/render`, { method: "POST" }),

  deleteShort: (shortId: string) =>
    request<void>(`/shorts/${shortId}`, { method: "DELETE" }),

  // Phase 10: Metadata, Thumbnail & Audit Logs + Project Cost Summary
  generateMetadata: (
    projectId: string,
    payload: { channel_identity?: string; override_budget?: boolean } = {}
  ) =>
    request<PublishingMetadataItem>(`/projects/${projectId}/metadata`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getMetadata: (projectId: string) =>
    request<PublishingMetadataItem>(`/projects/${projectId}/metadata`),

  updateMetadata: (
    projectId: string,
    payload: Partial<
      Pick<
        PublishingMetadataItem,
        | "youtube_title"
        | "alternative_titles"
        | "description"
        | "tags"
        | "hashtags"
        | "pinned_comment"
        | "short_form_captions"
        | "thumbnail_overlay_text"
        | "thumbnail_prompt"
        | "approval_status"
      >
    >
  ) =>
    request<PublishingMetadataItem>(`/projects/${projectId}/metadata`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  generateThumbnail: (
    projectId: string,
    payload: { prompt_override?: string; override_budget?: boolean } = {}
  ) =>
    request<PublishingMetadataItem>(`/projects/${projectId}/metadata/thumbnail`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listAuditLogs: (projectId: string) =>
    request<{ items: AuditLogItem[]; total: number }>(
      `/projects/${projectId}/audit-logs`
    ),

  listVoiceClones: () => request<VoiceCloneCatalog>("/voice-clones"),

  createVoiceClone: (payload: {
    name: string;
    languageCode: string;
    ownerConfirmed: boolean;
    reference: Blob;
    consent: Blob;
  }) => {
    const form = new FormData();
    form.append("name", payload.name);
    form.append("language_code", payload.languageCode);
    form.append("owner_confirmed", String(payload.ownerConfirmed));
    form.append("reference", payload.reference, "reference.webm");
    form.append("consent", payload.consent, "consent.webm");
    return request<VoiceClone>("/voice-clones", { method: "POST", body: form });
  },

  deleteVoiceClone: (cloneId: string) =>
    request<void>(`/voice-clones/${cloneId}`, { method: "DELETE" }),

  previewVoiceClone: (cloneId: string, text: string) =>
    request<{ mime_type: string; duration_seconds: number; audio_base64: string }>(
      `/voice-clones/${cloneId}/preview`,
      { method: "POST", body: JSON.stringify({ text }) }
    ),

  stopAutopilot: (projectId: string) =>
    request<AutopilotStatusResponse>(`/projects/${projectId}/autopilot/stop`, { method: "POST" }),

  reviewStoryboard: (projectId: string, payload: StoryboardReviewPayload) =>
    request<AutopilotStatusResponse>(`/projects/${projectId}/storyboard/review`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  uploadReferenceImage: (projectId: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<ReferenceImage>(`/projects/${projectId}/reference-images`, {
      method: "POST",
      body: form,
    });
  },

  deleteReferenceImage: (projectId: string, assetId: string) =>
    request<void>(`/projects/${projectId}/reference-images/${assetId}`, { method: "DELETE" }),

  getProjectContext: (projectId: string) =>
    request<ProjectContext>(`/projects/${projectId}/context`),

  buildProjectContext: (projectId: string) =>
    request<ProjectContext>(`/projects/${projectId}/context`, { method: "POST" }),

  getWebKnowledge: (projectId: string) =>
    request<WebKnowledge>(`/projects/${projectId}/web-knowledge`),

  refreshWebKnowledge: (projectId: string) =>
    request<WebKnowledge>(`/projects/${projectId}/web-knowledge`, { method: "POST" }),

  getProjectCaptions: (projectId: string) =>
    request<ProjectCaptions>(`/projects/${projectId}/captions`),

  getProjectSoundEffects: (projectId: string) =>
    request<ProjectSoundEffects>(`/projects/${projectId}/sound-effects`),

  getProjectCosts: (projectId: string) =>
    request<ProjectCostSummary>(`/projects/${projectId}/costs`),

  // Drishyya Phase 1: Pipeline State, Resumability & Artifacts
  getPipelineStatus: (projectId: string) =>
    request<PipelineStatusResponse>(`/projects/${projectId}/pipeline`),

  resumePipeline: (
    projectId: string,
    payload: { from_stage?: string; reset_retry_counter?: boolean } = {}
  ) =>
    request<PipelineStatusResponse>(`/projects/${projectId}/pipeline/resume`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listArtifacts: (projectId: string) =>
    request<{ project_id: string; items: ArtifactInfo[]; total: number }>(
      `/projects/${projectId}/artifacts`
    ),

  getArtifactContent: (projectId: string, artifactName: string) =>
    request<ArtifactContent>(
      `/projects/${projectId}/artifacts/${encodeURIComponent(artifactName).replaceAll("%2F", "/")}`
    ),

  startProjectAutopilot: (
    projectId: string,
    payload: {
      youtube_trend_strategy?: boolean;
      preview_only?: boolean;
      override_budget?: boolean;
      run_synchronously?: boolean;
    } = {}
  ) =>
    request<AutopilotStatusResponse>(`/projects/${projectId}/autopilot`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getProjectAutopilotStatus: (projectId: string) =>
    request<AutopilotStatusResponse>(`/projects/${projectId}/autopilot`),

  getActiveAutopilotJobs: () =>
    request<AutopilotStatusResponse[]>("/autopilot/active"),

  getAutopilotStreamUrl: (projectId?: string | null) =>
    projectId
      ? `${API_BASE_URL}/projects/${projectId}/autopilot/stream`
      : `${API_BASE_URL}/autopilot/stream`,

  // Video templates (the recipe each new video is produced with)
  listVideoTemplates: () => request<VideoTemplate[]>("/video-templates"),

  getVideoTemplate: (templateId: string) =>
    request<VideoTemplate>(`/video-templates/${encodeURIComponent(templateId)}`),

  // Style skill library
  listSkills: (params?: { status?: string; q?: string }) => {
    const sp = new URLSearchParams();
    if (params?.status) sp.set("status", params.status);
    if (params?.q) sp.set("q", params.q);
    const qs = sp.toString();
    return request<CreativeSkill[]>(`/skills${qs ? `?${qs}` : ""}`);
  },

  approveSkill: (
    skillId: string,
    payload: { status: "approved" | "rejected" | "draft"; notes?: string }
  ) =>
    request<CreativeSkill>(`/skills/${skillId}/approve`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateSkill: (
    skillId: string,
    payload: Partial<CreativeSkill> & { edit_notes?: string }
  ) =>
    request<CreativeSkill>(`/skills/${skillId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  listSkillVersions: (skillId: string) =>
    request<CreativeSkillVersion[]>(`/skills/${skillId}/versions`),

  listLearnings: () => request<StudioLearning[]>("/learnings"),

  addLearning: (payload: { text: string; category?: string }) =>
    request<StudioLearning>("/learnings", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  pinLearning: (learningId: string, pinned: boolean) =>
    request<StudioLearning>(`/learnings/${learningId}`, {
      method: "PATCH",
      body: JSON.stringify({ pinned }),
    }),

  deleteLearning: (learningId: string) =>
    request<void>(`/learnings/${learningId}`, { method: "DELETE" }),

  submitCreativeFeedback: (
    projectId: string,
    payload: { rating: number; what_worked?: string; what_to_improve?: string }
  ) =>
    request<CreativeFeedbackResult>(`/projects/${projectId}/creative-feedback`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  generateDirectorPlan: (payload: {
    topic: string;
    target_audience?: string;
    language?: string;
    output_format?: string;
    target_duration_seconds?: number;
    project_id?: string | null;
    selected_skill_ids?: string[];
    allow_multi_skill_combination?: boolean;
    additional_instructions?: string;
    override_budget?: boolean;
  }) =>
    request<DirectorPlan>("/director/plan", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getProjectDirectorPlan: (projectId: string) =>
    request<DirectorPlan | null>(`/projects/${projectId}/director-plan`),

  approveDirectorPlan: (
    planId: string,
    payload: {
      approve?: boolean;
      override_budget?: boolean;
      start_autopilot?: boolean;
      preview_only?: boolean;
    } = {}
  ) =>
    request<DirectorPlan>(`/director/plans/${planId}/approve`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  evaluateProjectQuality: (
    projectId: string,
    payload: { director_plan_id?: string | null; override_budget?: boolean } = {}
  ) =>
    request<QualityEvaluation>(`/projects/${projectId}/quality-evaluate`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listProjectQualityEvaluations: (projectId: string) =>
    request<QualityEvaluation[]>(`/projects/${projectId}/quality-evaluations`),

  regenerateFlaggedScenes: (
    evaluationId: string,
    payload: {
      scene_indices?: number[];
      approve_expensive_regeneration?: boolean;
      override_budget?: boolean;
    }
  ) =>
    request<QualityEvaluation>(`/quality-evaluations/${evaluationId}/regenerate-scenes`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  applyQualityFeedbackToSkills: (evaluationId: string) =>
    request<QualityEvaluation>(`/quality-evaluations/${evaluationId}/apply-feedback`, {
      method: "POST",
    }),
};

export function formatDuration(seconds: number): string {
  const mins = Math.floor(seconds / 60);
  const secs = seconds % 60;
  if (mins === 0) return `${secs}s`;
  if (secs === 0) return `${mins} min`;
  return `${mins}m ${secs}s`;
}

export function formatUsd(amount: number): string {
  return `$${amount.toFixed(2)}`;
}
