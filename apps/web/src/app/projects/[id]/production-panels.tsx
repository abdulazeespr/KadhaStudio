"use client";

import { useEffect, useState } from "react";
import { api, errorMessage } from "@/lib/api";
import type { components } from "@/lib/api-schema";
import { FootagePicker } from "./footage-picker";
import { Button, Hint, type PanelProps, Section } from "./ui";

type Export = components["schemas"]["ExportOut"];
type Voice = components["schemas"]["VoiceOut"];

const RANK: Record<string, number> = { DRAFT: 0, RESEARCHED: 1, SCRIPTED: 2, VOICED: 3, ASSEMBLED: 4, RENDERED: 5 };

function reached(status: string, target: keyof typeof RANK): boolean {
  return (RANK[status] ?? -1) >= RANK[target];
}

function stepState(data: PanelProps["data"], name: string) {
  return data.status.steps.find((s) => s.name === name);
}

/** Wizard step 4: voiceover and stock footage for every scene. */
export function VoiceFootagePanel(props: PanelProps) {
  const { id, data, busy, locked, act } = props;
  const path = { path: { project_id: id } };
  const status = data.status.status;
  const voice = stepState(data, "voiceover");
  const assets = stepState(data, "assets");
  const voices = useVoices();
  const [voiceId, setVoiceId] = useState<string>("");
  const chosen = voiceId || voices.find((v) => v.is_default)?.id || "";
  return (
    <Section title="Voice and footage">
      {!reached(status, "SCRIPTED") && <Hint>Write the script first.</Hint>}
      <div className="flex flex-wrap items-center gap-3">
        <label className="text-xs text-neutral-700">
          Voice{" "}
          <select
            value={chosen}
            onChange={(e) => setVoiceId(e.target.value)}
            disabled={busy || locked || voices.length === 0}
            className="rounded border border-neutral-300 bg-white px-1 py-0.5 text-xs"
          >
            {voices.map((v) => (
              <option key={v.id} value={v.id}>
                {v.id}
                {v.is_default ? " (default)" : ""}
              </option>
            ))}
          </select>
        </label>
        <Button
          disabled={busy || locked || !reached(status, "SCRIPTED")}
          onClick={() => act(() => api.POST("/api/v1/projects/{project_id}/voiceover", { params: path, body: chosen ? { voice_id: chosen } : {} }))}
        >
          Make voiceover
        </Button>
        <span className="text-xs text-neutral-600">voiceover: {voice?.state}</span>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <Button
          disabled={busy || locked || !reached(status, "VOICED")}
          onClick={() => act(() => api.POST("/api/v1/projects/{project_id}/assets/search", { params: path }))}
        >
          Find footage
        </Button>
        <span className="text-xs text-neutral-600">footage: {assets?.state}</span>
      </div>
      {reached(status, "ASSEMBLED") && <FootagePicker {...props} />}
    </Section>
  );
}

/** Wizard step 5: render the MP4 on the worker. */
export function RenderPanel({ id, data, busy, locked, act }: PanelProps) {
  const render = stepState(data, "render");
  const progress = render?.progress;
  return (
    <Section title="Render">
      {!reached(data.status.status, "ASSEMBLED") && <Hint>Make the voiceover and find footage first.</Hint>}
      <div className="flex flex-wrap items-center gap-3">
        <Button
          disabled={busy || locked || !reached(data.status.status, "ASSEMBLED")}
          onClick={() => act(() => api.POST("/api/v1/projects/{project_id}/render", { params: { path: { project_id: id } } }))}
        >
          {reached(data.status.status, "RENDERED") ? "Render again" : "Render video"}
        </Button>
        <span className="text-xs text-neutral-600">render: {render?.state}</span>
      </div>
      {progress && (
        <div className="space-y-1">
          <div className="h-2 w-full overflow-hidden rounded bg-neutral-200" role="progressbar" aria-valuemin={0} aria-valuemax={progress.total} aria-valuenow={progress.done}>
            <div className="h-full bg-green-600" style={{ width: `${progress.total ? (100 * progress.done) / progress.total : 0}%` }} />
          </div>
          <p className="text-xs text-neutral-500">
            {progress.done} of {progress.total} segments
          </p>
        </div>
      )}
    </Section>
  );
}

/** Wizard step 6: the plan as Markdown (SCR-8) and, once rendered, the video link. */
export function ExportPanel({ id, data }: PanelProps) {
  const [exported, setExported] = useState<Export | null>(null);
  const [error, setError] = useState<string | null>(null);
  const version = data.script?.version;
  const rendered = data.status.status;

  useEffect(() => {
    if (version === undefined) return;
    let cancelled = false;
    api
      .GET("/api/v1/projects/{project_id}/export", { params: { path: { project_id: id } } })
      .then(({ data, error }) => {
        if (cancelled) return;
        if (data) setExported(data);
        else setError(errorMessage(error));
      })
      .catch((e: unknown) => !cancelled && setError(errorMessage(e)));
    return () => {
      cancelled = true;
    };
  }, [id, version, rendered]);

  if (version === undefined) {
    return (
      <Section title="Export">
        <Hint>Write the script first.</Hint>
      </Section>
    );
  }

  const download = () => {
    if (!exported) return;
    const blob = new Blob([exported.script_markdown], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${(data.script?.title ?? "plan").replace(/[^\w\- ]+/g, "").trim() || "plan"}.md`;
    link.click();
    URL.revokeObjectURL(url);
  };

  return (
    <Section title="Export">
      {error && <p className="text-sm text-red-700">{error}</p>}
      {exported && (
        <>
          <div className="flex flex-wrap gap-2">
            <Button onClick={download}>Download plan (.md)</Button>
            <Button variant="outline" onClick={() => void navigator.clipboard.writeText(exported.script_markdown)}>
              Copy Markdown
            </Button>
            {exported.video_url && (
              <a href={exported.video_url} target="_blank" rel="noreferrer" className="rounded border border-neutral-400 px-2 py-1 text-xs">
                Open video ({exported.duration_s?.toFixed(1)} s)
              </a>
            )}
          </div>
          {!exported.video_url && <Hint>The video link appears here after the render.</Hint>}
          <pre className="max-h-96 overflow-auto whitespace-pre-wrap rounded border border-neutral-200 bg-white p-3 text-xs">
            {exported.script_markdown}
          </pre>
          {exported.attribution.length > 0 && (
            <div className="text-xs text-neutral-600">
              <p className="font-medium">Footage credits</p>
              <ul>
                {exported.attribution.map((a) => (
                  <li key={`${a.scene_position}-${a.page_url}`}>
                    Scene {a.scene_position + 1}: {a.author} — {a.page_url}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}
    </Section>
  );
}

/** The configured voices (VOX-4); the first is the default. */
function useVoices(): Voice[] {
  const [voices, setVoices] = useState<Voice[]>([]);
  useEffect(() => {
    let cancelled = false;
    api
      .GET("/api/v1/voices")
      .then(({ data }) => !cancelled && data && setVoices(data))
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, []);
  return voices;
}
