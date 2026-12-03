/// <reference lib="webworker" />

type StartMessage = {
  type: "subscribe";
  streamUrl: string;
  mode: "project" | "global";
};

type StopMessage = {
  type: "stop";
};

let source: EventSource | null = null;
let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
let activeConfig: StartMessage | null = null;
let closedManually = false;

function cleanupSource(): void {
  if (reconnectTimer !== null) {
    clearTimeout(reconnectTimer);
    reconnectTimer = null;
  }
  if (source) {
    source.close();
    source = null;
  }
}

function connect(cfg: StartMessage): void {
  cleanupSource();
  closedManually = false;
  activeConfig = cfg;

  const es = new EventSource(cfg.streamUrl);
  source = es;

  if (cfg.mode === "project") {
    es.onmessage = (evt) => {
      try {
        const data = JSON.parse(evt.data);
        self.postMessage({ type: "project_status", payload: data });
        if (
          data?.status === "completed" ||
          data?.status === "failed" ||
          data?.status === "idle"
        ) {
          closedManually = true;
          cleanupSource();
        }
      } catch {
        // ignore malformed event payload
      }
    };
  } else {
    es.addEventListener("snapshot", (evt) => {
      try {
        const items = JSON.parse((evt as MessageEvent).data);
        self.postMessage({ type: "global_snapshot", payload: items });
      } catch {
        // ignore malformed snapshot
      }
    });
    es.addEventListener("update", (evt) => {
      try {
        const item = JSON.parse((evt as MessageEvent).data);
        self.postMessage({ type: "project_status", payload: item });
      } catch {
        // ignore malformed update
      }
    });
  }

  es.onerror = () => {
    cleanupSource();
    if (!closedManually && activeConfig) {
      reconnectTimer = setTimeout(() => {
        if (activeConfig && !closedManually) {
          connect(activeConfig);
        }
      }, 3000);
    }
  };
}

self.onmessage = (evt: MessageEvent<StartMessage | StopMessage>) => {
  const msg = evt.data;
  if (!msg) return;
  if (msg.type === "stop") {
    closedManually = true;
    activeConfig = null;
    cleanupSource();
    return;
  }
  if (msg.type === "subscribe") {
    connect(msg);
  }
};
