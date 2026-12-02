# AI Creator Studio

Personal AI-assisted video production studio for creating documentaries, animated stories, multi-speaker Hinglish/Hindi/English videos, and social shorts.

## Phase 1 Architecture (Foundation)

- **Backend**: FastAPI + Pydantic v2 + PyMongo (`AsyncMongoClient`) connected to Cloud MongoDB Atlas (`backend/`)
- **Frontend**: Next.js (App Router) + TypeScript + Tailwind CSS dark-first UI (`frontend/`)
- **Storage**: Local project asset/render workspace under `storage/projects/{project_id}/`

## Environment Setup

1. Copy `.env.example` to `.env` and fill in `MONGODB_URI` (already configured locally if provided) and any AI provider API keys needed in Phase 2+ (`GEMINI_API_KEY`, `OPENAI_API_KEY`, `ELEVENLABS_API_KEY`).
2. Never commit `.env` or `storage/`.

## Running Locally

### Backend (FastAPI)

```powershell
cd backend
uv sync
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### Frontend (Next.js)

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`.

## Running Tests

### Backend (`pytest` + `ruff`)

```powershell
cd backend
uv run pytest -v
uv run ruff check app tests
```

### Frontend (`Vitest` + `next build` + `eslint`)

```powershell
cd frontend
npm test
npm run lint
npm run build
```

## Phase Status

- **Phase 0**: Repository assessment & architecture plan — Complete
- **Phase 1**: Application foundation (Dashboard, Project CRUD, Cloud MongoDB persistence, Provider Registry, System Tool Readiness, Tests) — Complete
- **Phase 2**: Research & Script Generation (Gemini & OpenAI adapters, retry/backoff & explicit fallback, grounded research & approval gate, Hinglish/Hindi/English script generation, section-wise editor & version history, Tests) — Complete
- **Phase 3**: Multi-Character Storytelling & Multiple Voices (Reusable characters, multi-speaker structured dialogues, ElevenLabs/OpenAI TTS/Google TTS/Mock voice adapters, per-dialogue synthesis & previews, Tests) — Complete
- **Phase 4**: Storyboard & Scene Planning (Script-to-scene planning across 9 visual types, camera/lighting/audio metadata, scene locking, reordering, single-scene regeneration, proportional visual timeline, Tests) — Complete
- **Phase 5**: Visual Asset Generation (Image & AI Video adapters, content-hash caching, upload/replace/approve/reuse/download, approval & budget gating, Tests) — Complete
- **Phase 6**: 3D Animation & Characters (Blender subprocess runner, 6 parameterized 3D scene templates, character reference sheets & GLB/BLEND upload, `/templates` studio, Tests) — Complete
- **Phase 7**: Meme & Reaction Engine (Licensed & original reaction library, scene-aware suggestions with sensitive-topic guardrails, audio sync modes, human approval UI, Tests) — Complete
- **Phase 8**: FFmpeg Video Editing & Rendering (Persistent render jobs, cancel/resume with intermediate scene preservation, SRT/ASS speaker-colored subtitles, automated QA verification, Tests) — Complete
- **Phase 9**: Shorts & Social Media Repurposing (Highlight extraction, 15/30/45/60s YouTube Shorts/IG Reels/FB Reels presets, 9:16 vertical re-rendering with captions, Tests) — Complete
- **Phase 10**: Thumbnails, Metadata & Final Polish (YouTube SEO titles/descriptions/tags/hashtags/pinned comments, 16:9 AI thumbnails, project audit trail, global & project cost analytics, E2E Scenarios 1–5 tests) — Complete
