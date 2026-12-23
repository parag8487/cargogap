import { expect, it } from "vitest";

import { ApiError } from "./client";
import { createQueryClient } from "./query-client";

const retry = createQueryClient().getDefaultOptions().queries?.retry;
const retries = (count: number, error: Error) => typeof retry === "function" && retry(count, error);

it.each([0, 502, 503, 504])("asks again when a read fails with %i, but not forever", (status) => {
  const error = new ApiError(status, "code", "message");

  expect(retries(0, error)).toBe(true);
  expect(retries(1, error)).toBe(true);
  expect(retries(2, error)).toBe(false);
});

it.each([400, 401, 404, 409, 422, 429, 500])("takes a %i as the answer", (status) => {
  expect(retries(0, new ApiError(status, "code", "message"))).toBe(false);
});

it("does not repeat a request that failed on this side", () => {
  expect(retries(0, new RangeError("Invalid time value"))).toBe(false);
});
