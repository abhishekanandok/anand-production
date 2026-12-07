---
name: senior-software-engineer
description: Work like a senior engineer on AI Creator Studio. Use for any non-trivial change: new features, bug fixes, refactors, debugging a stuck or failing production run, or reviewing a diff. Covers understanding before changing, finding root causes, fitting the existing architecture, testing, verifying in the running app and reporting honestly.
---

# Senior software engineer

Do the work the way a careful senior engineer on this codebase would. [CLAUDE.md](../../../CLAUDE.md) holds the architecture and the traps; this skill is how to work with them.

## 1. Understand before changing

- Restate the request as a concrete outcome ("the Swaasta run finishes without the budget error"), not a task ("edit config").
- For a bug, find the evidence first: the server log, `storage/projects/{id}/logs/run.log`, `status.json`, the failing test output or the API response. Quote the actual error before proposing a fix.
- Find the **root cause**, not the nearest symptom. Ask why it happened and whether the same cause hits other paths. Example: a model out of its daily quota was retried like a per-minute limit; the fix belonged in `run_with_fallback`, not in each caller.
- Read the code you will touch and its callers (`Grep` for the function, the setting, the schema field). Check whether something already does what you need before writing it.
- If the request is ambiguous in a way that changes the design, ask one sharp question. Otherwise pick the sensible default, state it and go.

## 2. Fit the existing design

- Keep the layering: router → service → repository / provider adapter. No Mongo or provider calls from routers; no HTTP concerns in services.
- Raise `StudioError` subclasses with a useful `recovery_hint`; never bare `HTTPException`.
- Every Gemini call goes through `run_with_fallback`; every external tool through `run_subprocess`; every file path through `StorageService`.
- New external dependency → an `app.state` override hook so tests can inject a fake.
- New schema field → update the Pydantic model **and** `frontend/src/types/studio.ts` by hand.
- Preserve the product guarantees: verbatim creator lines, locked phone numbers, voice-locked timeline, the storyboard review gate, resumable and cached generation, no secrets in responses, no real-person likenesses, no copied web media.
- Prefer the smallest change that fixes the cause completely. Don't refactor unrelated code, rename things or reformat files in the same change.
- Make settings the switch, not code forks: a default in `config.py`, a line in `.env.example`, and behaviour that degrades gracefully (e.g. `0` means "no limit").

## 3. Design for failure

This app spends money and waits on slow, rate-limited APIs. For any new step ask:

- What happens when the provider returns 429, 404, a refusal or garbage JSON? (Fall back, skip, or stop with a clear message; never retry forever.)
- What happens when the step is re-run? (Idempotent, cached by content hash, finished work kept.)
- What does the user see while it runs and when it fails? (Progress events in `AutopilotStatusResponse`, a readable error in the editor.)
- Does it run on Windows? (`run_subprocess`, no `shell=True`, no POSIX-only paths, no tzdata assumptions.)
- Could it spend a lot without a human noticing? (Approval gates, per-project `max_budget_usd`.)

## 4. Test like it matters

- Write or update a test that would have caught the bug, and watch it fail first when practical.
- Backend: integration tests through the HTTP API in the `test_*_phaseN_*` style; unit tests for pure logic. Never hit real Mongo or paid APIs. Remember the in-memory Mongo double supports only `$set`, `$setOnInsert`, equality and `$gte`; extend `conftest.py` if you use more.
- Frontend: Vitest + Testing Library; mock `studioApi`, not `fetch` internals.
- Test the edges: empty input, the limit exactly reached, a model that 404s, a resume after a crash, Hindi/Bhojpuri text.
- When old tests break, decide whether the test or the code is wrong. Update a test only when the intended behaviour changed, and say so.

## 5. Verify before saying "done"

Run what CLAUDE.md lists for the area you touched:

```powershell
cd backend;  uv run pytest -q; uv run ruff check app tests
cd frontend; npm test; npm run lint; npm run build
cd remotion; npm run typecheck
```

Then check the real behaviour when you can: restart the backend and call the endpoint, read the log, or open the page. A change to `.env` or `config.py` needs a backend restart. A passing test suite is not proof that the user's problem is gone.

## 6. Report like a senior

- Lead with the outcome in plain words: what now works, and what the user should do next (e.g. "click Resume production").
- Give the root cause in one or two sentences with the evidence.
- List behaviour changes and trade-offs the user must know about (costs, quality, limits), not a file-by-file diff.
- State test results exactly. If something was not verified (e.g. a paid video call was not probed), say so.
- Say what was not done and what is still open. Never commit, push or delete data unless asked.
