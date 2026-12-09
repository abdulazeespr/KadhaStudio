// Typed API client. Types come from the backend OpenAPI schema: `npm run gen:api`.
import createClient from "openapi-fetch";
import type { components, paths } from "./api-schema";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export const api = createClient<paths>({ baseUrl: API_URL });

type Schemas = components["schemas"];
export type Health = Schemas["HealthResponse"];
export type Project = Schemas["ProjectOut"];
export type ProjectDetail = Schemas["ProjectDetail"];
export type ProjectStatus = Schemas["ProjectStatusOut"];
export type Topic = Schemas["TopicOut"];
export type Hook = Schemas["HookOut"];
export type Script = Schemas["ScriptOut"];

/** Message from the API error envelope (PRD 11), FastAPI validation errors, or a network error. */
export function errorMessage(error: unknown): string {
  if (error && typeof error === "object") {
    const body = error as {
      error?: { code?: string; message?: string };
      detail?: { msg?: string }[] | string;
    };
    if (body.error?.message) return `${body.error.code ?? "ERROR"}: ${body.error.message}`;
    if (Array.isArray(body.detail)) return body.detail.map((d) => d.msg).join("; ");
    if (typeof body.detail === "string") return body.detail;
  }
  if (error instanceof Error) return error.message;
  return "Something went wrong";
}
