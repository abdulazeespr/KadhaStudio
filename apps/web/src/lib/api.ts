// Typed API client. Types come from the backend OpenAPI schema: `npm run gen:api`.
import createClient from "openapi-fetch";
import type { components, paths } from "./api-schema";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export const api = createClient<paths>({ baseUrl: API_URL });

export type Health = components["schemas"]["HealthResponse"];
