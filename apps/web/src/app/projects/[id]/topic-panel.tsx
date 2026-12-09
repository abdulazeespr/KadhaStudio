"use client";

import { api } from "@/lib/api";
import { Button, Hint, InlineForm, type PanelProps, Section } from "./ui";

/** Wizard step 1: research ideas and pick a topic (RES-1 to RES-6). */
export function TopicPanel({ id, data, busy, locked, act }: PanelProps) {
  const { project, status, topics } = data;
  const path = { path: { project_id: id } };
  const research = (exclude: string[]) =>
    act(() =>
      api.POST("/api/v1/projects/{project_id}/research", {
        params: path,
        body: exclude.length ? { exclude_titles: exclude.slice(0, 50) } : {},
      }),
    );

  return (
    <Section title="Topic">
      <div className="flex flex-wrap gap-2">
        <Button disabled={busy || locked} onClick={() => research([])}>
          {topics.length ? "Research again" : project.topic_input ? "Research this topic" : "Explore ideas"}
        </Button>
        {topics.length > 0 && (
          <Button
            disabled={busy || locked}
            onClick={() => research(topics.filter((t) => !t.is_custom).map((t) => t.title))}
          >
            More ideas
          </Button>
        )}
      </div>
      {status.research && status.research.queries_run.length > 0 && (
        <p className="text-xs text-neutral-500">Searched: {status.research.queries_run.join(" · ")}</p>
      )}
      {!topics.length && project.topic_input && (
        <Hint>Research is optional: with a topic set you can go straight to Hooks.</Hint>
      )}
      <ul className="space-y-2">
        {topics.map((t) => {
          const selected = t.id === project.selected_topic_id;
          return (
            <li
              key={t.id}
              className={`rounded border bg-white p-3 ${selected ? "border-neutral-900" : "border-neutral-200"}`}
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
  );
}
