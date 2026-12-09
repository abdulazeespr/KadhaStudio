"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  api,
  errorMessage,
  type Hook,
  type ProjectDetail,
  type ProjectStatus,
  type Script,
  type Topic,
} from "@/lib/api";

const POLL_MS = 2000;

type Data = {
  project: ProjectDetail;
  status: ProjectStatus;
  topics: Topic[];
  hooks: Hook[];
  script: Script | null;
};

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

/** Research → pick a topic → hooks and script (RES-1..6, SCR-1..4). */
export function ProjectView({ id }: { id: string }) {
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const refresh = useCallback(async () => {
    try {
      const next = await load(id);
      setData(next);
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

  /** Run a request; on success refresh and keep polling while a step is running. */
  async function act(request: () => Promise<{ error?: unknown; response: Response }>) {
    setBusy(true);
    setError(null);
    try {
      const { error, response } = await request();
      if (!response.ok) setError(errorMessage(error));
      await refresh();
      // Steps run in the background: poll at least once even if the status was not yet updated.
      if (response.status === 202) timer.current = setTimeout(refresh, POLL_MS);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  if (!data) {
    return error ? <p className="text-red-700">{error}</p> : <p className="text-neutral-500">Loading…</p>;
  }

  const { project, status, topics, hooks, script } = data;
  const path = { path: { project_id: id } };
  const running = status.current_step;
  const disabled = busy || running !== null || status.status === "FAILED";
  const canScript = project.selected_topic_id !== null || project.topic_input !== null;

  return (
    <div className="space-y-8">
      <header className="space-y-2">
        <h1 className="text-2xl font-bold">{project.title}</h1>
        <p className="text-sm text-neutral-600">
          {project.topic_input ? <>Topic: {project.topic_input} · </> : null}
          {project.language} · {project.target_seconds} s · <strong>{status.status}</strong>
          {running && <span className="ml-2 animate-pulse text-amber-700">running: {running}…</span>}
        </p>
        <ol className="flex flex-wrap gap-2 text-xs">
          {status.steps.map((s) => (
            <li key={s.name} className={`rounded px-2 py-0.5 ${STEP_STYLE[s.state] ?? ""}`}>
              {s.name}: {s.state}
            </li>
          ))}
        </ol>
        {status.error && (
          <p className="rounded border border-red-200 bg-red-50 p-2 text-sm text-red-800">
            {status.error.step} failed ({status.error.code}): {status.error.message}
          </p>
        )}
        {error && <p className="text-sm text-red-700">{error}</p>}
      </header>

      <Section title="1. Research ideas">
        <div className="flex flex-wrap gap-2">
          <Button
            disabled={disabled}
            onClick={() =>
              act(() => api.POST("/api/v1/projects/{project_id}/research", { params: path, body: {} }))
            }
          >
            {topics.length ? "Research again" : project.topic_input ? "Research this topic" : "Explore ideas"}
          </Button>
          {topics.length > 0 && (
            <Button
              disabled={disabled}
              onClick={() =>
                act(() =>
                  api.POST("/api/v1/projects/{project_id}/research", {
                    params: path,
                    body: { exclude_titles: topics.filter((t) => !t.is_custom).map((t) => t.title).slice(0, 50) },
                  }),
                )
              }
            >
              More ideas
            </Button>
          )}
        </div>
        {status.research && status.research.queries_run.length > 0 && (
          <p className="text-xs text-neutral-500">Searched: {status.research.queries_run.join(" · ")}</p>
        )}
        <ul className="space-y-2">
          {topics.map((t) => {
            const selected = t.id === project.selected_topic_id;
            return (
              <li
                key={t.id}
                className={`rounded border p-3 ${selected ? "border-neutral-900 bg-white" : "border-neutral-200 bg-white"}`}
              >
                <div className="flex items-start justify-between gap-4">
                  <div className="space-y-1">
                    <p className="font-medium">
                      {t.title} {t.is_custom && <span className="text-xs text-neutral-500">(custom)</span>}
                    </p>
                    {t.angle && <p className="text-sm text-neutral-700">{t.angle}</p>}
                    {t.rationale && <p className="text-xs text-neutral-500">{t.rationale}</p>}
                    {t.sources.length > 0 && (
                      <p className="text-xs">
                        {t.sources.map((s) => (
                          <a
                            key={s.url}
                            href={s.url}
                            target="_blank"
                            rel="noreferrer"
                            className="mr-3 text-blue-700 hover:underline"
                          >
                            {s.title}
                          </a>
                        ))}
                      </p>
                    )}
                  </div>
                  {selected ? (
                    <span className="text-sm font-semibold">Selected</span>
                  ) : (
                    <Button
                      disabled={busy}
                      onClick={() =>
                        act(() =>
                          api.POST("/api/v1/projects/{project_id}/topics/select", {
                            params: path,
                            body: { topic_id: t.id },
                          }),
                        )
                      }
                    >
                      Use
                    </Button>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
        <InlineForm
          label="Or write your own topic"
          maxLength={500}
          disabled={busy}
          submit="Use topic"
          onSubmit={(text) =>
            act(() =>
              api.POST("/api/v1/projects/{project_id}/topics/select", {
                params: path,
                body: { custom_topic: text },
              }),
            )
          }
        />
      </Section>

      <Section title="2. Hooks and script">
        <Button
          disabled={disabled || !canScript}
          onClick={() => act(() => api.POST("/api/v1/projects/{project_id}/script", { params: path }))}
        >
          {script ? "Write a new script" : "Write hooks and script"}
        </Button>
        {!canScript && <p className="text-sm text-neutral-500">Pick or write a topic first.</p>}
        {hooks.length > 0 && (
          <ul className="space-y-2">
            {hooks.map((h) => (
              <HookRow
                key={h.id}
                hook={h}
                selected={h.id === project.selected_hook_id}
                disabled={busy || running !== null}
                onSelect={(customText) =>
                  act(() =>
                    api.POST("/api/v1/projects/{project_id}/hooks/select", {
                      params: path,
                      body: { hook_id: h.id, custom_text: customText },
                    }),
                  )
                }
              />
            ))}
          </ul>
        )}
      </Section>

      {script && (
        <Section title={`3. Script v${script.version}: ${script.title}`}>
          <p className="text-sm text-neutral-600">
            {script.scenes.length} scenes · about {Math.round(script.est_total_seconds)} s
            {script.call_to_action && <> · CTA: {script.call_to_action}</>}
          </p>
          <ol className="space-y-3">
            {script.scenes.map((s) => (
              <li key={s.id} className="rounded border border-neutral-200 bg-white p-3 text-sm">
                <div className="mb-1 flex justify-between text-xs text-neutral-500">
                  <span>Scene {s.position + 1}</span>
                  <span>{s.est_duration_s} s</span>
                </div>
                <p>{s.narration}</p>
                <p className="mt-2 text-xs text-neutral-600">🎬 {s.visual_description}</p>
                {s.on_screen_text && <p className="text-xs text-neutral-600">🔤 {s.on_screen_text}</p>}
                <p className="text-xs text-neutral-500">🔎 {s.search_keywords.join(", ")}</p>
              </li>
            ))}
          </ol>
        </Section>
      )}
    </div>
  );
}

const STEP_STYLE: Record<string, string> = {
  pending: "bg-neutral-100 text-neutral-600",
  running: "bg-amber-100 text-amber-800",
  succeeded: "bg-green-100 text-green-800",
  failed: "bg-red-100 text-red-800",
};

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="space-y-3">
      <h2 className="text-lg font-semibold">{title}</h2>
      {children}
    </section>
  );
}

function Button(props: React.ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      type="button"
      {...props}
      className="rounded bg-neutral-900 px-3 py-1.5 text-sm text-white disabled:opacity-40"
    />
  );
}

function InlineForm(props: {
  label: string;
  submit: string;
  maxLength: number;
  disabled: boolean;
  initial?: string;
  onSubmit: (text: string) => void;
  onCancel?: () => void;
}) {
  const [text, setText] = useState(props.initial ?? "");
  return (
    <form
      className="flex gap-2"
      onSubmit={(e) => {
        e.preventDefault();
        if (text.trim()) props.onSubmit(text.trim());
      }}
    >
      <input
        aria-label={props.label}
        placeholder={props.label}
        value={text}
        maxLength={props.maxLength}
        onChange={(e) => setText(e.target.value)}
        className="flex-1 rounded border px-2 py-1 text-sm"
      />
      <button
        disabled={props.disabled || !text.trim()}
        className="rounded border border-neutral-900 px-3 py-1 text-sm disabled:opacity-40"
      >
        {props.submit}
      </button>
      {props.onCancel && (
        <button type="button" onClick={props.onCancel} className="px-2 text-sm text-neutral-500">
          Cancel
        </button>
      )}
    </form>
  );
}

const MAX_HOOK_WORDS = 20;

function HookRow(props: {
  hook: Hook;
  selected: boolean;
  disabled: boolean;
  onSelect: (customText: string | null) => void;
}) {
  const { hook, selected, disabled, onSelect } = props;
  const [editing, setEditing] = useState(false);
  return (
    <li
      className={`rounded border bg-white p-3 text-sm ${selected ? "border-neutral-900" : "border-neutral-200"}`}
    >
      {editing ? (
        <InlineForm
          label={`Hook, at most ${MAX_HOOK_WORDS} words`}
          submit="Save and use"
          maxLength={300}
          initial={hook.text}
          disabled={disabled}
          onSubmit={(text) => {
            setEditing(false);
            onSelect(text);
          }}
          onCancel={() => setEditing(false)}
        />
      ) : (
        <div className="flex items-start justify-between gap-4">
          <p>
            {hook.text} <span className="text-xs text-neutral-500">({hook.style.replace("_", " ")})</span>
          </p>
          <div className="flex shrink-0 gap-2">
            <button
              type="button"
              disabled={disabled}
              onClick={() => setEditing(true)}
              className="text-xs text-neutral-600 hover:underline disabled:opacity-40"
            >
              Edit
            </button>
            {selected ? (
              <span className="text-xs font-semibold">Opening</span>
            ) : (
              <button
                type="button"
                disabled={disabled}
                onClick={() => onSelect(null)}
                className="text-xs text-blue-700 hover:underline disabled:opacity-40"
              >
                Use
              </button>
            )}
          </div>
        </div>
      )}
    </li>
  );
}
