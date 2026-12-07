# CLAUDE.md

Guidance for working in this repository. [README.md](README.md) covers the product, setup, env vars, production modes and UI routes; this file covers how the code is put together and the traps to avoid. [project.md](project.md) is the original phase-by-phase spec.

## What this is

AI Creator Studio: a single-user AI video production app (topic → research → script → voices → storyboard → visuals/3D/motion graphics → FFmpeg render → Shorts → metadata). Three code areas plus templates:

- `backend/`: FastAPI + Pydantic v2 + PyMongo **async** (`AsyncMongoClient`), Python ≥ 3.12, managed by `uv`. Everything lives under `/api/v1`.
- `frontend/`: Next.js 16 App Router + React 19 + Tailwind 4. **Read [frontend/AGENTS.md](frontend/AGENTS.md) first.** Next 16 APIs differ from what you know; the docs are in `frontend/node_modules/next/dist/docs/`.
- `remotion/`: Remotion 4 project that the backend shells out to for motion-graphics scenes.
- `assets/3d/templates/`: Blender `bpy` scripts run by the backend through the Blender CLI.

## Commands

The dev machine runs Windows. Run commands from the subdirectory.

```powershell
# backend
cd backend
uv sync
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
uv run pytest -v                                   # all tests
uv run pytest tests/integration/test_render_api.py -v
uv run pytest -k "storyboard and not phase3" -v    # single test(s)
uv run ruff check app tests                        # lint (line-length 100; rules E,F,I,UP,B)
uv run ruff format app tests

# frontend
cd frontend
npm run dev          # http://localhost:3000
npm test             # vitest run (jsdom); single file: npx vitest run tests/RenderPanel.test.tsx
npm run lint
npm run build

# remotion
cd remotion
npm run typecheck    # tsc --noEmit (the backend also runs this to validate generated scenes)
npm run studio
```

## Backend architecture

Layering is strict and one-directional: **router → service → repository / provider adapter**.

- **App factory**: [backend/app/main.py](backend/app/main.py) `create_app(settings=, db_backend=)`. It puts `settings`, `db`, `storage` and `provider_registry` on `app.state`. The lifespan connects to Mongo, ensures indexes, syncs provider configs, recovers interrupted render jobs and seeds the built-in Creative Skills. **A DB failure at startup is logged and swallowed** so that `/providers/status` still works. DB-backed routes then return 503 `DATABASE_UNAVAILABLE`.
- **Routers**: [router.py](backend/app/api/v1/router.py) (~1800 lines, the main surface), [reference_router.py](backend/app/api/v1/reference_router.py) and [director_router.py](backend/app/api/v1/director_router.py). Services are built per request by `get_*_service` dependency functions and exposed as `Annotated[..., Depends(...)]` aliases (`ProjectServiceDep`, `RenderServiceDep`, …). To add an endpoint, add or extend the service, write a `get_*` factory if it's new, and add the route.
- **Test and override hooks on `app.state`**: the dependency factories read optional overrides with `getattr(request.app.state, name, None)`. The names are `provider_executor`, `image_adapter_factory`, `video_adapter_factory`, `voice_adapter_factory`, `transcription_adapter_factory`, `music_adapter_factory`, `lipsync_adapter_factory`, `ffmpeg_engine`, `blender_runner`, `remotion_runner` and `reference_media_engine`. Keep this pattern when you add a new external dependency; it is how the tests inject fakes.
- **Services** ([backend/app/services/](backend/app/services/)): one per stage. The largest are `autopilot_service` (end-to-end orchestrator), `character_dialogue_service`, `asset_service`, `research_script_service` and `render_service`.
- **Repositories** ([backend/app/repositories/](backend/app/repositories/)): thin async Mongo access. Documents use a string UUID `id` field, not `_id`; strip `_id` with `_clean_doc` before returning. Timestamps come from `utc_now()` in `schemas/common.py`. New collections get their indexes in `MongoDatabase.ensure_indexes` in [database.py](backend/app/database.py).
- **Schemas** ([backend/app/schemas/](backend/app/schemas/)): Pydantic request/response models and shared enums (`TaskType`, `ProductionMode`, `ProductionStage`, `GenerationStatus` in `common.py`). The pipeline stage order per mode comes from `stages_for_mode()` in `schemas/pipeline.py`.
- **Errors**: raise `StudioError` subclasses from [core/exceptions.py](backend/app/core/exceptions.py) (`NotFoundError`, `ProviderConfigurationError`, `ProviderExecutionError(retryable=…)`, `BudgetExceededError`, `StorageSecurityError`, …). They serialize to `{"error": {code, message, details, recovery_hint}}`, and the frontend's `ApiClientError` parses that envelope. Don't raise bare `HTTPException`.

### AI providers

- [providers/registry.py](backend/app/providers/registry.py): `PROVIDER_CATALOG` declares each provider's capabilities. `get_task_selection(TaskType)` resolves the provider, model and fallback from settings, and validation checks the capability and the API key.
- [providers/executor.py](backend/app/providers/executor.py): `ProviderExecutor.execute_structured(task_type=, system_prompt=, user_prompt=, response_schema=)` is the single entry point for text, research and structured calls.
- **Every Gemini call goes through [providers/resilience.py](backend/app/providers/resilience.py)** `run_with_fallback(models, call, label=)`: per-model RPM pacing (`MODEL_RPM`, Tier 1 limits, shared process-wide), 3 exponential-backoff retries per model (rate limits wait 15/30/60 s), then the next model in the chain. **Quota**: `MODEL_LIMITS` holds each model's Tier 1 (RPM, RPD). `QUOTA` (a `QuotaBook`) blocks a model that returns a daily-quota 429 (quota id `...PerDay...`, or `retryDelay` > 10 min) until Google's reset at midnight US Pacific, or until it hits its RPD in our own count. Blocked models are skipped without a call. A per-minute 429 moves straight to the next model with quota and only backs off when none is left. When every model is blocked, the error is `QUOTA_EXHAUSTED` (classified as a rate limit). `GET /providers/model-chains` shows the live state, and the conftest autouse fixture resets `QUOTA`. Default chains in `config.py` list only models that answered a real probe; `gemini-2.5-*` text, `gemini-3-flash-preview`, `gemini-3.1-pro-preview` and `gemini-4-argon` return 404 for this key. Chains come from settings (`*_FALLBACK_MODELS`, built with `gemini_chain()`); a model that 404s is skipped, a content refusal moves to the next model, malformed requests raise. Results record the model actually used (`fallback_used` on text calls). Wrap any new generation call the same way. Tests zero the back-off via an autouse fixture in `conftest.py`.
- **Google only.** The catalog holds `gemini`, `google_tts` and `mock`; OpenAI, ElevenLabs, Runway, Whisper and Tavily were removed on purpose. Media adapters (image, video, music, voice, transcription) live under `providers/<kind>/` with their own factories; `mock` is a deterministic provider with every capability for tests.
- **Video = Gemini Omni** (`gemini-omni-flash-preview`) through the **Interactions API** (`client.aio.interactions.create(..., response_format={"type": "video", ...}, background=True)` then poll `get`). Veo's `models.generate_videos` refuses API keys ("only supported in Enterprise Agent Platform mode"). Omni does text- and image-to-video, 2-10 s clips with native audio, but does **not** accept audio input, so lip-sync comes from putting the exact line in the prompt while the soundtrack uses TTS. **Music = Lyria** (`lyria-3-clip-preview`, needs `api_version="v1beta"`). `models.get`/`models.list` do not list these or the TTS models; probe with a real call.
- **Creator scripts and locked facts** ([creator_script.py](backend/app/services/creator_script.py)): when the brief already contains voice-over lines, they are extracted, verified character-for-character against the brief (anything the creator did not write is dropped) and used verbatim for the script and dialogues (no LLM rewrite); the creator's final screen becomes the last shot's on-screen text. Phone numbers in the brief are locked (`enforce_numbers`). Image/video prompts are stripped of text requests (`strip_text_requests`): every shot's `on_screen_text` is burned by our renderer as ASS title boxes (`build_title_overlays`), never drawn by the AI.
- **Current date**: `ProviderExecutor` appends `date_context_line()` ([core/clock.py](backend/app/core/clock.py)) to every system prompt, because models otherwise assume their training year. Tests pin the date with `set_today()`.
- **Live web knowledge** ([web_knowledge.py](backend/app/services/web_knowledge.py)): `project.live_web` is `auto` (only when `is_time_sensitive(brief)`), `always` or `off`. Autopilot step 0b runs a Google-Search-grounded pass for dated news, papers, stats, quotes and meme formats. `clean_items` drops future dates, links the search never returned, and link-less facts; it marks news older than 21 days `stale`, which never reaches prompts. Items K1..Kn reach every prompt through `context_block`. The storyboard's `source_ref` becomes the scene's `source_card`, burned in by `build_source_cards`. Web media (news photos, meme images) is never copied, and real people are never generated: memes are recreated as original gags. API: `GET/POST /projects/{id}/web-knowledge`.
- **Bhojpuri** is a `ProjectLanguage`: Devanagari script guidance, voiced by Hindi-capable voices with a Bihar-accent direction (`delivery_direction`). TTS input goes through `speakable_text` (capitalised names read as words, phone numbers digit by digit).
- **Voice cloning** (`google_clone`): Chirp 3 Instant Custom Voice via REST with service-account credentials (`GOOGLE_CLOUD_PROJECT`, `GOOGLE_APPLICATION_CREDENTIALS`), not the Gemini key; Google allow-lists it per project. Keys live in `voice_clones` and are never returned by the API. `project.voice_clone_id` makes the clone the lead (narrator) voice. Tests inject `app.state.voice_clone_client`.
- Google Cloud TTS (`google_tts`) rejects Gemini API keys; it needs its own `GOOGLE_TTS_API_KEY`. Gemini TTS has 30 prebuilt voices (`GEMINI_TTS_VOICES`).
- New provider: write the adapter, add it to `PROVIDER_CATALOG`, map its key in `Settings.get_provider_api_key`, wire it into the relevant factory, and add prices to [pricing.py](backend/app/providers/pricing.py).

### Production engine (autopilot)

- Flow: research -> script -> **AI casting** (`_cast_characters_with_ai`: invents characters + picks a voice per character from the catalog) -> dialogues -> TTS -> word alignment -> storyboard -> **voice-locked timeline** ([services/timeline.py](backend/app/services/timeline.py): every line in exactly one shot, shot length = its lines + pauses, shots > 8 s split by word timings, `spoken_lines` per shot) -> [ProductionEngine](backend/app/services/production_engine.py) (character sheets, then every shot in parallel: keyframe with character reference images -> Omni clip directed by [motion_prompt.py](backend/app/services/motion_prompt.py); Lyria score in parallel) -> render.
- **Human review gate**: after the storyboard, autopilot stops with status `awaiting_review` (step `storyboard_review`) unless the project sets `review_storyboard=false` (default from `AUTOPILOT_STORYBOARD_REVIEW`). `POST /projects/{id}/storyboard/review` approves (sets `human_approved_at`, resumes) or revises with feedback: scope `shots` re-plans the storyboard, `facts` also deletes research/script/dialogues so they are redone. Feedback accumulates in `project.review_notes` and reaches prompts through `context_block()`. Tests disable the gate via an autouse env fixture in `conftest.py`.
- Autopilot streams per-shot progress in `AutopilotStatusResponse.scenes`, plus `characters` and `music_url`; the editor page (`ProjectEditorClient`) renders these live. Keep new long-running work reporting there.
- Render keeps picture locked to voice: each segment is lengthened by its transition overlap (`transition_overlap`). Subtitles are written as `.srt/.ass` sidecars but not burned in unless `subtitle_config.enabled`. Animated styles (`ProjectStyle.is_animated`) skip grain/vignette/grade.
- Scene `duration_seconds` is a float (fractional seconds matter for sync).

### Filesystem, artifacts, subprocesses

- All file I/O goes through `StorageService` ([core/storage.py](backend/app/core/storage.py)): `resolve_within_root(...)` and `sanitize_filename(...)` enforce that paths stay inside `STORAGE_ROOT`. Per-project layout: `storage/projects/{id}/{audio,scenes,assets/…,renders/{preview,final},logs}`. References live under `storage/references/{id}/`.
- Pipeline state is mirrored to JSON artifacts (`status.json`, `script.json`, `storyboard.json`, `feedback.jsonl`, `run.log`, …) by `ProjectArtifactStore` ([core/artifacts.py](backend/app/core/artifacts.py)). Writes are atomic (temp file + `os.replace`). `PipelineService` drives stage transitions and resume from these artifacts.
- **Run external tools (ffmpeg, ffprobe, blender, remotion, tsc) only through `run_subprocess`** in [core/subprocess_utils.py](backend/app/core/subprocess_utils.py). It uses `subprocess.run` in `asyncio.to_thread` because `asyncio.create_subprocess_exec` raises `NotImplementedError` on Windows under `uvicorn --reload`. Never use `shell=True`.
- Autopilot keeps its tasks, state and SSE subscribers in **module-level in-process dicts** (`_AUTOPILOT_TASKS`, `_AUTOPILOT_STATE`, `_SUBSCRIBERS`) and also persists its status to disk. It assumes a single worker process.

### Templates, motion skills, styles and Studio Memory

- **No reference-video upload** (removed on purpose). New videos pick a **template** from [services/video_templates.py](backend/app/services/video_templates.py): a built-in style skill, an `engine` (`ai_video` | `hybrid` | `motion_graphics`), craft skill ids and format defaults. Projects store `template_id`; creating from a template copies its style into `style_skill_ids` (and `motion_graphics` templates set `production_mode=motion_graphics`). API: `GET /video-templates`.
- **Motion skills** are vendored under `assets/motion-skills/iart-ai/` (MIT, iart-ai/motion-skills; see that folder's README for what was and was not vendored and why); our own skills live in `assets/motion-skills/studio/` with the same `<pack>/skills/<skill>/SKILL.md` layout. Templates can also set `speech_density` (share of the normal spoken-word budget; slapstick uses 0.3 so gags play in long line pauses), `casting_brief` and `dialogue_brief`. [motion_skills.py](backend/app/services/motion_skills.py) condenses `SKILL.md` files (drops code, tooling and verify steps) into craft text; templates reference them as `<pack>/<skill>`.
- `load_project_style()` ([style_context.py](backend/app/services/style_context.py)) resolves template + style skills + lessons; `script_brief()` / `storyboard_brief()` include the template's shot mix, engine rules and craft; `wants_motion_graphics(visual_type)` routes shots. Clamp LLM style output with `normalize_style_fields()`.
- **Studio Memory** (`studio_learnings`): lessons from `QualityEvaluationService.learn_from_evaluation` (automatic) and `POST /projects/{id}/creative-feedback`, injected into prompts and appended to the used skills' `learned_lessons`. Built-in styles live in `builtin_style_skills.py`; bump `builtin_revision` to refresh them on startup.

### Remotion and Blender integration

- **Code-animated shots** (engine `motion_graphics`, or `hybrid` shots with a motion-graphics visual type) go through [RemotionSceneWriter](backend/app/services/remotion_scene_writer.py): the LLM writes one complete TSX module (`GeneratedScene`, imports only `react`/`remotion`, validated by `validate_scene_source`) into `remotion/generated-scenes/`, which is typechecked on its own (`runner.typecheck_file`), repaired with compiler errors, then a still of the settled frame is graded by Gemini vision and rewritten once if it scores under 7 (`_visual_review`), and rendered via its own entry file (`runner.render_entry`). Falls back to an AI clip, then camera motion. Bump the `remotion-scene:vN` cache prefix when the prompt rules change.
- **Beat sync**: after the Lyria score is generated, [music_analysis.py](backend/app/services/music_analysis.py) (librosa) finds tempo/beats/downbeats and the music start offset that puts the most shot cuts on beats; the grid is stored on the music asset (`beat_grid`), motion-graphics shots get their beat frames, and the render trims the score by `beat_grid.offset`.

- `RemotionService` writes one TSX module per scene to `remotion/src/generated/scene_<uuid>.tsx`, typechecks it with `tsc`, and on failure asks the LLM to repair it (up to `REMOTION_MAX_REPAIR_ATTEMPTS`) before rendering via the Remotion CLI. Generated files are runtime output; existing ones are committed only as samples. Scene specs must satisfy the Zod schema in [remotion/src/schema.ts](remotion/src/schema.ts). Templates are dispatched in `DynamicSceneHost.tsx`, so add new `templateType`s in `schema.ts`, `components/Templates.tsx`, `DynamicSceneHost.tsx` **and** the backend spec builder.
- Blender templates run as `blender --background --python-exit-code 1 --python <template> -- <params.json>`. Each template calls `load_params()` and `setup_scene_base()` from `common_bpy.py`; only the Python that ships with Blender is available inside them.

## Testing conventions

- Backend tests never touch real Mongo or paid APIs. [tests/conftest.py](backend/tests/conftest.py) provides `test_settings` (tmp storage, fake keys, `_env_file=None`), `in_memory_db` (`InMemoryMongoBackend`) and an `httpx.AsyncClient` `client` over `ASGITransport`. Tests that need custom fakes build `create_app(settings=, db_backend=)` themselves and set `app.state.<override>`. `asyncio_mode = "auto"`, so there's no need for `@pytest.mark.asyncio`.
- **The in-memory Mongo double is minimal.** `find`/`find_one` support only equality and `{"$gte": datetime}`; `update_one` supports only `$set` and `$setOnInsert`; cursors support only `.sort(field, dir)`. If repository code uses another operator (`$in`, `$push`, `$inc`, `$or`, projections, `.limit()`), extend `conftest.py` too, or the tests will silently mis-match. Current repository code uses none of them.
- Integration tests mostly exercise whole phases through the HTTP API (`test_*_phaseN_*.py`). Add new tests in the same style.
- Frontend tests are Vitest + Testing Library + jsdom in `frontend/tests/*.test.tsx`, with `@/` aliased to `src/`. They mock `fetch` / `studioApi` rather than hitting the backend.

## Frontend architecture

- `src/app/**/page.tsx` files are thin server components. They `await params` (a Promise in Next 16) and render a `"use client"` component from `src/components/` (e.g. `ProjectWorkspaceClient`, `AIDirectorClient`), wrapped in `<Suspense>`. `next.config.ts` enables `cacheComponents` and `partialPrefetching`.
- All backend calls go through the `studioApi` object in [src/lib/api.ts](frontend/src/lib/api.ts) (base URL `NEXT_PUBLIC_API_URL`, default `http://127.0.0.1:8000/api/v1`). Shared types live in [src/types/studio.ts](frontend/src/types/studio.ts) and must be kept in sync by hand with the backend Pydantic schemas.
- Autopilot progress streams over SSE inside a Web Worker ([src/workers/autopilot.worker.ts](frontend/src/workers/autopilot.worker.ts), consumed by `useAutopilotWorker`), not by polling.
- UI is dark-first and Tailwind-only (hex colours such as `#0d121d`, slate borders), with `lucide-react` icons and no component library.

## Rules of the road

- Never commit `.env` or `storage/`. API keys stay server-side; never return a secret from an endpoint (use `SecretStr` and `get_provider_api_key`).
- Expensive generation is behind human approval gates and budget checks (`REQUIRE_APPROVAL_BEFORE_EXPENSIVE_GENERATION`, `MONTHLY_BUDGET_USD`, where 0 = no monthly limit, the default; a project's own `max_budget_usd` still applies). Preserve these when you add stages.
- Generation should be resumable and cached: don't regenerate completed or locked scenes. Assets carry a content-hash `cache_key`, and render resume keeps finished scenes.
- After a backend change, run `uv run pytest` and `uv run ruff check app tests`. After a frontend change, run `npm test`, `npm run lint` and `npm run build`. After touching Remotion, run `npm run typecheck`.
