# AI Creator Studio

A personal, single-user AI video production studio. It turns a topic (or an uploaded voiceover) into a finished long-form YouTube video plus Shorts/Reels, thumbnails and publishing metadata. Supported formats include documentaries, animated stories, multi-speaker Hinglish/Hindi/English videos and motion graphics.

here is my youtube channel wehere i uploaded videos - https://www.youtube.com/@drishyya3
and instagram - https://www.instagram.com/englishexplained1/

<img width="1888" height="1076" alt="Screenshot 2026-12-05 134919" src="https://github.com/user-attachments/assets/e0bcc4af-60ce-4b7c-b2b6-52c3fcacebd4" />
<img width="1919" height="1079" alt="Screenshot 2026-12-05 144931" src="https://github.com/user-attachments/assets/603e5342-c80a-4242-9e60-5865725eb873" />
<img width="1901" height="982" alt="Screenshot 2026-12-07 222813" src="https://github.com/user-attachments/assets/46a8c1d0-346a-460d-96ff-b3f4c5befbb0" />


<img width="1912" height="1078" alt="Screenshot 2026-12-13 214008" src="https://github.com/user-attachments/assets/a4a780eb-4ed4-4284-86c1-b400838f94c1" />
<img width="1911" height="1079" alt="Screenshot 2026-12-13 214026" src="https://github.com/user-attachments/assets/150a285d-fec3-4585-aca4-8f1ecdac9151" />


<img width="1910" height="1074" alt="image" src="https://github.com/user-attachments/assets/317bb050-5b3d-410d-9e5b-618dc5ad2970" />

<img width="1910" height="1079" alt="image" src="https://github.com/user-attachments/assets/e15703b9-6a96-4687-9fbb-72d85fe90ea7" />

<img width="1913" height="1075" alt="image" src="https://github.com/user-attachments/assets/5dd96d54-29b2-43f2-8d01-a24e1a5c4bb2" />



```
Topic → Research → Script → Characters → Voice → Alignment → Storyboard → Visuals / 3D / Motion Graphics
      → Memes → Composition → FFmpeg Render → Shorts → Thumbnail & Metadata
```

Every expensive or creative step has a human approval gate, cost tracking and retry/fallback handling. You can also hand the whole run to **Autopilot**.

---

## Repository layout

| Path | What it is |
|---|---|
| [backend/](backend/) | FastAPI + Pydantic v2 + PyMongo async API (`/api/v1`). Python ≥ 3.12, managed with `uv`. |
| [backend/app/providers/](backend/app/providers/) | Provider adapters: OpenAI, Gemini, ElevenLabs/Google/OpenAI TTS, Tavily, Runway, Whisper, Blender, FFmpeg, Remotion, plus a `mock` adapter. |
| [backend/app/services/](backend/app/services/) | Business logic, one service per production stage (research, storyboard, render, shorts, director, autopilot, …). |
| [frontend/](frontend/) | Next.js 16 (App Router) + React 19 + Tailwind 4, dark-first studio UI. |
| [remotion/](remotion/) | Remotion 4 project used to render motion-graphics scenes. `src/generated/` holds per-scene TSX written by the backend. |
| [assets/3d/templates/](assets/3d/templates/) | Parameterized Blender (`bpy`) scene templates: space, black hole, science lab, historical environment, data viz, character stage. |
| `storage/` | Runtime workspace (git-ignored): `storage/projects/{project_id}/…`, exports, memes. |
| [project.md](project.md) | The original master specification and phase plan. |

## Prerequisites

- **Python 3.12+** and [**uv**](https://docs.astral.sh/uv/)
- **Node.js 20+** and npm
- **MongoDB**: a MongoDB Atlas cluster or a local `mongod`
- **FFmpeg + ffprobe** on `PATH` (needed for rendering, scene detection and QA)
- *Optional:* **Blender** for 3D scenes (set `BLENDER_EXECUTABLE`)
- *Optional:* API keys for the providers you plan to use (see below)

The Settings page (`/settings`) and `GET /api/v1/providers/status` show which tools and providers are detected.

## Quick start

```powershell
# 1. Configure environment
copy .env.example .env        # then edit .env: set MONGODB_URI and at least one AI provider key

# 2. Backend  →  http://127.0.0.1:8000  (OpenAPI docs at /docs)
cd backend
uv sync
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# 3. Frontend →  http://localhost:3000   (in a second terminal)
cd frontend
npm install
npm run dev

# 4. Remotion (only for motion-graphics mode)
cd remotion
npm install
```

The frontend calls `http://127.0.0.1:8000/api/v1` by default. To point it elsewhere, set `NEXT_PUBLIC_API_URL`.

> **No API keys yet?** Set `DEFAULT_AI_PROVIDER=mock` and set the text, research and structure providers to `mock`. You can then try the research, script and storyboard steps without paid calls.

## Configuration

All configuration lives in the root `.env`. [.env.example](.env.example) documents every variable. Each AI task has its own provider and model, so you can mix vendors:

| Task | Provider / model vars | Options |
|---|---|---|
| Script, metadata | `TEXT_PROVIDER`, `TEXT_MODEL` | `openai`, `gemini`, `mock` |
| Topic research | `RESEARCH_PROVIDER`, `RESEARCH_MODEL` | `openai`, `gemini` (+ `TAVILY_API_KEY` for web search) |
| Storyboard | `STRUCTURE_PROVIDER`, `STRUCTURE_MODEL` | `openai`, `gemini` |
| Images, thumbnails | `IMAGE_PROVIDER`, `IMAGE_MODEL` | `openai`, `gemini` |
| AI video clips | `VIDEO_PROVIDER`, `VIDEO_MODEL` | `gemini` (Veo), `runway` |
| Voice | `VOICE_PROVIDER`, `VOICE_MODEL` | `openai_tts`, `elevenlabs`, `google_tts` |
| Word alignment | `TRANSCRIPTION_PROVIDER`, `TRANSCRIPTION_MODEL` | `whisper`, `gemini` |
| Lip-sync | `LIPSYNC_PROVIDER`, `LIPSYNC_MODEL` | optional; the feature stays gated when empty |

- **Fallbacks** are explicit and off by default. Enable one with `TEXT_FALLBACK_PROVIDER`/`_MODEL`, `RESEARCH_FALLBACK_*` or `STRUCTURE_FALLBACK_*`.
- **Cost control:** `MONTHLY_BUDGET_USD`, `ENABLE_COST_TRACKING`, `REQUIRE_APPROVAL_BEFORE_EXPENSIVE_GENERATION`.
- **Reliability:** `MAX_RETRIES`, `REQUEST_TIMEOUT_SECONDS`, `MAX_CONCURRENT_GENERATIONS`.
- API keys are read only by the backend and never reach the frontend. Never commit `.env` or `storage/`.

## Production modes

A project's `production_mode` decides which pipeline stages run. Stage state is persisted, so a failed stage can be retried or resumed (`/projects/{id}/pipeline/resume`).

| Mode | Stages |
|---|---|
| `documentary` (default) | research → script → voice → alignment → storyboard → approval → visuals → composition → render → export |
| `cinematic_ai` | same as documentary, plus a **characters** stage after script |
| `motion_graphics` | script → voice → alignment → storyboard → approval → **remotion_codegen** → render → export |
| `audio_to_video` | **audio_upload** → alignment → storyboard → approval → visuals → composition → render → export |

## Studio features

| UI route | Feature |
|---|---|
| `/` | Dashboard: projects, global cost summary, provider readiness |
| `/projects/new`, `/projects/[id]` | Project workspace: research (approval gate), section-wise script editor with version history, dialogues, storyboard (9 visual types, lock/reorder/regenerate), visuals, memes, render jobs, Shorts, metadata, audit log |
| `/characters`, `/voices` | Reusable characters (reference sheets, GLB/BLEND upload) and voice previews |
| `/assets` | Asset library: generate, upload, replace, approve, reuse and download; content-hash caching |
| `/templates` | 3D Blender scene template catalogue |
| `/references` | **Reference Studio:** upload or import reference videos, run scene detection and analysis, and extract versioned **Creative Skills** |
| `/director` | **AI Director:** picks and combines Creative Skills into a production plan bound to the pipeline, then runs post-render **quality evaluation** (blank-frame detection, bounded scene regeneration, feedback into skills) |
| `/settings` | Provider and system-tool status |

**Autopilot** (`/projects/{id}/autopilot`, with live progress streamed over SSE) runs a project end to end without manual steps.

Rendering uses FFmpeg. Render jobs are persistent and can be cancelled or resumed, and finished scenes are kept when you resume. Renders include speaker-coloured SRT/ASS subtitles and automated QA. Shorts come in 15/30/45/60 s presets for YouTube Shorts and Instagram/Facebook Reels and are re-rendered vertically (9:16) with captions.

## API

The backend serves everything under `/api/v1`. Browse the interactive docs at **http://127.0.0.1:8000/docs** once it is running. Routes are defined in:

- [backend/app/api/v1/router.py](backend/app/api/v1/router.py): projects, research, script, characters, dialogues and voice, storyboard and scenes, assets, 3D, memes, rendering, Shorts, metadata, pipeline, autopilot, costs
- [backend/app/api/v1/reference_router.py](backend/app/api/v1/reference_router.py): reference videos and Creative Skills
- [backend/app/api/v1/director_router.py](backend/app/api/v1/director_router.py): director plans and quality evaluations

## Testing

Backend tests use an in-memory Mongo backend (see [backend/tests/conftest.py](backend/tests/conftest.py)), so they need no database or API keys.

```powershell
# Backend
cd backend
uv run pytest -v
uv run ruff check app tests

# Frontend
cd frontend
npm test          # Vitest
npm run lint
npm run build

# Remotion
cd remotion
npm run typecheck
```

## Extending

- **New AI provider:** add an adapter under [backend/app/providers/](backend/app/providers/), register it in [registry.py](backend/app/providers/registry.py), and add its prices to [pricing.py](backend/app/providers/pricing.py).
- **New 3D template:** add a `bpy` script to [assets/3d/templates/](assets/3d/templates/). Shared helpers are in `common_bpy.py`.
- **Next.js version note:** the frontend uses Next.js 16, whose APIs differ from older versions. See [frontend/AGENTS.md](frontend/AGENTS.md) before changing framework-level code.

## Status

Phases 0–10 of [project.md](project.md) are complete: foundation, research and script, multi-character voices, storyboard, visual assets, 3D, memes, FFmpeg rendering, Shorts, and thumbnails/metadata. Later work added the pipeline state machine, Remotion motion graphics, Reference Studio and Creative Skills, the AI Director with quality evaluation, and Autopilot.
