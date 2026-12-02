export async function api<T = any>(
  path: string,
  method = "GET",
  body?: unknown,
): Promise<T> {
  const multipart = body instanceof FormData;
  const r = await fetch("/api/v1" + path, {
    method,
    credentials: "same-origin",
    headers: {
      "X-Nexus-Client": "workspace",
      ...(!multipart && body !== undefined
        ? { "Content-Type": "application/json" }
        : {}),
    },
    body: multipart
      ? body
      : body === undefined
        ? undefined
        : JSON.stringify(body),
  });
  if (!r.ok) {
    const data = await r.json().catch(() => ({}));
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : data.detail?.[0]?.msg || "Request failed (" + r.status + ")",
    );
  }
  return r.json();
}
export function parseEvents(buffer: string) {
  const blocks = buffer.split("\n\n");
  const rest = blocks.pop() || "";
  return {
    events: blocks
      .filter((b) => b.startsWith("data: "))
      .map((b) => JSON.parse(b.slice(6))),
    rest,
  };
}
export async function streamChat(
  body: unknown,
  signal: AbortSignal,
  receive: (type: string, data: any) => void,
) {
  const r = await fetch("/api/v1/chat", {
    method: "POST",
    credentials: "same-origin",
    headers: {
      "Content-Type": "application/json",
      "X-Nexus-Client": "workspace",
    },
    body: JSON.stringify(body),
    signal,
  });
  if (!r.ok) {
    const err = await r.json();
    throw Error(
      typeof err.detail === "string"
        ? err.detail
        : "The prompt could not be sent.",
    );
  }
  const reader = r.body!.getReader(),
    decoder = new TextDecoder();
  let buffer = "",
    done = false;
  try {
    while (true) {
      const chunk = await reader.read();
      if (chunk.done) break;
      const parsed = parseEvents(
        buffer + decoder.decode(chunk.value, { stream: true }),
      );
      buffer = parsed.rest;
      for (const event of parsed.events) {
        if (event.type === "error") throw Error(event.data);
        receive(event.type, event.data);
        if (event.type === "done") done = true;
      }
    }
    if (!done) throw Error("The response stream closed before completion.");
  } finally {
    reader.releaseLock();
  }
}
