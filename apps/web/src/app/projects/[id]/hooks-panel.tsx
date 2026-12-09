"use client";

import { useState } from "react";
import { api, type Hook } from "@/lib/api";
import { Button, Hint, InlineForm, type PanelProps, Section } from "./ui";

const MAX_HOOK_WORDS = 20;

/** Wizard step 2: write hooks and the script, then choose or edit the opening hook (SCR-1, SCR-2). */
export function HooksPanel({ id, data, busy, locked, act }: PanelProps) {
  const { project, hooks, script } = data;
  const path = { path: { project_id: id } };
  const canScript = project.selected_topic_id !== null || project.topic_input !== null;

  return (
    <Section title="Hooks">
      <Button
        disabled={busy || locked || !canScript}
        onClick={() => act(() => api.POST("/api/v1/projects/{project_id}/script", { params: path }))}
      >
        {script ? "Write a new script" : "Write hooks and script"}
      </Button>
      {!canScript && <Hint>Pick or write a topic first.</Hint>}
      {script && <Hint>The script&apos;s first scene opens with the hook marked “Opening”. Choosing another hook saves a new script version.</Hint>}
      <ul className="space-y-2">
        {hooks.map((h) => (
          <HookRow
            key={h.id}
            hook={h}
            selected={h.id === project.selected_hook_id}
            disabled={busy || data.status.current_step !== null}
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
    </Section>
  );
}

function HookRow(props: {
  hook: Hook;
  selected: boolean;
  disabled: boolean;
  onSelect: (customText: string | null) => void;
}) {
  const { hook, selected, disabled, onSelect } = props;
  const [editing, setEditing] = useState(false);
  return (
    <li className={`rounded border bg-white p-3 text-sm ${selected ? "border-neutral-900" : "border-neutral-200"}`}>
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
          <div className="flex shrink-0 gap-3">
            <Button variant="link" disabled={disabled} onClick={() => setEditing(true)}>
              Edit
            </Button>
            {selected ? (
              <span className="text-xs font-semibold">Opening</span>
            ) : (
              <Button variant="link" disabled={disabled} onClick={() => onSelect(null)}>
                Use
              </Button>
            )}
          </div>
        </div>
      )}
    </li>
  );
}
