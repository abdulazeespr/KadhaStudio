"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, errorMessage } from "@/lib/api";
import { HooksPanel } from "./hooks-panel";
import { ExportPanel, RenderPanel, VoiceFootagePanel } from "./production-panels";
import { StoryboardPanel } from "./storyboard-panel";
import { TopicPanel } from "./topic-panel";
import { type ApiResult, Button, type Data, type PanelProps } from "./ui";

const POLL_MS = 2000; // UI-2

const STEPS = [
  { key: "topic", label: "Topic", Panel: TopicPanel },
  { key: "hooks", label: "Hooks", Panel: HooksPanel },
  { key: "storyboard", label: "Storyboard", Panel: StoryboardPanel },
  { key: "voice", label: "Voice & Footage", Panel: VoiceFootagePanel },
  { key: "render", label: "Render", Panel: RenderPanel },
  { key: "export", label: "Export", Panel: ExportPanel },
] as const;

type StepKey = (typeof STEPS)[number]["key"];

/** Pipeline step (API) → wizard step (UI). */
const WIZARD_STEP: Record<string, StepKey> = {
  research: "topic",
  script: "hooks",
  voiceover: "voice",
  assets: "voice",
  render: "render",
};

/** The wizard step to show for a project status (UI-1: restored from API state). */
function suggestedStep(data: Data): StepKey {
  const { status, error, current_step } = data.status;
  if (current_step) return WIZARD_STEP[current_step] ?? "topic";
  if (status === "FAILED" && error?.step) return WIZARD_STEP[error.step] ?? "topic";
  return (
    { DRAFT: "topic", RESEARCHED: "topic", SCRIPTED: "storyboard", VOICED: "voice", ASSEMBLED: "render", RENDERED: "export" } as const
  )[status as "DRAFT"] ?? "topic";
}

async function load(id: string): Promise<Data> {
  const path = { params: { path: { project_id: id } } };
  const [project, status, topics, hooks, script] = await Promise.all([
    api.GET("/api/v1/projects/{project_id}", path),
    api.GET("/api/v1/projects/{project_id}/status", path),
    api.GET("/api/v1/projects/{project_id}/topics", path),
    api.GET("/api/v1/projects/{project_id}/hooks", path),
    api.GET("/api/v1/projects/{project_id}/script", path),
  ]);
  if (!project.data) throw new Error(errorMessage(project.error));
  if (!status.data) throw new Error(errorMessage(status.error));
  return {
    project: project.data,
    status: status.data,
    topics: topics.data ?? [],
    hooks: hooks.data ?? [],
    script: script.data ?? null, // 409 until the first script exists
  };
}

const STATE_STYLE: Record<string, string> = {
  pending: "bg-neutral-100 text-neutral-600",
  running: "bg-amber-100 text-amber-800",
  succeeded: "bg-green-100 text-green-800",
  failed: "bg-red-100 text-red-800",
};

/** UI-1: single-page wizard; UI-2: status polling with Retry. */
export function ProjectView({ id }: { id: string }) {
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [active, setActive] = useState<StepKey | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const lastStatus = useRef<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const next = await load(id);
      setData(next);
      // Follow the pipeline when its status moves; otherwise keep the user's choice.
      const key = `${next.status.status}/${next.status.current_step ?? ""}`;
      if (key !== lastStatus.current) {
        lastStatus.current = key;
        setActive(suggestedStep(next));
      }
      if (timer.current) clearTimeout(timer.current);
      if (next.status.current_step) timer.current = setTimeout(refresh, POLL_MS);
    } catch (e) {
      setError(errorMessage(e));
    }
  }, [id]);

  useEffect(() => {
    void refresh();
    return () => {
      if (timer.current) clearTimeout(timer.current);
    };
  }, [refresh]);

  const act = useCallback(
    async (request: () => Promise<ApiResult>): Promise<boolean> => {
      setBusy(true);
      setError(null);
      try {
        const { error, response } = await request();
        if (!response.ok) setError(errorMessage(error));
        await refresh();
        // Steps run in the background: poll even if the status has not moved yet.
        if (response.status === 202) {
          if (timer.current) clearTimeout(timer.current);
          timer.current = setTimeout(refresh, POLL_MS);
        }
        return response.ok;
      } catch (e) {
        setError(errorMessage(e));
        return false;
      } finally {
        setBusy(false);
      }
    },
    [refresh],
  );

  if (!data || !active) {
    return error ? <p className="text-red-700">{error}</p> : <p className="text-neutral-500">Loading…</p>;
  }

  const { project, status } = data;
  const running = status.current_step;
  const panelProps: PanelProps = {
    id,
    data,
    busy,
    locked: running !== null || status.status === "FAILED",
    act,
  };
  const { Panel } = STEPS.find((s) => s.key === active) ?? STEPS[0];

  return (
    <div className="space-y-6">
      <header className="space-y-2">
        <h1 className="text-2xl font-bold">{project.title}</h1>
        <p className="text-sm text-neutral-600">
          {project.topic_input ? <>Topic: {project.topic_input} · </> : null}
          {project.language} · {project.target_seconds} s · <strong>{status.status}</strong>
          {running && <span className="ml-2 animate-pulse text-amber-700">running: {running}…</span>}
        </p>
        <ol className="flex flex-wrap gap-2 text-xs" aria-label="Pipeline steps">
          {status.steps.map((s) => (
            <li key={s.name} className={`rounded px-2 py-0.5 ${STATE_STYLE[s.state] ?? ""}`}>
              {s.name}: {s.state}
              {s.progress && ` (${s.progress.done}/${s.progress.total})`}
            </li>
          ))}
        </ol>
        {status.error && (
          <div role="alert" className="flex flex-wrap items-center justify-between gap-2 rounded border border-red-200 bg-red-50 p-2 text-sm text-red-800">
            <span>
              {status.error.step} failed ({status.error.code}): {status.error.message}
            </span>
            <Button
              disabled={busy}
              onClick={() => act(() => api.POST("/api/v1/projects/{project_id}/retry", { params: { path: { project_id: id } } }))}
            >
              Retry {status.error.step}
            </Button>
          </div>
        )}
        {error && (
          <p role="alert" className="text-sm text-red-700">
            {error}
          </p>
        )}
      </header>

      <nav aria-label="Wizard steps">
        <ol className="flex flex-wrap gap-1 border-b border-neutral-200">
          {STEPS.map((step, i) => (
            <li key={step.key}>
              <button
                type="button"
                aria-current={active === step.key ? "step" : undefined}
                onClick={() => setActive(step.key)}
                className={`rounded-t px-3 py-2 text-sm focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 ${
                  active === step.key ? "border border-b-0 border-neutral-200 bg-white font-semibold" : "text-neutral-600 hover:text-neutral-900"
                }`}
              >
                {i + 1}. {step.label}
              </button>
            </li>
          ))}
        </ol>
      </nav>

      <Panel {...panelProps} />
    </div>
  );
}
