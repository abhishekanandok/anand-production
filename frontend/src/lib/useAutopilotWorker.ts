"use client";

import { useEffect, useRef } from "react";
import { studioApi } from "@/lib/api";
import type { AutopilotStatusResponse } from "@/types/studio";

interface UseAutopilotWorkerOptions {
  projectId?: string | null;
  enabled: boolean;
  onStatus: (status: AutopilotStatusResponse) => void;
  onSnapshot?: (items: AutopilotStatusResponse[]) => void;
}

/**
 * Offloads Autopilot SSE progress streaming to a Web Worker so the main UI
 * avoids repeated setInterval HTTP polling requests.
 */
export function useAutopilotWorker({
  projectId,
  enabled,
  onStatus,
  onSnapshot,
}: UseAutopilotWorkerOptions): void {
  const onStatusRef = useRef(onStatus);
  const onSnapshotRef = useRef(onSnapshot);

  useEffect(() => {
    onStatusRef.current = onStatus;
    onSnapshotRef.current = onSnapshot;
  }, [onStatus, onSnapshot]);

  useEffect(() => {
    if (!enabled) return;
    if (typeof Worker === "undefined" || typeof EventSource === "undefined") {
      return;
    }

    const worker = new Worker(
      new URL("../workers/autopilot.worker.ts", import.meta.url),
      { type: "module" }
    );

    worker.onmessage = (evt: MessageEvent) => {
      const msg = evt.data;
      if (!msg) return;
      if (msg.type === "project_status" && msg.payload) {
        onStatusRef.current(msg.payload as AutopilotStatusResponse);
      } else if (msg.type === "global_snapshot" && Array.isArray(msg.payload)) {
        onSnapshotRef.current?.(msg.payload as AutopilotStatusResponse[]);
      }
    };

    worker.postMessage({
      type: "subscribe",
      streamUrl: studioApi.getAutopilotStreamUrl(projectId),
      mode: projectId ? "project" : "global",
    });

    return () => {
      worker.postMessage({ type: "stop" });
      worker.terminate();
    };
  }, [projectId, enabled]);
}
