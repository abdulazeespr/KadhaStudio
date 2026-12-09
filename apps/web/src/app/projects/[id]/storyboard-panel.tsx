"use client";

import { useState } from "react";
import { api, type Script } from "@/lib/api";
import { Button, Hint, type PanelProps, Section } from "./ui";

type Scene = Script["scenes"][number];
type Mode = { kind: "view" } | { kind: "edit"; sceneId: string } | { kind: "regenerate"; sceneId: string };

const MIN_SCENES = 3;

/** Wizard step 3: the storyboard editor (UI-3, SCR-5 to SCR-7). Every change is a new version. */
export function StoryboardPanel({ id, data, busy, act }: PanelProps) {
  const { script, status } = data;
  const [mode, setMode] = useState<Mode>({ kind: "view" });

  if (!script) {
    return (
      <Section title="Storyboard">
        <Hint>Write the script on the Hooks step first.</Hint>
      </Section>
    );
  }

  const params = (sceneId: string) => ({ path: { project_id: id, scene_id: sceneId } });
  const stepRunning = status.current_step !== null;
  const frozen = busy || stepRunning || mode.kind !== "view";
  const scenes = script.scenes;

  const move = (from: number, to: number) => {
    const order = scenes.map((s) => s.id);
    const [moved] = order.splice(from, 1);
    order.splice(to, 0, moved);
    return act(() =>
      api.POST("/api/v1/projects/{project_id}/scenes/reorder", {
        params: { path: { project_id: id } },
        body: { scene_ids: order },
      }),
    );
  };

  return (
    <Section title={`Storyboard · v${script.version}: ${script.title}`}>
      <p className="text-sm text-neutral-600">
        {scenes.length} scenes · about {Math.round(script.est_total_seconds)} s target {data.project.target_seconds} s
        {script.call_to_action && <> · CTA: {script.call_to_action}</>}
      </p>
      {stepRunning && <Hint>Editing waits until the running step finishes.</Hint>}
      <ol className="space-y-3">
        {scenes.map((scene, i) => {
          const editing = mode.kind === "edit" && mode.sceneId === scene.id;
          const regenerating = mode.kind === "regenerate" && mode.sceneId === scene.id;
          return (
            <li
              key={scene.id}
              className={`rounded border bg-white p-3 text-sm ${scene.locked ? "border-amber-400" : "border-neutral-200"}`}
            >
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs text-neutral-500">
                  Scene {i + 1} · {scene.est_duration_s} s {scene.locked && "· 🔒 locked"}
                </span>
                <div className="flex flex-wrap gap-1">
                  <Button variant="outline" disabled={frozen || i === 0} onClick={() => move(i, i - 1)} aria-label={`Move scene ${i + 1} up`}>
                    ↑
                  </Button>
                  <Button
                    variant="outline"
                    disabled={frozen || i === scenes.length - 1}
                    onClick={() => move(i, i + 1)}
                    aria-label={`Move scene ${i + 1} down`}
                  >
                    ↓
                  </Button>
                  <Button variant="outline" disabled={frozen} onClick={() => setMode({ kind: "edit", sceneId: scene.id })}>
                    Edit
                  </Button>
                  <Button
                    variant="outline"
                    disabled={frozen}
                    onClick={() =>
                      act(() =>
                        api.PATCH("/api/v1/projects/{project_id}/scenes/{scene_id}", {
                          params: params(scene.id),
                          body: { locked: !scene.locked },
                        }),
                      )
                    }
                  >
                    {scene.locked ? "Unlock" : "Lock"}
                  </Button>
                  <Button
                    variant="outline"
                    disabled={frozen || scene.locked}
                    title={scene.locked ? "Unlock to regenerate" : undefined}
                    onClick={() => setMode({ kind: "regenerate", sceneId: scene.id })}
                  >
                    Regenerate
                  </Button>
                  <Button
                    variant="outline"
                    disabled={frozen || scenes.length <= MIN_SCENES}
                    title={scenes.length <= MIN_SCENES ? `A script keeps at least ${MIN_SCENES} scenes` : undefined}
                    onClick={() => {
                      if (window.confirm(`Delete scene ${i + 1}?`)) {
                        void act(() =>
                          api.DELETE("/api/v1/projects/{project_id}/scenes/{scene_id}", { params: params(scene.id) }),
                        );
                      }
                    }}
                  >
                    Delete
                  </Button>
                </div>
              </div>

              {editing ? (
                <SceneEditor
                  scene={scene}
                  busy={busy}
                  onCancel={() => setMode({ kind: "view" })}
                  onSave={async (body) => {
                    const ok = await act(() =>
                      api.PATCH("/api/v1/projects/{project_id}/scenes/{scene_id}", { params: params(scene.id), body }),
                    );
                    if (ok) setMode({ kind: "view" });
                  }}
                />
              ) : (
                <SceneView scene={scene} />
              )}

              {regenerating && (
                <RegenerateForm
                  busy={busy}
                  onCancel={() => setMode({ kind: "view" })}
                  onSubmit={async (instruction) => {
                    const ok = await act(() =>
                      api.POST("/api/v1/projects/{project_id}/scenes/{scene_id}/regenerate", {
                        params: params(scene.id),
                        body: instruction ? { instruction } : {},
                      }),
                    );
                    if (ok) setMode({ kind: "view" });
                  }}
                />
              )}
            </li>
          );
        })}
      </ol>
    </Section>
  );
}

function SceneView({ scene }: { scene: Scene }) {
  return (
    <div className="space-y-1">
      <p>{scene.narration}</p>
      <p className="text-xs text-neutral-600">🎬 {scene.visual_description}</p>
      {scene.on_screen_text && <p className="text-xs text-neutral-600">🔤 {scene.on_screen_text}</p>}
      <p className="text-xs text-neutral-500">🔎 {scene.search_keywords.join(", ")}</p>
    </div>
  );
}

type SceneChanges = { narration?: string; visual_description?: string; on_screen_text?: string };

function SceneEditor(props: {
  scene: Scene;
  busy: boolean;
  onSave: (body: SceneChanges) => void;
  onCancel: () => void;
}) {
  const { scene } = props;
  const [narration, setNarration] = useState(scene.narration);
  const [visual, setVisual] = useState(scene.visual_description);
  const [onScreen, setOnScreen] = useState(scene.on_screen_text ?? "");

  const changes: SceneChanges = {};
  if (narration.trim() !== scene.narration) changes.narration = narration;
  if (visual.trim() !== scene.visual_description) changes.visual_description = visual;
  if (onScreen.trim() !== (scene.on_screen_text ?? "")) changes.on_screen_text = onScreen;
  const dirty = Object.keys(changes).length > 0;
  const valid = narration.trim() !== "" && visual.trim() !== "";

  return (
    <form
      className="space-y-2"
      onSubmit={(e) => {
        e.preventDefault();
        if (dirty && valid) props.onSave(changes);
      }}
    >
      <label className="block text-xs text-neutral-600">
        Narration
        <textarea
          value={narration}
          maxLength={2000}
          rows={3}
          onChange={(e) => setNarration(e.target.value)}
          className="mt-1 w-full rounded border px-2 py-1 text-sm"
        />
      </label>
      <label className="block text-xs text-neutral-600">
        Visual description
        <textarea
          value={visual}
          maxLength={1000}
          rows={2}
          onChange={(e) => setVisual(e.target.value)}
          className="mt-1 w-full rounded border px-2 py-1 text-sm"
        />
      </label>
      <label className="block text-xs text-neutral-600">
        On-screen text (optional)
        <input
          value={onScreen}
          maxLength={200}
          onChange={(e) => setOnScreen(e.target.value)}
          className="mt-1 w-full rounded border px-2 py-1 text-sm"
        />
      </label>
      <div className="flex gap-2">
        <button disabled={props.busy || !dirty || !valid} className="rounded bg-neutral-900 px-3 py-1 text-sm text-white disabled:opacity-40">
          Save as new version
        </button>
        <button type="button" onClick={props.onCancel} className="px-2 text-sm text-neutral-500">
          Cancel
        </button>
      </div>
    </form>
  );
}

function RegenerateForm(props: { busy: boolean; onSubmit: (instruction: string) => void; onCancel: () => void }) {
  const [instruction, setInstruction] = useState("");
  return (
    <form
      className="mt-3 flex gap-2 border-t pt-3"
      onSubmit={(e) => {
        e.preventDefault();
        props.onSubmit(instruction.trim());
      }}
    >
      <input
        autoFocus
        aria-label="Optional instruction"
        placeholder="Optional: how to change it (e.g. shorter, funnier)"
        value={instruction}
        maxLength={300}
        onChange={(e) => setInstruction(e.target.value)}
        className="flex-1 rounded border px-2 py-1 text-sm"
      />
      <button disabled={props.busy} className="rounded bg-neutral-900 px-3 py-1 text-sm text-white disabled:opacity-40">
        {props.busy ? "Regenerating…" : "Regenerate"}
      </button>
      <button type="button" onClick={props.onCancel} className="px-2 text-sm text-neutral-500">
        Cancel
      </button>
    </form>
  );
}
