"use client";

import { useEffect, useState } from "react";
import { api, API_URL, type Health } from "@/lib/api";

type State =
  | { kind: "loading" }
  | { kind: "ok"; health: Health }
  | { kind: "unreachable" };

const POLL_MS = 5000;

export function HealthStatus() {
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    let cancelled = false;

    async function load() {
      try {
        // 503 still carries a HealthResponse body, so read both branches.
        const { data, error } = await api.GET("/api/v1/health");
        const health = (data ?? error) as Health | undefined;
        if (!cancelled) setState(health ? { kind: "ok", health } : { kind: "unreachable" });
      } catch {
        if (!cancelled) setState({ kind: "unreachable" });
      }
    }

    void load();
    const timer = setInterval(load, POLL_MS);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, []);

  if (state.kind === "loading") {
    return <p className="text-neutral-500">Checking API…</p>;
  }
  if (state.kind === "unreachable") {
    return (
      <p className="text-red-700">
        API unreachable at <code>{API_URL}</code>
      </p>
    );
  }

  const { status, checks } = state.health;
  return (
    <div className="space-y-3">
      <p>
        API status:{" "}
        <span
          data-testid="api-status"
          className={status === "ok" ? "font-semibold text-green-700" : "font-semibold text-red-700"}
        >
          {status}
        </span>
      </p>
      <ul className="divide-y divide-neutral-200 rounded border border-neutral-200 bg-white">
        {Object.entries(checks).map(([name, result]) => (
          <li key={name} className="flex justify-between px-4 py-2">
            <span>{name}</span>
            <span className={result === "ok" ? "text-green-700" : "text-red-700"}>{result}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
