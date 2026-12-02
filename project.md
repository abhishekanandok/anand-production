I’d recommend giving Antigravity one master instruction that makes it build the application **phase by phase**, rather than trying to generate the entire platform in one go.

I've included your requirements:

- Gemini and OpenAI support, switchable through `.env`.
- Configurable provider and model for each AI task.
- Cinematic 3D animation, AI characters, animated storytelling and documentary-style videos.
- Multiple speakers in one video (male, female, narrator, character voices).
- Internet memes, reaction scenes and humorous moments.
- Long-form YouTube videos plus Shorts, Reels and other social formats.
- Automated testing, edge cases, cost tracking, retries and human approval.

One important architectural decision: don't tie the entire application to one provider. Build a provider adapter system so you can change models without rewriting the pipeline. Also, treat 3D generation as its own production capability: AI-generated video, Blender-based 3D scenes and reusable animated characters are different techniques and should work together.

## **Master prompt for Antigravity**

# MASTER PROJECT PROMPT — PERSONAL AI VIDEO CREATOR STUDIO

## 1. Your Role

Act as a senior AI architect, full-stack engineer, Python backend engineer, creative automation engineer, video production specialist, and QA engineer.

Your task is to build a production-quality **Personal AI Video Creator Studio**.

This is initially a single-user application for my own YouTube channel. It is NOT a SaaS product yet.

The goal is to create a complete AI-assisted video production system that can transform a simple topic into:

1. Research and factual information.
2. A compelling video script.
3. Multiple character dialogues.
4. Natural multilingual voiceovers.
5. Cinematic visual scenes.
6. AI-generated characters and character animations.
7. 3D animated scenes.
8. Memes, reaction scenes and humorous moments.
9. Subtitles and sound effects.
10. A complete long-form YouTube video.
11. Short-form vertical videos for YouTube Shorts, Instagram Reels and Facebook Reels.
12. Thumbnail, title, description and publishing metadata.

The application should combine AI generation with conventional video editing and rendering.

**Most important:** I want the output to feel like a professionally produced documentary, animated story, or cinematic YouTube video—not a slideshow of static AI images.

Think creatively, but implement incrementally. Do not overengineer.

---

# 2. Product Vision

Build a personal application called:

**AI Creator Studio**

Core workflow:

Topic → Research → Script → Characters → Storyboard → Voice Generation → Visual Generation → Animation → Video Editing → Rendering → Shorts → Metadata.

Example:

I enter:

"The Mystery of Black Holes"

I select:

- Language: Hinglish
- Duration: 10 minutes
- Category: Science
- Style: Cinematic Documentary
- Visual style: 3D animation + cinematic AI video
- Narration: Male
- Characters: Male scientist + female scientist
- Humor: Moderate
- Meme usage: Enabled

The system should:

1. Research the topic and collect reliable sources.
2. Generate a structured Hinglish script.
3. Divide the script into scenes.
4. Identify dialogue speakers.
5. Generate a consistent visual identity for recurring characters.
6. Assign voices to each speaker.
7. Generate scene-specific visual prompts.
8. Generate 3D scenes, AI video clips, character animations, and supporting imagery.
9. Add suitable memes or original reaction scenes where appropriate.
10. Synchronize visuals with narration and dialogues.
11. Add subtitles, background music, sound effects, transitions and camera movements.
12. Render a complete 16:9 video.
13. Identify suitable sections for vertical Shorts.
14. Generate metadata and thumbnails.

The user must be able to review and approve important stages before expensive generation starts.

---

# 3. Important Development Rules

Follow these rules throughout development:

- First inspect the existing repository.
- Understand the current codebase, dependencies, existing features and working components.
- Do not delete or overwrite useful existing code without justification.
- Do not rebuild the project from scratch if an existing implementation can be improved.
- Create a development plan before making significant changes.
- Implement one phase at a time.
- Test every phase before moving to the next.
- Keep the application runnable after every phase.
- Use modular architecture, but avoid unnecessary microservices.
- Use strong typing and structured schemas.
- Handle API failures, timeouts, invalid responses and rate limits.
- Never hardcode API keys.
- Never assume a particular AI provider is always available.
- Cache expensive generation results.
- Make generation resumable after application restarts.
- Do not regenerate successful scenes unnecessarily.
- Track estimated and actual generation costs.
- Provide useful error messages in the UI.
- Never silently replace an unavailable model with a different model.
- If a requested capability is unavailable from the configured provider, explain the limitation and offer a supported alternative.

Before implementation, provide:

1. Repository assessment.
2. Proposed architecture.
3. Existing code that can be reused.
4. Phase-wise implementation plan.
5. Dependencies and external API requirements.
6. Initial `.env.example`.
7. Testing strategy.

Do not start implementing every phase at once.

---

# 4. Technology Stack

Use the following stack unless the existing repository already has a good equivalent.

## Frontend

- Next.js
- TypeScript
- React
- Tailwind CSS
- Modern component architecture
- Responsive desktop-first UI

## Backend

- Python
- FastAPI
- Pydantic
- SQLAlchemy
- SQLite initially

## Video production

- FFmpeg for video and audio composition.
- Blender for reusable 3D animation scenes and character animation.
- Remotion can be introduced for reusable motion graphics and animated templates.
- Open-source video processing libraries where useful.

## Storage

Initially use local storage:

`storage/projects/{project_id}/`

Keep generated files organized by project and scene.

Do not commit generated media, credentials, or large binary assets to Git.

## Architecture

Use a modular monolith.

Suggested modules:

- Project management
- Research
- Script generation
- Character management
- Voice generation
- Storyboard
- Image generation
- Video generation
- 3D animation
- Meme and reaction management
- Subtitle generation
- Audio processing
- Video rendering
- Shorts generation
- Metadata generation
- Provider management
- Cost tracking
- Job management

Do not introduce Redis, Kubernetes, microservices, or complex infrastructure unless there is a demonstrated requirement.

---

# 5. Multi-Provider AI Architecture — CRITICAL

I want both Google Gemini and OpenAI supported.

The application must support switching providers and models using environment variables.

Do not build provider-specific business logic into the main pipeline.

Implement a provider abstraction layer.

## 5.1 Provider architecture

Create interfaces for:

- Text generation
- Research
- Structured output generation
- Image generation
- Video generation
- Speech generation
- Speech transcription
- Embeddings, if needed

Suggested structure:

backend/app/providers/

- base.py
- registry.py
- gemini/
- openai/
- voice/
- video/
- image/

Implement adapters independently.

The pipeline should call a common interface rather than directly calling Gemini or OpenAI SDK methods.

## 5.2 Environment configuration

Create a comprehensive `.env.example`.

Example:

```
# APPLICATION
APP_ENV=development
APP_NAME=AI Creator Studio
DEBUG=true

# DATABASE
DATABASE_URL=sqlite:///./storage/app.db

# DEFAULT AI PROVIDER
DEFAULT_AI_PROVIDER=gemini

# TEXT GENERATION
TEXT_PROVIDER=gemini
TEXT_MODEL=gemini-3.1-flash-lite

# RESEARCH
RESEARCH_PROVIDER=gemini
RESEARCH_MODEL=gemini-3.1-flash-lite

# IMAGE GENERATION
IMAGE_PROVIDER=gemini
IMAGE_MODEL=gemini-image-model

# VIDEO GENERATION
VIDEO_PROVIDER=gemini
VIDEO_MODEL=veo-video-model

# SCRIPT STRUCTURING
STRUCTURE_PROVIDER=openai
STRUCTURE_MODEL=gpt-model

# OPENAI
OPENAI_API_KEY=

# GEMINI
GEMINI_API_KEY=

# VOICE
VOICE_PROVIDER=elevenlabs
VOICE_MODEL=
ELEVENLABS_API_KEY=

# OPTIONAL ALTERNATIVE VOICE PROVIDERS
GOOGLE_TTS_API_KEY=
OPENAI_TTS_MODEL=

# 3D ANIMATION
BLENDER_EXECUTABLE=
BLENDER_ASSETS_DIR=assets/3d

# VIDEO RENDERING
FFMPEG_EXECUTABLE=ffmpeg
VIDEO_OUTPUT_DIR=storage/exports

# STORAGE
STORAGE_ROOT=storage

# COST CONTROL
ENABLE_COST_TRACKING=true
MONTHLY_BUDGET_USD=50
REQUIRE_APPROVAL_BEFORE_EXPENSIVE_GENERATION=true

# GENERATION SETTINGS
MAX_RETRIES=3
REQUEST_TIMEOUT_SECONDS=120
MAX_CONCURRENT_GENERATIONS=2
```

These are illustrative configuration values. Validate model identifiers and capabilities against the currently available provider APIs before using them.

## 5.3 Provider selection rules

The application must:

1. Read provider and model selections from environment variables.
2. Initialize the appropriate provider adapter.
3. Validate that the API key is present.
4. Validate that the configured model supports the requested operation.
5. Fail with a clear configuration error if unsupported.
6. Allow separate providers for separate tasks.
7. Never assume Gemini and OpenAI support identical capabilities.
8. Keep model names configurable rather than hardcoded throughout the application.

For example:

- Script: Gemini
- Research: Gemini
- Storyboard: OpenAI
- Images: Gemini
- Video: Gemini
- Voice: ElevenLabs

Another valid configuration:

- Script: OpenAI
- Research: OpenAI
- Storyboard: OpenAI
- Images: Gemini
- Video: another configured video provider

Changing `.env` should change the provider used after restarting the application.

Create a provider status endpoint that reports:

- Configured provider
- Configured model
- API key configured or missing
- Supported capabilities
- Connection/test status

Never expose API keys through the frontend or API responses.

## 5.4 Provider fallback

Support optional fallback configuration.

For example:

```
TEXT_FALLBACK_PROVIDER=openai
TEXT_FALLBACK_MODEL=gpt-fallback-model
```

Only use fallback when explicitly enabled.

Fallback must:

- Be logged.
- Be visible in the UI.
- Record which model produced the result.
- Never silently change the requested provider.
- Preserve the original error for debugging.

---

# 6. Phase 1 — Foundation and Project Management

Build the application foundation first.

## Features

Dashboard:

- List projects.
- Create project.
- Delete project.
- Open project.
- Show current production stage.
- Show generation status.
- Show estimated project cost.
- Show completed and pending tasks.

New project form:

- Topic
- Project title
- Category
- Language
- Target duration
- Content style
- Visual style
- Narration preference
- Output format

Categories:

- Mystery
- Science
- Technology
- History
- Interesting Stories
- Real-life Stories
- Other

Languages:

- Hinglish
- Hindi
- English

Durations:

- 1 minute
- 3 minutes
- 5 minutes
- 8 minutes
- 10 minutes
- 15 minutes
- Custom

Content styles:

- Documentary
- Cinematic storytelling
- Educational explanation
- Mystery narration
- Animated storytelling
- Comedy and entertainment

Output formats:

- YouTube 16:9
- Shorts 9:16
- Reels 9:16
- Square 1:1

## Database

Create these initial models:

- Project
- GenerationJob
- Asset
- ProviderConfiguration
- CostRecord

Use proper relationships and timestamps.

## Tests

Test:

1. Create project.
2. List projects.
3. Open project.
4. Delete project.
5. Persist projects after restarting the backend.
6. Invalid duration.
7. Invalid category.
8. Empty topic.
9. Duplicate requests.
10. Database unavailable.
11. Missing environment configuration.

Definition of done:

I can create a project, close the application, reopen it and find my project with all its information intact.

---

# 7. Phase 2 — Research and Script Generation

Build the complete topic-to-script workflow.

## Research

Given a topic, generate:

- Overview.
- Important facts.
- Timeline, where relevant.
- Key people and organizations.
- Interesting discoveries.
- Supporting evidence.
- Potential controversies.
- Important caveats.
- Reliable source URLs.

Research should be grounded in actual sources.

Do not invent URLs or pretend that an unverified claim has been fact-checked.

Separate:

- Verified information
- Reasonable interpretation
- Speculation
- Fictional storytelling

The user must be able to review research before generating a script.

## Script generation

Generate scripts with:

- Strong opening hook.
- Engaging introduction.
- Logical story progression.
- Interesting transitions.
- Curiosity-building moments.
- Appropriate explanations.
- Strong ending.
- Call to action, when appropriate.

For Hinglish:

- Use natural conversational Hindi and English.
- Avoid robotic translations.
- Make narration comfortable for Indian audiences.
- Use Hindi words in Devanagari or Roman script consistently according to the selected output preference.
- Avoid unnatural code-switching.

## Script editor

Provide:

- Editable script.
- Section-wise editing.
- Regenerate selected section.
- Expand section.
- Shorten section.
- Improve hook.
- Improve storytelling.
- Change tone.
- Save version history.

## Tests

- Research returns structured data.
- Source URLs are stored.
- Empty or malformed provider responses are handled.
- Script matches requested language.
- Script length is appropriate for target duration.
- Regeneration does not overwrite unrelated sections.
- Edited scripts persist after reopening.
- Provider timeout is handled.
- Rate limit errors are handled.
- Unsupported models fail clearly.

Definition of done:

I can enter a topic, review research, generate a complete script, edit it and save it.

---

# 8. Phase 3 — Multi-Character Storytelling System

This is an important feature.

I want videos with multiple speaking characters, not just one narrator.

Examples:

- Male narrator.
- Female scientist.
- Male scientist.
- Historical character.
- Fictional character.
- Interviewer.
- Guest.
- Supporting character.

## Character manager

Each project should support multiple characters.

Character fields:

- Character ID
- Character name
- Role
- Description
- Gender presentation, if relevant
- Age range
- Personality
- Language
- Voice ID
- Voice provider
- Voice settings
- Visual reference
- Character consistency instructions

Allow reusable characters across projects.

## Dialogue format

Represent the script as structured dialogue.

Example:

```
{
  "sections": [
    {
      "section_id": "intro",
      "dialogues": [
        {
          "speaker_id": "narrator",
          "text": "Imagine karo ek aisi jagah jahan se light bhi escape nahi kar sakti.",
          "emotion": "mysterious"
        },
        {
          "speaker_id": "scientist_female",
          "text": "Lekin black hole ke andar actually hota kya hai?",
          "emotion": "curious"
        },
        {
          "speaker_id": "scientist_male",
          "text": "Iska jawab samajhne ke liye humein gravity ko samajhna hoga.",
          "emotion": "explaining"
        }
      ]
    }
  ]
}
```

The script editor should make speakers visually distinguishable.

## Voice generation

Support:

- Multiple voices in the same video.
- Male and female voices.
- Different voices for different characters.
- Narrator voice.
- Emotional delivery.
- Speed and pitch settings, where supported.
- Hindi, Hinglish and English.
- Individual voice previews.
- Regenerate a single dialogue without regenerating the entire audio.

Create a voice assignment interface.

Example:

| Speaker          | Voice   | Provider   |
| ---------------- | ------- | ---------- |
| Narrator         | Voice A | ElevenLabs |
| Scientist Male   | Voice B | ElevenLabs |
| Scientist Female | Voice C | ElevenLabs |
| Character 4      | Voice D | OpenAI     |

Provider capabilities must be validated. Do not assume every provider supports the same languages, voices or emotion controls.

Use only authorized voice cloning and voice references. Do not clone a real person's voice without their permission.

## Audio generation

Generate dialogue audio separately.

Store:

- Speaker ID
- Text
- Audio file
- Voice ID
- Provider
- Model
- Duration
- Generation status
- Cost

Allow users to:

- Preview each dialogue.
- Regenerate one dialogue.
- Adjust pauses.
- Adjust delivery.
- Reorder dialogue.
- Regenerate the entire section if needed.

## Tests

- Multiple speakers in one scene.
- Multiple speakers across the entire video.
- Missing voice assignment.
- Unsupported language.
- Failed audio generation.
- Empty dialogue.
- Long dialogue.
- Voice provider timeout.
- One failed dialogue while others succeed.
- Correct dialogue ordering.
- Correct audio-to-speaker mapping.

---

# 9. Phase 4 — Storyboard and Scene Planning

Convert approved scripts into a detailed scene-by-scene storyboard.

Every scene should have:

- Scene ID
- Scene title
- Duration
- Narration/dialogue references
- Characters
- Visual type
- Visual description
- Image/video prompt
- Character reference
- Camera movement
- Animation type
- Lighting
- Environment
- Background music
- Sound effects
- Transition
- Aspect ratio

## Visual types

Support:

1. AI-generated video.
2. AI-generated images.
3. Blender 3D animation.
4. 2D motion graphics.
5. Text animation.
6. Stock footage.
7. User-uploaded footage.
8. Meme/reaction scene.
9. Character animation.

## Storyboard editor

Provide a visual timeline or scene list.

Users should be able to:

- Preview each scene.
- Edit visual prompts.
- Change scene duration.
- Change visual type.
- Regenerate a scene.
- Add a scene.
- Delete a scene.
- Reorder scenes.
- Lock approved scenes.
- Regenerate only selected scenes.

Never regenerate the entire project because one scene needs correction.

## Tests

- Script divided into scenes.
- Scene order maintained.
- Scene duration is valid.
- Missing visual prompts detected.
- Missing dialogue references detected.
- Reordering scenes persists.
- Locked scenes cannot be accidentally overwritten.
- Invalid storyboard JSON is rejected or repaired safely.

---

# 10. Phase 5 — Cinematic 3D Animation and AI Characters

This is one of the highest-priority creative capabilities.

I want the application to produce engaging animated scenes rather than relying entirely on static images.

## 10.1 3D animation

Use Blender as the main controllable 3D production engine.

Support reusable scene templates such as:

- Space environments.
- Planets.
- Black holes.
- Science laboratories.
- Historical environments.
- City environments.
- Technology environments.
- Abstract data visualizations.
- Explainer animations.
- Camera fly-throughs.
- Product and object animations.

Create reusable templates and configurable scene parameters.

Example:

A black-hole animation template should allow:

- Changing the black hole appearance.
- Changing camera distance.
- Changing camera movement.
- Changing background stars.
- Changing animation duration.
- Changing lighting.
- Rendering in 16:9 or 9:16.

The system should be able to select a suitable Blender template based on scene requirements.

## 10.2 Character animation

Support:

- Consistent recurring characters.
- Character reference images.
- Character appearance descriptions.
- Multiple characters in one scene.
- Different camera angles.
- Basic gestures and movements.
- Facial expressions, where supported.
- Lip-sync workflows, where supported.
- Walking, pointing, explaining and reacting.
- Dialogue-driven character scenes.

Character consistency is important.

The same character should not randomly change clothes, facial features, hair or overall appearance between scenes.

Use character references and reusable 3D models whenever possible.

Do not promise fully automated high-quality 3D character generation from a text prompt if the configured tools cannot provide it.

Build a capability-based architecture:

- Blender-based controllable animation.
- AI-generated video.
- Image-to-video.
- Character animation providers.
- Imported user-created 3D models.

## 10.3 Cinematic camera movement

Support:

- Slow push-in.
- Pull-out.
- Orbit.
- Pan.
- Tilt.
- Tracking.
- Dolly.
- Aerial fly-through.
- Close-up.
- Wide shot.
- Over-the-shoulder.
- Establishing shot.

## 10.4 AI video provider integration

Build a video generation adapter.

Support Gemini video generation where available and allow additional providers later.

Do not assume that text generation, image generation and video generation use the same API or model.

For every video provider, support:

- Text-to-video, where available.
- Image-to-video, where available.
- Duration limits.
- Resolution limits.
- Aspect ratio limits.
- Reference image support, where available.
- Generation status polling.
- Downloading completed results.
- Retry handling.
- Cost recording.

If a provider cannot generate a requested scene, show an alternative such as Blender animation or an image with motion.

## 10.5 Generation strategy

Do not use expensive AI video generation for every scene.

Choose the best technique:

- 3D animation for scientific visualizations and reusable environments.
- AI video for cinematic motion and complex real-world scenes.
- Generated images with camera movement for supporting visuals.
- 2D graphics for diagrams, statistics and explanations.
- Character animation for conversations and storytelling.

Provide a per-scene visual production decision.

## Tests

- Blender executable missing.
- Blender render failure.
- Invalid 3D template.
- Unsupported scene parameters.
- AI video timeout.
- AI video provider quota exceeded.
- Image-to-video reference missing.
- Wrong aspect ratio.
- Character reference unavailable.
- Failed scene does not break the full project.
- Rendered scene is saved and reusable.

---

# 11. Phase 6 — Meme and Reaction Scene Engine

I want memes and internet-humor elements to be available in videos.

Use them intelligently, not randomly.

Examples:

- Reaction scenes.
- Funny zoom-ins.
- Dramatic pauses.
- Sarcastic text overlays.
- Original meme-style animations.
- Relatable Indian internet humor.
- Sound-effect-based reactions.
- Animated facial expressions.
- Short comedic cutaways.

## Meme manager

Create a meme and reaction asset library.

Categories:

- Reaction
- Confusion
- Shock
- Comedy
- Sarcasm
- Suspense
- Dramatic
- Celebration
- Failure
- Surprise

Each asset should include:

- Name
- Category
- File path
- Duration
- Aspect ratio
- Tags
- Audio
- License/source information
- Usage restrictions

Allow importing user-owned or appropriately licensed meme assets.

## AI meme suggestions

During storyboard generation, identify moments where humor would improve engagement.

Example:

Narration:\
"Scientists ne is mystery ko solve karne ke liye decades laga diye."

Suggested reaction:\
A short dramatic zoom with a humorous caption.

The user should approve meme placements.

Do not insert memes into serious or sensitive content where they are inappropriate.

## Copyright and safety

- Do not assume internet memes are free to reuse.
- Track source and licensing information for imported assets.
- Prefer original meme-style animations and user-owned assets.
- Avoid downloading copyrighted clips without permission.
- Do not imitate a real person's identity or voice without authorization.

## Tests

- Meme suggestions match scene context.
- Unsupported file formats rejected.
- Missing source metadata flagged.
- Invalid duration handled.
- Meme audio synchronization.
- User can disable memes per project.
- Meme assets can be reused.

---

# 12. Phase 7 — Visual Asset Generation

Build a centralized asset generation system.

Supported assets:

- Images.
- Video clips.
- 3D renders.
- Character references.
- Backgrounds.
- Diagrams.
- Logos.
- Reaction assets.

Each generated asset should store:

- Asset ID
- Project ID
- Scene ID
- Asset type
- Provider
- Model
- Prompt
- Reference assets
- Output path
- Dimensions
- Duration
- Status
- Cost
- Creation timestamp
- Approval status

## Asset management

Users should be able to:

- Preview assets.
- Regenerate assets.
- Download assets.
- Replace assets.
- Approve assets.
- Delete assets.
- Reuse assets across projects.

Implement caching.

If a scene has already been successfully generated and its prompt/configuration has not changed, do not generate it again unnecessarily.

---

# 13. Phase 8 — Video Editing and Rendering Engine

Use FFmpeg as the core rendering engine.

The application should compose:

- Video clips.
- Blender renders.
- Images.
- Narration.
- Multiple character dialogues.
- Background music.
- Sound effects.
- Subtitles.
- Transitions.
- Text overlays.
- Motion graphics.

## Audio

Support:

- Multiple voice tracks.
- Correct dialogue order.
- Background music.
- Sound effects.
- Audio ducking.
- Volume normalization.
- Silence trimming, where appropriate.
- Audio fade-in and fade-out.

Narration must remain clear over background music.

## Subtitles

Support:

- Hinglish.
- Hindi.
- English.
- SRT.
- ASS subtitles.
- Styled captions.
- Word-level highlighting, where timing data supports it.
- Speaker labels.
- Different speaker colors.
- Subtitle position and font customization.

## Rendering settings

YouTube:

- 1920 × 1080
- 16:9
- MP4
- H.264
- AAC audio

Short-form:

- 1080 × 1920
- 9:16
- MP4
- H.264
- AAC audio

Allow configurable quality and resolution.

## Render management

- Show rendering progress.
- Show current stage.
- Allow cancellation.
- Resume failed jobs where possible.
- Save intermediate results.
- Never lose completed scene renders.
- Store render logs.

## Automated quality checks

Before marking a render complete, check:

- Output file exists.
- Video duration is valid.
- Correct resolution.
- Correct aspect ratio.
- Audio stream exists.
- Video stream exists.
- No accidental zero-duration segments.
- No missing scene files.
- No obvious black-frame gaps.
- No audio clipping, where measurable.
- Subtitle file is valid.
- Audio and visuals remain synchronized.

---

# 14. Phase 9 — Shorts and Social Media Repurposing

From the approved long-form video, generate multiple short videos.

Do not simply crop the middle of a landscape video.

Identify interesting script segments.

Each short should have:

- Strong hook.
- Self-contained context.
- Engaging middle.
- Ending or curiosity gap.
- Vertical framing.
- Captions.
- Suitable music and effects.

Allow:

- 15 seconds.
- 30 seconds.
- 45 seconds.
- 60 seconds.

Create platform presets:

- YouTube Shorts.
- Instagram Reels.
- Facebook Reels.

For every short:

- Identify the source timestamps.
- Generate a title.
- Generate a caption.
- Generate hashtags.
- Generate subtitles.
- Reframe or regenerate visuals when needed.

The user must be able to edit the selected clips and approve them.

---

# 15. Phase 10 — Thumbnail and Metadata

Generate:

- YouTube title.
- Description.
- Tags.
- Hashtags.
- Thumbnail prompt.
- Thumbnail image.
- Pinned comment suggestion.
- Short-form captions.

Thumbnail requirements:

- Strong visual hierarchy.
- Large readable text.
- Clear focal subject.
- High contrast.
- Consistent channel identity.
- Avoid overcrowding.
- Avoid misleading claims.

Allow the user to regenerate thumbnails and edit metadata.

---

# 16. User Interface and Design

Build a polished creator dashboard.

Design direction:

- Modern AI production studio.
- Dark-first interface.
- Professional, cinematic aesthetic.
- Clear visual hierarchy.
- Easy-to-understand workflows.
- Not an overly complicated engineering dashboard.

Main navigation:

1. Dashboard
2. Projects
3. Characters
4. Voice Library
5. Asset Library
6. Templates
7. Settings

Project workspace:

- Overview
- Research
- Script
- Characters
- Storyboard
- Visual Assets
- Audio
- Timeline
- Render
- Shorts
- Metadata

Important UI requirements:

- Generation progress.
- Status indicators.
- Cost estimates.
- Provider/model information.
- Error details.
- Retry buttons.
- Preview players.
- Approval buttons.
- Scene-level regeneration.
- Responsive layout.

Avoid overwhelming the user with technical details unless they are in an advanced settings panel.

---

# 17. Job Management and Reliability

Generation may take a long time.

Implement a persistent job system.

Every job should track:

- Job ID
- Project ID
- Scene ID, where relevant
- Job type
- Status
- Progress
- Provider
- Model
- Retry count
- Error
- Started time
- Completed time

Statuses:

- pending
- running
- waiting_for_approval
- completed
- failed
- cancelled

Requirements:

- Handle application restarts.
- Persist job status.
- Retry transient failures.
- Do not retry permanent configuration errors indefinitely.
- Use exponential backoff where appropriate.
- Prevent duplicate generation jobs.
- Support cancellation.
- Avoid generating the same asset twice.
- Limit concurrent generation.
- Preserve logs for debugging.

---

# 18. Cost Management

I want to keep this inexpensive.

Implement cost tracking for every external generation operation.

Track:

- Provider
- Model
- Task type
- Input units
- Output units
- Image count
- Video seconds
- Audio characters or duration
- Estimated cost
- Actual cost, where available

Show:

- Project cost.
- Scene cost.
- Monthly cost.
- Cost by provider.
- Cost by model.
- Estimated cost before generation.

Support:

```
MONTHLY_BUDGET_USD=50
REQUIRE_APPROVAL_BEFORE_EXPENSIVE_GENERATION=true
```

If the budget is exceeded:

- Warn the user.
- Stop expensive generation when the configured limit requires it.
- Allow the user to override manually.
- Never silently continue expensive jobs.

Cache successful outputs and avoid unnecessary retries.

---

# 19. Database Design

Create appropriate relational models.

At minimum:

- Project
- ResearchDocument
- Source
- Script
- ScriptVersion
- Character
- VoiceProfile
- Dialogue
- Scene
- Storyboard
- Asset
- GenerationJob
- RenderJob
- Export
- ProviderUsage
- CostRecord
- MemeAsset
- Template

Use migrations.

Add appropriate foreign keys, indexes, timestamps and deletion behavior.

Do not put the entire application state into one JSON field.

Use structured JSON only for flexible provider metadata and scene configuration where appropriate.

---

# 20. API Design

Use versioned API routes.

Suggested endpoints:

Projects:

- POST /api/projects
- GET /api/projects
- GET /api/projects/{id}
- PUT /api/projects/{id}
- DELETE /api/projects/{id}

Research:

- POST /api/projects/{id}/research
- GET /api/projects/{id}/research

Scripts:

- POST /api/projects/{id}/script
- GET /api/projects/{id}/script
- PUT /api/projects/{id}/script

Characters:

- POST /api/projects/{id}/characters
- GET /api/projects/{id}/characters
- PUT /api/characters/{id}
- DELETE /api/characters/{id}

Voices:

- GET /api/voices
- POST /api/voices/preview
- POST /api/dialogues/{id}/generate-audio

Storyboard:

- POST /api/projects/{id}/storyboard
- GET /api/projects/{id}/storyboard
- PUT /api/scenes/{id}

Generation:

- POST /api/scenes/{id}/generate-visual
- POST /api/scenes/{id}/generate-video
- POST /api/scenes/{id}/generate-3d

Rendering:

- POST /api/projects/{id}/render
- GET /api/jobs/{id}
- POST /api/jobs/{id}/cancel

Providers:

- GET /api/providers/status
- GET /api/providers/capabilities

Costs:

- GET /api/projects/{id}/costs
- GET /api/costs/summary

Shorts:

- POST /api/projects/{id}/shorts
- GET /api/projects/{id}/shorts

Adapt endpoint details as needed, but keep the API consistent.

---

# 21. Testing Strategy — MANDATORY

Use:

Backend:

- pytest
- pytest-asyncio, where appropriate
- HTTPX for API testing

Frontend:

- Vitest
- React Testing Library
- Playwright for end-to-end tests

Mock external AI providers during automated tests.

Never make real paid AI API calls during normal CI test execution.

## Unit tests

Test:

- Provider registry.
- Environment configuration.
- Provider selection.
- Structured output validation.
- Script formatting.
- Scene generation.
- Dialogue ordering.
- Voice assignment.
- Asset storage.
- Cost calculations.
- Retry behavior.
- Render configuration.

## Integration tests

Test:

- Project creation to research.
- Research to script.
- Script to storyboard.
- Storyboard to dialogue.
- Dialogue to voice assignment.
- Scene generation to asset storage.
- Scene assets to rendering.
- Rendering to final export.
- Export to Shorts generation.

Use mocked AI providers.

## End-to-end tests

Scenario 1:

1. Open dashboard.
2. Create a project.
3. Enter a topic.
4. Select Hinglish.
5. Generate research.
6. Approve research.
7. Generate script.
8. Edit script.
9. Save script.
10. Reopen project.
11. Verify saved changes.

Scenario 2:

1. Create a project with three characters.
2. Assign three different voices.
3. Generate dialogue audio.
4. Verify the correct voice is used for each character.

Scenario 3:

1. Create a storyboard with image, AI video and Blender scenes.
2. Generate assets.
3. Render a short sample.
4. Verify output dimensions, duration and audio.

Scenario 4:

1. Create a long-form project.
2. Generate a vertical short.
3. Verify 9:16 output.
4. Verify subtitle presence.

Scenario 5:

1. Configure Gemini for text.
2. Configure OpenAI for storyboard.
3. Mock both providers.
4. Generate the required outputs.
5. Verify provider and model tracking.

## Edge cases

Explicitly test:

- Missing API key.
- Invalid API key.
- Unsupported model.
- Provider outage.
- Rate limit.
- Network timeout.
- Malformed JSON.
- Empty AI response.
- Incomplete research.
- Invalid source URL.
- Script in wrong language.
- Extremely long script.
- Missing character.
- Missing voice.
- Failed voice generation.
- Missing visual prompt.
- Missing reference image.
- Corrupt image.
- Corrupt audio.
- Unsupported video format.
- Blender not installed.
- FFmpeg not installed.
- Disk space exhausted.
- Interrupted rendering.
- Application restart during generation.
- Duplicate jobs.
- User cancellation.
- Budget exceeded.
- Invalid file paths.
- Scene duration mismatch.
- Missing subtitle timestamps.
- Aspect ratio mismatch.
- Partially completed projects.

For every edge case, provide an understandable error and a recovery path wherever possible.

---

# 22. Security and Data Safety

- Keep API keys server-side.
- Never return secrets to frontend.
- Validate file uploads.
- Limit file size and supported formats.
- Prevent path traversal.
- Sanitize filenames.
- Validate generated file paths.
- Restrict local filesystem operations to configured storage directories.
- Avoid executing arbitrary commands from AI-generated content.
- Treat AI output as untrusted input.
- Do not automatically publish content.
- Keep human approval before publishing.
- Maintain an audit log of important generation actions.

---

# 23. Phase-wise Implementation Roadmap

Implement in this exact order.

## Phase 0 — Repository assessment and architecture

- Inspect repository.
- Document existing functionality.
- Identify reusable code.
- Prepare architecture.
- Prepare environment configuration.
- Establish testing setup.

Do not make unnecessary code changes.

## Phase 1 — Application foundation

- Dashboard.
- Project management.
- SQLite.
- FastAPI.
- Next.js.
- Provider registry.
- Environment-based configuration.
- Basic tests.

## Phase 2 — Research and script generation

- Gemini adapter.
- OpenAI adapter.
- Research workflow.
- Source management.
- Hinglish script generation.
- Script editor.
- Version history.
- Tests.

## Phase 3 — Characters and multiple voices

- Character management.
- Dialogue structure.
- Voice provider abstraction.
- Voice library.
- Voice assignments.
- Audio generation.
- Tests.

## Phase 4 — Storyboard and scene editor

- Script segmentation.
- Scene planning.
- Visual prompts.
- Character references.
- Scene editor.
- Tests.

## Phase 5 — Visual generation

- Image provider.
- Video provider.
- AI video generation.
- Asset manager.
- Caching.
- Tests.

## Phase 6 — 3D animation and characters

- Blender integration.
- Reusable 3D templates.
- Camera movements.
- Character animation.
- Scene rendering.
- Tests.

## Phase 7 — Meme and reaction engine

- Meme library.
- Original reaction animations.
- Scene-aware suggestions.
- Asset licensing metadata.
- Tests.

## Phase 8 — Video editing and rendering

- FFmpeg.
- Audio mixing.
- Subtitles.
- Transitions.
- Rendering jobs.
- Automated quality checks.
- Tests.

## Phase 9 — Shorts and social media

- Highlight extraction.
- Vertical scene composition.
- Reframing.
- Captions.
- Metadata.
- Tests.

## Phase 10 — Final polish

- UI improvements.
- Cost dashboard.
- Provider settings.
- Error recovery.
- Full integration tests.
- Documentation.
- Production readiness review.

---

# 24. Development Execution Instructions

Do not attempt to implement all phases in one response or one coding session.

For each phase:

1. Explain the objective.
2. Inspect relevant existing files.
3. Identify required changes.
4. Implement the phase.
5. Run automated tests.
6. Fix failing tests.
7. Run the application.
8. Verify the functionality.
9. Update documentation.
10. Report completed features and remaining limitations.

At the end of each phase, provide:

- Features implemented.
- Files created or changed.
- Tests executed.
- Test results.
- Known limitations.
- Required environment variables.
- Manual steps required.
- Recommended next phase.

Do not proceed to the next phase until the current phase passes its acceptance criteria.

If credentials are missing, implement the provider adapter with mocked tests and clearly document the credentials needed for a real API test.

If a feature requires an external service, do not pretend it works when only a mock implementation exists.

---

# 25. Immediate First Task

Start with Phase 0 only.

Inspect my existing repository and report:

1. Current project structure.
2. Existing working features.
3. Existing frontend and backend architecture.
4. Existing provider integrations.
5. Existing video generation and rendering functionality.
6. Existing dependencies.
7. Missing functionality.
8. Technical problems or architectural risks.
9. Recommended changes.
10. Phase 1 implementation plan.

Then implement Phase 1 only after presenting the assessment and plan.

**Do not start Phase 2 or later until Phase 1 is fully implemented and tested.**

The ultimate goal is a personal AI production studio capable of producing high-quality, cinematic YouTube videos with multiple characters, multiple voices, 3D animations, AI-generated footage, storytelling and creative editing—with maximum automation, reasonable costs and human control over the final output.

## **My recommendations before you run it**

There are three things I would prioritize when Antigravity starts building this.

**1. Make 3D animation a first-class feature.**

Don't let the application become just a script + voiceover + image slideshow generator. Blender templates, recurring characters, camera movement and scene-level animation should be part of the architecture from the beginning.

**2. Keep voice generation independent from script generation.**

A scene should contain multiple dialogue entries, each with its own speaker and voice assignment. This is what will let you create documentary conversations, fictional stories, interviews and character-based videos.

**3. Build a small working production pipeline before expensive generation.**

My suggested order for your first usable video is:

1. **Topic → Research → Hinglish script**

   Generate and approve the content.
2. **Multiple characters → Multiple voices**

   Generate a conversation with a narrator, male character and female character.
3. **Storyboard → 3D and visual scenes**

   Start with Blender templates, generated images and a few AI video clips.
4. **Rendering → YouTube video**

   Produce one complete 3–5 minute video.
5. **Shorts → Social media**

   Repurpose the approved video into vertical clips.

**One additional point:** Gemini and OpenAI should be your interchangeable AI providers, but don't assume either one provides every capability you need. Voice, 3D rendering and specialized character animation may need separate integrations. The prompt deliberately makes those capabilities modular.

My recommendation: get Antigravity to complete Phase 0 and Phase 1 first. Once the foundation works, build the actual content-generation pipeline around one short video rather than attempting a 10-minute cinematic production immediately.