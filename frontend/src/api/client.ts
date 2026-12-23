/** One place that talks to the server and turns failures into something a reviewer can read. */

import { z } from "./zod";

const errorSchema = z.object({
  error: z.object({
    code: z.string(),
    message: z.string(),
    fields: z.array(z.object({ field: z.string(), message: z.string() })),
  }),
});

export interface FieldProblem {
  field: string;
  message: string;
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly fields: FieldProblem[] = [],
  ) {
    super(message);
    this.name = "ApiError";
  }
}

const TOKEN_KEY = "cargogap.token";

/** The access token lives only for this browser tab. */
export function setToken(token: string): void {
  sessionStorage.setItem(TOKEN_KEY, token);
}

export function hasToken(): boolean {
  return sessionStorage.getItem(TOKEN_KEY) !== null;
}

/**
 * A copy of a chosen file as it is now. A browser refuses to read a file that was changed on disk
 * after it was chosen, and sending it would fail as if the server could not be reached.
 */
export async function readFile(file: File): Promise<File> {
  try {
    return new File([await file.arrayBuffer()], file.name, { type: file.type });
  } catch {
    throw new ApiError(
      0,
      "unreadable_file",
      "This file changed or cannot be read. Choose it again.",
    );
  }
}

export function isUnreadableFile(error: Error): boolean {
  return error instanceof ApiError && error.code === "unreadable_file";
}

interface Options {
  method?: "GET" | "POST";
  json?: unknown;
  form?: FormData;
  headers?: Record<string, string>;
  signal?: AbortSignal;
}

async function send(path: string, options: Options): Promise<Response> {
  const headers = new Headers(options.headers);
  const token = sessionStorage.getItem(TOKEN_KEY);
  if (token) {
    // A header cannot carry other characters, so they cannot be part of a real token.
    if (/[^\x20-\x7e]/.test(token)) {
      throw new ApiError(401, "invalid_token", "The access token has unusable characters.");
    }
    headers.set("Authorization", `Bearer ${token}`);
  }
  const init: RequestInit = { method: options.method ?? "GET", headers };
  if (options.signal) init.signal = options.signal;
  if (options.form) {
    init.body = options.form;
  } else if (options.json !== undefined) {
    headers.set("Content-Type", "application/json");
    init.body = JSON.stringify(options.json);
  }

  let response: Response;
  try {
    response = await fetch(`/api${path}`, init);
  } catch (error) {
    if (options.signal?.aborted) throw error;
    throw new ApiError(0, "network", "The server could not be reached. Check that it is running.");
  }
  if (!response.ok) throw await toError(response);
  return response;
}

async function toError(response: Response): Promise<ApiError> {
  const body: unknown = await response.json().catch(() => null);
  const parsed = errorSchema.safeParse(body);
  if (!parsed.success) {
    return new ApiError(response.status, "unexpected", "The server returned an unexpected error.");
  }
  const { code, message, fields } = parsed.data.error;
  return new ApiError(response.status, code, message, fields);
}

export async function request<T>(
  path: string,
  schema: z.ZodType<T>,
  options: Options = {},
): Promise<T> {
  const response = await send(path, options);
  const parsed = schema.safeParse(await response.json());
  if (!parsed.success) {
    throw new ApiError(
      response.status,
      "contract",
      "The server and this page disagree about the data format. Reload the page.",
    );
  }
  return parsed.data;
}

export async function requestBlob(path: string, signal?: AbortSignal): Promise<Blob> {
  return (await send(path, signal ? { signal } : {})).blob();
}
