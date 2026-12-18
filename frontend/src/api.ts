export class TemporaryError extends Error {}

export async function fetchJson<T>(path: string, options: RequestInit): Promise<T> {
  const read = options.method === "GET";
  for (let attempt = 0; ; attempt++) {
    let response: Response | undefined;
    let data;
    try {
      response = await fetch(path, options);
      if (response.headers.get("content-type")?.includes("application/json")) {
        data = await response.json();
      }
    } catch {
      // Network loss or an interrupted response. Only retry reads.
    }
    if (response && data !== undefined && response.status < 500) {
      if (!response.ok) {
        throw Error(typeof data?.detail === "string" ? data.detail : "Unable to process request");
      }
      return data as T;
    }
    if (!read || attempt >= 2) {
      throw new TemporaryError(read
        ? "Unable to reach Practice Desk. Please try again shortly."
        : "Could not confirm the request. Check the result before trying again.");
    }
    await new Promise(resolve => window.setTimeout(resolve, 1000 * (attempt + 1)));
  }
}
