"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";
import { api, errorMessage, type Project } from "@/lib/api";

/** Project list and a create form (PRJ-1). */
export function Projects() {
  const router = useRouter();
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api
      .GET("/api/v1/projects")
      .then(({ data, error }) => (data ? setProjects(data) : setError(errorMessage(error))))
      .catch((e: unknown) => setError(errorMessage(e)));
  }, []);

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const topic = String(form.get("topic_input") ?? "").trim();
    setBusy(true);
    setError(null);
    try {
      const { data, error } = await api.POST("/api/v1/projects", {
        body: {
          title: String(form.get("title") ?? "").trim() || "Untitled project",
          topic_input: topic || null,
          language: String(form.get("language") ?? "en"),
          target_seconds: Number(form.get("target_seconds") ?? 60),
        },
      });
      if (data) router.push(`/projects/${data.id}`);
      else setError(errorMessage(error));
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <form onSubmit={create} className="space-y-3 rounded border border-neutral-200 bg-white p-4">
        <h2 className="font-semibold">New project</h2>
        <label className="block text-sm">
          Title
          <input name="title" className="mt-1 w-full rounded border px-2 py-1" placeholder="Untitled project" />
        </label>
        <label className="block text-sm">
          Topic <span className="text-neutral-500">(leave empty to explore ideas)</span>
          <input name="topic_input" maxLength={500} className="mt-1 w-full rounded border px-2 py-1" />
        </label>
        <div className="flex gap-4">
          <label className="block text-sm">
            Language
            <select name="language" defaultValue="en" className="mt-1 block rounded border px-2 py-1">
              <option value="en">English</option>
              <option value="ml">Malayalam</option>
            </select>
          </label>
          <label className="block text-sm">
            Length (seconds)
            <input
              name="target_seconds"
              type="number"
              min={30}
              max={90}
              defaultValue={60}
              className="mt-1 block w-24 rounded border px-2 py-1"
            />
          </label>
        </div>
        <button disabled={busy} className="rounded bg-neutral-900 px-3 py-1.5 text-white disabled:opacity-50">
          {busy ? "Creating…" : "Create project"}
        </button>
      </form>

      {error && <p className="text-red-700">{error}</p>}

      <section className="space-y-2">
        <h2 className="font-semibold">Projects</h2>
        {projects === null && !error && <p className="text-neutral-500">Loading…</p>}
        {projects?.length === 0 && <p className="text-neutral-500">No projects yet.</p>}
        <ul className="divide-y divide-neutral-200 rounded border border-neutral-200 bg-white">
          {projects?.map((p) => (
            <li key={p.id}>
              <Link href={`/projects/${p.id}`} className="flex justify-between px-4 py-2 hover:bg-neutral-50">
                <span>{p.title}</span>
                <span className="text-sm text-neutral-500">{p.status}</span>
              </Link>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
