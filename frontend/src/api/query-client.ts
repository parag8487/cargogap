import { QueryClient } from "@tanstack/react-query";

import { ApiError } from "./client";

/** No answer, or the answer of a proxy in front of a server that is still starting. */
const NOT_THERE_YET = [0, 502, 503, 504];

export function createQueryClient(): QueryClient {
  const client = new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 10_000,
        // Retry only when the server could not be reached. Its own answers are final.
        retry: (count, error) =>
          count < 2 && error instanceof ApiError && NOT_THERE_YET.includes(error.status),
      },
    },
  });
  // Typed but unsaved work is kept until the page is closed, and so is the list of changes this
  // page made, which decides whether that work is out of date.
  client.setQueryDefaults(["draft"], { gcTime: Infinity });
  client.setQueryDefaults(["own"], { gcTime: Infinity });
  return client;
}
