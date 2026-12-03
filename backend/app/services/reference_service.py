"""Reference video ingestion, metadata extraction, transcription, scene boundaries, and sampling."""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

from app.config import Settings
from app.core.artifacts import write_json_atomic
from app.core.exceptions import ProviderExecutionError, StudioError
from app.core.storage import StorageService, sanitize_filename
from app.providers.ffmpeg.scene_detector import (
    ReferenceMediaEngine,
    SubprocessReferenceMediaEngine,
)
from app.providers.transcription.adapters import build_transcription_adapter
from app.repositories.reference_repo import ReferenceRepository
from app.schemas.reference import (
    ReferenceCollectionCreate,
    ReferenceCollectionResponse,
    ReferenceImportUrlRequest,
    ReferenceMetadataUpdateRequest,
    ReferenceProcessingStatus,
    ReferenceProcessRequest,
    ReferenceSceneListResponse,
    ReferenceSceneRecord,
    ReferenceSourceType,
    ReferenceTechnicalMetadata,
    ReferenceTranscriptSegment,
    ReferenceVideoListResponse,
    ReferenceVideoResponse,
)

logger = logging.getLogger(__name__)

ALLOWED_VIDEO_EXTENSIONS = frozenset({".mp4", ".mov", ".webm", ".mkv", ".m4v"})

_REF_TASKS: dict[str, asyncio.Task[None]] = {}
_REF_SUBSCRIBERS: dict[str, set[asyncio.Queue[ReferenceVideoResponse]]] = {}


def _validation_error(
    message: str, *, code: str = "VALIDATION_ERROR", recovery_hint: str | None = None
) -> StudioError:
    return StudioError(
        message, code=code, status_code=422, recovery_hint=recovery_hint
    )


def _is_unsafe_host(hostname: str) -> bool:
    host = (hostname or "").strip().lower()
    if host in {"localhost", "127.0.0.1", "0.0.0.0", "::1"} or host.endswith(".local"):
        return True
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
    except ValueError:
        return False


class ReferenceService:
    """Manages Reference Learning Studio ingestion, scene breakdown, and async progress streaming."""

    def __init__(
        self,
        *,
        settings: Settings,
        storage: StorageService,
        repo: ReferenceRepository,
        media_engine: ReferenceMediaEngine | None = None,
        transcription_adapter_factory: Any = None,
        url_downloader: Callable[[str, Path, int], Awaitable[str]] | None = None,
    ) -> None:
        self._settings = settings
        self._storage = storage
        self._repo = repo
        self._media = media_engine or SubprocessReferenceMediaEngine(settings)
        self._transcription_factory = transcription_adapter_factory
        self._url_downloader = url_downloader

    # --- SSE Subscribers ---

    @asynccontextmanager
    async def subscribe_updates(
        self, reference_id: str
    ) -> AsyncIterator[asyncio.Queue[ReferenceVideoResponse]]:
        q: asyncio.Queue[ReferenceVideoResponse] = asyncio.Queue(maxsize=32)
        _REF_SUBSCRIBERS.setdefault(reference_id, set()).add(q)
        try:
            yield q
        finally:
            subs = _REF_SUBSCRIBERS.get(reference_id)
            if subs is not None:
                subs.discard(q)
                if not subs:
                    _REF_SUBSCRIBERS.pop(reference_id, None)

    def _notify(self, doc: dict[str, Any]) -> ReferenceVideoResponse:
        resp = self._to_video_response(doc)
        ref_dir = self._storage.ensure_reference_dir(resp.id)
        try:
            write_json_atomic(ref_dir / "status.json", resp.model_dump(mode="json"))
        except Exception:
            pass
        for q in list(_REF_SUBSCRIBERS.get(resp.id, ())):
            if q.full():
                try:
                    q.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                q.put_nowait(resp)
            except asyncio.QueueFull:
                pass
        return resp

    def _to_video_response(self, doc: dict[str, Any]) -> ReferenceVideoResponse:
        tech = ReferenceTechnicalMetadata(**(doc.get("technical_metadata") or {}))
        segs = [
            ReferenceTranscriptSegment(**s)
            for s in (doc.get("transcript_segments") or [])
        ]
        return ReferenceVideoResponse(
            id=doc["id"],
            name=doc["name"],
            description=doc.get("description") or "",
            collection_id=doc.get("collection_id"),
            source_type=ReferenceSourceType(doc["source_type"]),
            source_url=doc.get("source_url"),
            source_filename=doc["source_filename"],
            status=ReferenceProcessingStatus(doc["status"]),
            progress_pct=int(doc.get("progress_pct") or 0),
            current_step=str(doc.get("current_step") or "queued"),
            detail=str(doc.get("detail") or ""),
            technical_metadata=tech,
            transcript_text=str(doc.get("transcript_text") or ""),
            transcript_segments=segs,
            scene_count=int(doc.get("scene_count") or 0),
            keyframe_count=int(doc.get("keyframe_count") or 0),
            analysis_artifact_path=doc.get("analysis_artifact_path"),
            error_message=doc.get("error_message"),
            recent_logs=list(doc.get("recent_logs") or []),
            created_at=doc["created_at"],
            updated_at=doc["updated_at"],
        )

    def _to_scene_record(self, doc: dict[str, Any]) -> ReferenceSceneRecord:
        ref_id = doc["reference_id"]
        kf_path = doc.get("keyframe_path")
        clip_path = doc.get("clip_path")
        sampled = list(doc.get("sampled_frame_paths") or [])
        return ReferenceSceneRecord(
            id=doc["id"],
            reference_id=ref_id,
            scene_index=int(doc["scene_index"]),
            start_seconds=float(doc["start_seconds"]),
            end_seconds=float(doc["end_seconds"]),
            duration_seconds=float(doc["duration_seconds"]),
            motion_score=float(doc.get("motion_score") or 0.0),
            needs_temporal_analysis=bool(doc.get("needs_temporal_analysis", False)),
            keyframe_path=kf_path,
            keyframe_url=(
                f"/api/v1/references/{ref_id}/files/frames/{Path(kf_path).name}"
                if kf_path
                else None
            ),
            sampled_frame_paths=sampled,
            sampled_frame_urls=[
                f"/api/v1/references/{ref_id}/files/frames/{Path(p).name}" for p in sampled
            ],
            clip_path=clip_path,
            clip_url=(
                f"/api/v1/references/{ref_id}/files/clips/{Path(clip_path).name}"
                if clip_path
                else None
            ),
            transcript_excerpt=str(doc.get("transcript_excerpt") or ""),
            analysis=doc.get("analysis"),
        )

    # --- Collections ---

    async def create_collection(
        self, payload: ReferenceCollectionCreate
    ) -> ReferenceCollectionResponse:
        doc = await self._repo.create_collection(
            name=payload.name, description=payload.description
        )
        return ReferenceCollectionResponse(**doc, reference_count=0)

    async def list_collections(self) -> list[ReferenceCollectionResponse]:
        docs = await self._repo.list_collections()
        return [ReferenceCollectionResponse(**d) for d in docs]

    # --- Reference CRUD & Ingestion ---

    async def list_references(
        self, *, collection_id: str | None = None, query: str | None = None
    ) -> ReferenceVideoListResponse:
        docs = await self._repo.list_videos(collection_id=collection_id, query=query)
        return ReferenceVideoListResponse(
            items=[self._to_video_response(d) for d in docs],
            total=len(docs),
        )

    async def get_reference(self, reference_id: str) -> ReferenceVideoResponse:
        doc = await self._repo.get_video(reference_id)
        return self._to_video_response(doc)

    async def update_reference(
        self, reference_id: str, payload: ReferenceMetadataUpdateRequest
    ) -> ReferenceVideoResponse:
        if payload.collection_id:
            await self._repo.get_collection(payload.collection_id)
        updates = payload.model_dump(exclude_unset=True)
        doc = await self._repo.update_video(reference_id, updates)
        return self._notify(doc)

    async def delete_reference(self, reference_id: str) -> None:
        task = _REF_TASKS.pop(reference_id, None)
        if task and not task.done():
            task.cancel()
        await self._repo.delete_video(reference_id)
        self._storage.delete_reference_dir(reference_id)

    async def list_scenes(self, reference_id: str) -> ReferenceSceneListResponse:
        await self._repo.get_video(reference_id)
        docs = await self._repo.list_scenes(reference_id)
        items = [self._to_scene_record(d) for d in docs]
        return ReferenceSceneListResponse(reference_id=reference_id, items=items, total=len(items))

    async def ingest_upload(
        self,
        *,
        filename: str,
        file_bytes: bytes,
        name: str,
        description: str = "",
        collection_id: str | None = None,
        auto_process: bool = True,
        run_synchronously: bool = False,
    ) -> ReferenceVideoResponse:
        if collection_id:
            await self._repo.get_collection(collection_id)
        if not file_bytes:
            raise _validation_error("Uploaded reference video file is empty.", code="EMPTY_FILE")
        max_bytes = int(self._settings.max_upload_mb) * 1024 * 1024
        if len(file_bytes) > max_bytes:
            raise _validation_error(
                f"Reference video exceeds MAX_UPLOAD_MB ({self._settings.max_upload_mb} MB).",
                code="FILE_TOO_LARGE",
            )
        ext = Path(filename or "reference.mp4").suffix.lower() or ".mp4"
        if ext not in ALLOWED_VIDEO_EXTENSIONS:
            raise _validation_error(
                f"Unsupported video format '{ext}'. Allowed: {', '.join(sorted(ALLOWED_VIDEO_EXTENSIONS))}.",
                code="UNSUPPORTED_VIDEO_FORMAT",
            )

        ref_id = str(uuid.uuid4())
        ref_dir = self._storage.ensure_reference_dir(ref_id)
        safe_name = sanitize_filename(Path(filename).stem or "reference") + ext
        dest_path = ref_dir / "source" / safe_name
        dest_path.write_bytes(file_bytes)
        rel_source = str(dest_path.relative_to(self._storage.root.parent))

        doc = await self._repo.create_video(
            {
                "id": ref_id,
                "name": name.strip(),
                "description": description.strip(),
                "collection_id": collection_id,
                "source_type": ReferenceSourceType.UPLOAD.value,
                "source_url": None,
                "source_filename": safe_name,
                "source_file_path": rel_source,
                "status": ReferenceProcessingStatus.PENDING.value,
                "progress_pct": 5 if auto_process else 0,
                "current_step": "queued" if auto_process else "uploaded",
                "detail": "Uploaded reference video; queued for metadata & scene extraction.",
                "technical_metadata": {"file_size_bytes": len(file_bytes)},
                "recent_logs": [f"{datetime.now(UTC).strftime('%H:%M:%S')} · Uploaded {safe_name}"],
            }
        )
        resp = self._notify(doc)
        if auto_process:
            return await self.start_processing(
                ref_id,
                ReferenceProcessRequest(run_synchronously=run_synchronously),
            )
        return resp

    async def _default_download_url(self, url: str, dest_dir: Path, max_bytes: int) -> str:
        parsed = urlparse(url.strip())
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise _validation_error("Reference URL must be a valid http:// or https:// URL.", code="INVALID_URL")
        if _is_unsafe_host(parsed.hostname):
            raise _validation_error("Local/private network reference URLs are blocked.", code="UNSAFE_URL")

        raw_name = Path(parsed.path).name or "reference.mp4"
        ext = Path(raw_name).suffix.lower()
        if ext not in ALLOWED_VIDEO_EXTENSIONS:
            ext = ".mp4"
        safe_name = sanitize_filename(Path(raw_name).stem or "reference") + ext
        target = dest_dir / safe_name

        try:
            async with httpx.AsyncClient(follow_redirects=True, timeout=float(self._settings.request_timeout_seconds)) as client:
                async with client.stream("GET", url) as resp:
                    if resp.status_code >= 400:
                        raise ProviderExecutionError(
                            f"Failed to download reference URL (HTTP {resp.status_code}).",
                            code="URL_DOWNLOAD_FAILED",
                            status_code=422,
                        )
                    ctype = (resp.headers.get("content-type") or "").lower()
                    if "text/html" in ctype:
                        raise _validation_error(
                            "URL points to a webpage instead of a direct video stream.",
                            code="DIRECT_VIDEO_URL_REQUIRED",
                            recovery_hint="Provide a direct MP4/WebM/MOV media URL or upload the video file.",
                        )
                    total = 0
                    with open(target, "wb") as fh:
                        async for chunk in resp.aiter_bytes(chunk_size=65536):
                            total += len(chunk)
                            if total > max_bytes:
                                target.unlink(missing_ok=True)
                                raise _validation_error(
                                    f"Downloaded video exceeds MAX_UPLOAD_MB ({self._settings.max_upload_mb} MB).",
                                    code="FILE_TOO_LARGE",
                                )
                            fh.write(chunk)
        except (StudioError, ProviderExecutionError):
            raise
        except httpx.HTTPError as exc:
            raise ProviderExecutionError(
                f"Reference URL download error: {type(exc).__name__}",
                code="URL_DOWNLOAD_FAILED",
                status_code=502,
            ) from exc

        return str(target)

    async def ingest_from_url(self, payload: ReferenceImportUrlRequest) -> ReferenceVideoResponse:
        if payload.collection_id:
            await self._repo.get_collection(payload.collection_id)

        ref_id = str(uuid.uuid4())
        ref_dir = self._storage.ensure_reference_dir(ref_id)
        max_bytes = int(self._settings.max_upload_mb) * 1024 * 1024

        try:
            if self._url_downloader is not None:
                downloaded = Path(await self._url_downloader(payload.url, ref_dir / "source", max_bytes))
            else:
                downloaded = Path(
                    await self._default_download_url(payload.url, ref_dir / "source", max_bytes)
                )
        except Exception:
            self._storage.delete_reference_dir(ref_id)
            raise

        rel_source = str(downloaded.relative_to(self._storage.root.parent))
        doc = await self._repo.create_video(
            {
                "id": ref_id,
                "name": payload.name.strip(),
                "description": payload.description.strip(),
                "collection_id": payload.collection_id,
                "source_type": ReferenceSourceType.URL.value,
                "source_url": payload.url.strip(),
                "source_filename": downloaded.name,
                "source_file_path": rel_source,
                "status": ReferenceProcessingStatus.PENDING.value,
                "progress_pct": 5 if payload.auto_process else 0,
                "current_step": "queued" if payload.auto_process else "imported",
                "detail": f"Imported {downloaded.name} from URL.",
                "technical_metadata": {
                    "file_size_bytes": downloaded.stat().st_size if downloaded.exists() else 0
                },
                "recent_logs": [
                    f"{datetime.now(UTC).strftime('%H:%M:%S')} · Imported from URL ({downloaded.name})"
                ],
            }
        )
        resp = self._notify(doc)
        if payload.auto_process:
            return await self.start_processing(
                ref_id,
                ReferenceProcessRequest(run_synchronously=payload.run_synchronously),
            )
        return resp

    async def start_processing(
        self, reference_id: str, payload: ReferenceProcessRequest | None = None
    ) -> ReferenceVideoResponse:
        req = payload or ReferenceProcessRequest()
        doc = await self._repo.get_video(reference_id)
        existing = _REF_TASKS.get(reference_id)
        if existing and not existing.done():
            return self._to_video_response(doc)

        updated = await self._repo.update_video(
            reference_id,
            {
                "status": ReferenceProcessingStatus.PROCESSING.value,
                "progress_pct": 10,
                "current_step": "extracting_metadata",
                "detail": "Inspecting video streams, resolution, FPS & audio via FFprobe...",
                "error_message": None,
            },
        )
        self._notify(updated)

        if req.run_synchronously:
            await self._process_reference(reference_id, req)
            return await self.get_reference(reference_id)

        task = asyncio.create_task(self._process_reference(reference_id, req))
        _REF_TASKS[reference_id] = task
        task.add_done_callback(lambda _t: _REF_TASKS.pop(reference_id, None))
        return self._to_video_response(updated)

    async def _append_step(
        self,
        reference_id: str,
        *,
        status: ReferenceProcessingStatus | None = None,
        progress_pct: int,
        step: str,
        detail: str,
        extra: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        cur = await self._repo.get_video(reference_id)
        logs = list(cur.get("recent_logs") or [])
        logs.append(f"{datetime.now(UTC).strftime('%H:%M:%S')} · {detail}")
        updates: dict[str, Any] = {
            "progress_pct": max(0, min(100, progress_pct)),
            "current_step": step,
            "detail": detail,
            "recent_logs": logs[-15:],
            **(extra or {}),
        }
        if status is not None:
            updates["status"] = status.value
        doc = await self._repo.update_video(reference_id, updates)
        self._notify(doc)
        return doc

    async def _process_reference(
        self, reference_id: str, req: ReferenceProcessRequest
    ) -> None:
        ref_dir = self._storage.ensure_reference_dir(reference_id)
        try:
            doc = await self._repo.get_video(reference_id)
            rel_src = doc.get("source_file_path")
            src_path = (
                Path(rel_src)
                if rel_src and Path(rel_src).is_absolute()
                else self._storage.root.parent / str(rel_src)
            )
            if not src_path.exists():
                raise _validation_error("Source reference video file is missing on disk.", code="SOURCE_MISSING")

            # 1. Extract Metadata & Audio
            meta = await self._media.extract_metadata(src_path)
            audio_wav: Path | None = None
            if meta.has_audio:
                audio_wav = await self._media.extract_audio_track(
                    src_path, ref_dir / "audio" / "track.wav"
                )

            await self._append_step(
                reference_id,
                progress_pct=30,
                step="transcribing",
                detail=(
                    f"Metadata: {meta.width}x{meta.height} @ {meta.fps}fps ({meta.duration_seconds:.1f}s)."
                ),
                extra={"technical_metadata": meta.model_dump(mode="json")},
            )

            # 2. Optional Transcription & Dialogue Timestamps
            transcript_text = ""
            transcript_segments: list[ReferenceTranscriptSegment] = []
            if req.transcribe_audio and audio_wav is not None:
                try:
                    adapter = (
                        self._transcription_factory(self._settings.transcription_provider)
                        if self._transcription_factory is not None
                        else build_transcription_adapter(self._settings)
                    )
                    tr = await adapter.transcribe_with_words(
                        audio_path=audio_wav,
                        model=self._settings.transcription_model,
                        timeout_seconds=self._settings.request_timeout_seconds,
                    )
                    transcript_text = tr.text or ""
                    for seg in tr.segments or []:
                        transcript_segments.append(
                            ReferenceTranscriptSegment(
                                start_seconds=round(float(seg.start), 3),
                                end_seconds=round(float(seg.end), 3),
                                text=seg.text,
                                word_count=len(seg.words or []),
                            )
                        )
                    if not transcript_segments and transcript_text:
                        transcript_segments.append(
                            ReferenceTranscriptSegment(
                                start_seconds=0.0,
                                end_seconds=max(0.5, tr.duration_seconds or meta.duration_seconds),
                                text=transcript_text,
                                word_count=len(tr.words or []),
                            )
                        )
                except Exception as exc:
                    logger.warning("[Reference %s] Transcription skipped: %s", reference_id[:8], exc)

            # 3. Scene Boundary Detection
            await self._append_step(
                reference_id,
                progress_pct=55,
                step="detecting_scenes",
                detail="Detecting shot boundaries and scene pacing...",
                extra={
                    "transcript_text": transcript_text,
                    "transcript_segments": [s.model_dump(mode="json") for s in transcript_segments],
                },
            )
            spans = await self._media.detect_scenes(
                src_path, meta.duration_seconds, threshold=req.scene_threshold
            )

            # 4. Intelligent Keyframe & Motion Clip Sampling
            await self._append_step(
                reference_id,
                progress_pct=78,
                step="sampling_keyframes",
                detail=f"Extracting keyframes & selective temporal clips across {len(spans)} scene(s)...",
            )
            sampled_media = await self._media.sample_scene_media(
                video_path=src_path,
                scenes=spans,
                frames_dir=ref_dir / "frames",
                clips_dir=ref_dir / "clips",
                max_extra_frames_per_scene=req.max_extra_frames_per_scene,
            )
            media_by_idx = {m.scene_index: m for m in sampled_media}

            scene_docs: list[dict[str, Any]] = []
            total_keyframes = 0
            for span in spans:
                sm = media_by_idx.get(span.scene_index)
                kf_rel = (
                    str(sm.keyframe_path.relative_to(self._storage.root.parent))
                    if sm and sm.keyframe_path
                    else None
                )
                extra_rels = [
                    str(p.relative_to(self._storage.root.parent))
                    for p in (sm.sampled_frame_paths if sm else [])
                ]
                clip_rel = (
                    str(sm.clip_path.relative_to(self._storage.root.parent))
                    if sm and sm.clip_path
                    else None
                )
                total_keyframes += (1 if kf_rel else 0) + len(extra_rels)

                overlapping = [
                    seg.text
                    for seg in transcript_segments
                    if seg.end_seconds >= span.start_seconds and seg.start_seconds <= span.end_seconds
                ]
                scene_docs.append(
                    {
                        "id": str(uuid.uuid4()),
                        "reference_id": reference_id,
                        "scene_index": span.scene_index,
                        "start_seconds": span.start_seconds,
                        "end_seconds": span.end_seconds,
                        "duration_seconds": span.duration_seconds,
                        "motion_score": span.motion_score,
                        "needs_temporal_analysis": span.needs_temporal_analysis,
                        "keyframe_path": kf_rel,
                        "sampled_frame_paths": extra_rels,
                        "clip_path": clip_rel,
                        "transcript_excerpt": " ".join(overlapping).strip(),
                        "analysis": None,
                    }
                )

            saved_scenes = await self._repo.replace_scenes(reference_id, scene_docs)
            write_json_atomic(
                ref_dir / "scenes.json",
                {
                    "reference_id": reference_id,
                    "technical_metadata": meta.model_dump(mode="json"),
                    "scenes": saved_scenes,
                },
            )
            await self._append_step(
                reference_id,
                status=ReferenceProcessingStatus.INGESTED,
                progress_pct=100,
                step="ingested",
                detail=f"Extracted {len(saved_scenes)} scene(s) and {total_keyframes} keyframe(s).",
                extra={
                    "scene_count": len(saved_scenes),
                    "keyframe_count": total_keyframes,
                },
            )
        except Exception as exc:
            logger.exception("[Reference %s] Processing failed", reference_id[:8])
            await self._append_step(
                reference_id,
                status=ReferenceProcessingStatus.FAILED,
                progress_pct=100,
                step="failed",
                detail=f"Processing failed: {str(exc)[:200]}",
                extra={"error_message": str(exc)},
            )
