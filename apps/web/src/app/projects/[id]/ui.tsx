"use client";

import { type ButtonHTMLAttributes, type ReactNode, useState } from "react";
import type { Hook, ProjectDetail, ProjectStatus, Script, Topic } from "@/lib/api";

export type Data = {
  project: ProjectDetail;
  status: ProjectStatus;
  topics: Topic[];
  hooks: Hook[];
  script: Script | null;
};

export type ApiResult = { error?: unknown; response: Response };

/** What every wizard panel gets from the page. */
export type PanelProps = {
  id: string;
  data: Data;
  busy: boolean;
  /** A step is running or the project failed: steps cannot start. */
  locked: boolean;
  act: (request: () => Promise<ApiResult>) => Promise<boolean>;
};

export function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-3">
      <h2 className="text-lg font-semibold">{title}</h2>
      {children}
    </section>
  );
}

export function Button({ variant = "solid", ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "solid" | "outline" | "link" }) {
  const style = {
    solid: "rounded bg-neutral-900 px-3 py-1.5 text-sm text-white",
    outline: "rounded border border-neutral-400 px-2 py-1 text-xs",
    link: "text-xs text-blue-700 hover:underline",
  }[variant];
  return (
    <button
      type="button"
      {...props}
      className={`${style} focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 disabled:opacity-40 ${props.className ?? ""}`}
    />
  );
}

export function Hint({ children }: { children: ReactNode }) {
  return <p className="text-sm text-neutral-500">{children}</p>;
}

export function InlineForm(props: {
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
