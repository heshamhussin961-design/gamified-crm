import { apiUrl, ApiError } from "./domain";
type Dependencies = {
  fetch: typeof fetch;
  token: () => Promise<string | undefined>;
  device: () => Promise<string>;
  expired?: () => void;
};
/** One request, no automatic mutation retry: an interrupted save may already have completed. */
export function makeClient(deps: Dependencies) {
  return async <T = any>(
    path: string,
    body?: unknown,
    method = body === undefined ? "GET" : "POST",
  ): Promise<T> => {
    const target = apiUrl(path);
    const token = await deps.token();
    if (!token) {
      deps.expired?.();
      throw new ApiError(401);
    }
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 25000);
    try {
      const r = await deps.fetch(target, {
        method,
        headers: {
          Authorization: `Bearer ${token}`,
          "X-Requested-With": "AlSaebStaff",
          "X-Device-Id": await deps.device(),
          "X-App-Build": "3.0.1",
          Accept: "application/json",
          "Content-Type": "application/json",
        },
        body: body === undefined ? undefined : JSON.stringify(body),
        signal: controller.signal,
        redirect: "error",
      });
      if (r.status === 401) {
        deps.expired?.();
        throw new ApiError(401);
      }
      const j = await r.json();
      if (!r.ok || j.status === "error")
        throw new ApiError(r.status, j.code || "", j.message || "");
      return Object.prototype.hasOwnProperty.call(j, "data") ? j.data : j;
    } finally {
      clearTimeout(timer);
    }
  };
}
