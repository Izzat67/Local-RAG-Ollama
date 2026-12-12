import type { ChatEvent, Doc, Health, Me } from "./types";

const BASE = `${import.meta.env.VITE_API_BASE ?? ""}/api`;

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

/** The backend's message, from {"detail": "..."} or {"field": ["..."]}. */
async function errorFrom(response: Response): Promise<ApiError> {
  try {
    const body: Record<string, string | string[]> = await response.json();
    const first = body.detail ?? Object.values(body)[0];
    return new ApiError([first].flat().join(" "), response.status);
  } catch {
    return new ApiError("Can't reach the backend.", response.status);
  }
}

async function send(path: string, init: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(BASE + path, init);
  } catch (error) {
    if (init.signal?.aborted) throw error;
    throw new ApiError("Can't reach the backend.", 0);
  }
  if (!response.ok) throw await errorFrom(response);
  return response;
}

export async function getHealth(): Promise<Health> {
  return (await send("/health", {})).json();
}

export function createApi(getToken: () => string, onUnauthorized: () => void) {
  async function authed(path: string, init: RequestInit = {}) {
    const headers = new Headers(init.headers);
    headers.set("Authorization", `Bearer ${getToken()}`);
    try {
      return await send(path, { ...init, headers });
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) onUnauthorized();
      throw error;
    }
  }

  return {
    me: async (): Promise<Me> => (await authed("/me")).json(),
    documents: async (): Promise<Doc[]> => (await authed("/documents")).json(),
    upload: async (file: File) => {
      const body = new FormData();
      body.append("file", file);
      await authed("/documents", { method: "POST", body });
    },
    remove: async (id: string) => {
      await authed(`/documents/${id}`, { method: "DELETE" });
    },
    /** Read the server-sent events of one answer. EventSource can't send a token. */
    async *chat(question: string, signal: AbortSignal): AsyncGenerator<ChatEvent> {
      const response = await authed("/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question }),
        signal,
      });
      const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader();
      let buffer = "";
      for (;;) {
        const { value, done } = await reader.read();
        if (done) return;
        buffer += value;
        // A blank line ends an event. The last piece may still be incomplete.
        const blocks = buffer.split("\n\n");
        buffer = blocks.pop()!;
        for (const block of blocks) {
          const type = /^event: (.*)$/m.exec(block)?.[1];
          const data = /^data: (.*)$/m.exec(block)?.[1];
          if (type && data) yield { type, ...JSON.parse(data) } as ChatEvent;
        }
      }
    },
  };
}

export type Api = ReturnType<typeof createApi>;
