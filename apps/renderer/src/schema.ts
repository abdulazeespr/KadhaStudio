// Props of `KadhaScene` (PRD 14, spec W6 4.3). Python writes the same shape from
// `kadha_studio.core.scene_props`; test/contract.test.ts checks the Python fixtures against it.
import { z } from "zod";

const hexColor = z.string().regex(/^#[0-9A-Fa-f]{6}$/);

export const cueWordSchema = z.object({
  text: z.string(),
  start_s: z.number().nonnegative(),
  end_s: z.number().nonnegative(),
});

export const cueSchema = z.object({
  start_s: z.number().nonnegative(),
  end_s: z.number().nonnegative(),
  speaker: z.string().min(1),
  color: hexColor,
  words: z.array(cueWordSchema).min(1),
});

export const assetSchema = z.object({
  file: z.string().min(1),
  kind: z.enum(["video", "image"]),
  width: z.number().int().positive(),
  height: z.number().int().positive(),
  duration_s: z.number().positive().nullable(),
});

export const themeSchema = z.object({
  accent: hexColor,
  background_top: hexColor,
  background_bottom: hexColor,
});

export const scenePropsSchema = z.object({
  asset: assetSchema.nullable(),
  duration_s: z.number().positive(),
  cues: z.array(cueSchema),
  on_screen_text: z.string().min(1).nullable(),
  fade_in: z.boolean(),
  theme: themeSchema,
});

export type Cue = z.infer<typeof cueSchema>;
export type SceneAsset = z.infer<typeof assetSchema>;
export type Theme = z.infer<typeof themeSchema>;
export type SceneProps = z.infer<typeof scenePropsSchema>;
