import { z } from "zod";

export const WordTimingSchema = z.object({
  word: z.string(),
  start: z.number().min(0),
  end: z.number().min(0),
});

export const SceneItemEntrySchema = z.object({
  label: z.string(),
  value: z.string().default(""),
  detail: z.string().default(""),
  numericValue: z.number().optional(),
});

export const RemotionSceneSpecSchema = z.object({
  sceneId: z.string().default("scene-1"),
  templateType: z
    .enum([
      "kinetic_text",
      "diagram",
      "chart",
      "timeline",
      "map",
      "ui_demo",
      "infographic",
    ])
    .default("kinetic_text"),
  headline: z.string().default("AI Creator Studio"),
  subheadline: z.string().default(""),
  accentColor: z.string().default("#6366f1"),
  secondaryColor: z.string().default("#22d3ee"),
  backgroundColor: z.string().default("#07090f"),
  cameraMotion: z.string().default("Slow push-in"),
  items: z.array(SceneItemEntrySchema).default([]),
  wordTimings: z.array(WordTimingSchema).default([]),
  width: z.number().int().min(360).max(3840).default(1920),
  height: z.number().int().min(360).max(3840).default(1080),
  fps: z.number().int().min(12).max(60).default(30),
  durationInFrames: z.number().int().min(15).max(18000).default(240),
});

export type RemotionSceneSpec = z.infer<typeof RemotionSceneSpecSchema>;

export const SceneHostPropsSchema = z.object({
  spec: RemotionSceneSpecSchema,
});

export type SceneHostProps = z.infer<typeof SceneHostPropsSchema>;
