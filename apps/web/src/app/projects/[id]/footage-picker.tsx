"use client";

import { useEffect, useState } from "react";
import { api, errorMessage } from "@/lib/api";
import type { components } from "@/lib/api-schema";
import { Hint, type PanelProps } from "./ui";

type Asset = components["schemas"]["AssetOut"];
type Scene = components["schemas"]["SceneOut"];

/** Spec W5 3.5.2-3: each scene's candidates as small previews; click one to use it. */
export function FootagePicker({ id, data, busy, locked, act }: PanelProps) {
  const scenes = data.script?.scenes ?? [];
  // Reload the candidates when the script version, the status or a selection changes.
  const [reload, setReload] = useState(0);
  const key = `${data.script?.version}-${data.status.status}-${reload}`;
  if (scenes.length === 0) return null;
  return (
    <div className="space-y-3">
      {scenes.map((scene) => (
        <SceneFootage
          key={`${scene.id}-${key}`}
          id={id}
          scene={scene}
          disabled={busy || locked}
          onSelect={async (asset) => {
            const ok = await act(() =>
              api.POST("/api/v1/projects/{project_id}/scenes/{scene_id}/assets/select", {
                params: { path: { project_id: id, scene_id: scene.id } },
                body: { asset_id: asset.id },
              }),
            );
            if (ok) setReload((n) => n + 1);
          }}
        />
      ))}
    </div>
  );
}

function SceneFootage(props: { id: string; scene: Scene; disabled: boolean; onSelect: (asset: Asset) => void }) {
  const { id, scene, disabled, onSelect } = props;
  const [assets, setAssets] = useState<Asset[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .GET("/api/v1/projects/{project_id}/scenes/{scene_id}/assets", {
        params: { path: { project_id: id, scene_id: scene.id } },
      })
      .then(({ data, error }) => {
        if (cancelled) return;
        if (data) setAssets(data);
        else setError(errorMessage(error));
      })
      .catch((e: unknown) => !cancelled && setError(errorMessage(e)));
    return () => {
      cancelled = true;
    };
  }, [id, scene.id]);

  if (error) return <p className="text-xs text-red-700">{error}</p>;
  if (assets === null) return null;
  const selected = assets.find((a) => a.is_selected);
  return (
    <div className="space-y-1">
      <p className="text-xs font-medium">
        Scene {scene.position + 1}: <span className="font-normal text-neutral-600">{scene.visual_description}</span>
      </p>
      {assets.length === 0 ? (
        <Hint>No footage found; a plain background will be used.</Hint>
      ) : (
        <div className="flex flex-wrap gap-2">
          {assets.map((asset) => (
            <button
              key={asset.id}
              type="button"
              disabled={disabled || asset.is_selected}
              onClick={() => onSelect(asset)}
              aria-pressed={asset.is_selected}
              aria-label={`Use ${asset.kind} ${asset.rank + 1} by ${asset.author}`}
              className={`h-32 w-[72px] overflow-hidden rounded border-2 bg-neutral-100 ${
                asset.is_selected ? "border-green-600" : "border-transparent hover:border-neutral-400"
              } disabled:cursor-default`}
            >
              <Preview asset={asset} />
            </button>
          ))}
        </div>
      )}
      {selected && (
        <p className="text-xs text-neutral-600">
          {selected.kind === "video" ? "Video" : "Photo"} by {selected.author} on{" "}
          <a href={selected.page_url} target="_blank" rel="noreferrer" className="underline">
            Pexels
          </a>
        </p>
      )}
    </div>
  );
}

function Preview({ asset }: { asset: Asset }) {
  // Fake mode uses `fake://` links that a browser cannot load: show the size instead.
  if (!asset.source_url.startsWith("http")) {
    return (
      <span className="flex h-full items-center justify-center p-1 text-[10px] text-neutral-500">
        {asset.kind} {asset.width}×{asset.height}
      </span>
    );
  }
  if (asset.kind === "video") {
    return (
      <video
        src={asset.source_url}
        muted
        loop
        playsInline
        preload="metadata"
        onMouseEnter={(e) => void e.currentTarget.play().catch(() => undefined)}
        onMouseLeave={(e) => e.currentTarget.pause()}
        className="h-full w-full object-cover"
      />
    );
  }
  return <img src={asset.source_url} alt="" className="h-full w-full object-cover" />;
}
