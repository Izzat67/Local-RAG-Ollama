import { useEffect, useRef, useState } from "react";
import type { Api } from "../api/client";
import type { Source } from "../api/types";

type Message =
  | { role: "user"; text: string }
  | {
      role: "assistant";
      text: string;
      sources: Source[];
      state: "streaming" | "done" | "stopped" | "failed";
      error?: string;
    };
type Reply = Extract<Message, { role: "assistant" }>;

export function Chat({ api, hasReadyDocument }: { api: Api; hasReadyDocument: boolean }) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [question, setQuestion] = useState("");
  const controller = useRef<AbortController>(null);
  const end = useRef<HTMLDivElement>(null);
  const last = messages.at(-1);
  const streaming = last?.role === "assistant" && last.state === "streaming";

  // Braces matter: newer browsers return a Promise here, which React would call as cleanup.
  useEffect(() => {
    end.current?.scrollIntoView();
  }, [messages]);
  useEffect(() => () => controller.current?.abort(), []);

  async function ask() {
    const text = question.trim();
    if (!text || streaming) return;
    setQuestion("");
    let reply: Reply = { role: "assistant", text: "", sources: [], state: "streaming" };
    setMessages((before) => [...before, { role: "user", text }, reply]);
    const update = (changes: Partial<Reply>) => {
      reply = { ...reply, ...changes };
      setMessages((before) => [...before.slice(0, -1), reply]);
    };

    controller.current = new AbortController();
    const { signal } = controller.current;
    try {
      for await (const event of api.chat(text, signal)) {
        if (event.type === "token") update({ text: reply.text + event.text });
        else if (event.type === "sources") update({ sources: event.sources });
        else if (event.type === "done") update({ state: "done" });
        else update({ state: "failed", error: event.message });
      }
      if (reply.state === "streaming") update({ state: "failed", error: "The answer was cut off." });
    } catch (error) {
      if (signal.aborted) update({ state: "stopped" });
      else update({ state: "failed", error: (error as Error).message });
    }
  }

  return (
    <main className="flex min-w-0 flex-1 flex-col">
      <div className="flex-1 space-y-4 overflow-y-auto p-4">
        {messages.length === 0 && (
          <p className="mt-10 text-center text-slate-500">
            {hasReadyDocument
              ? "Ask a question about your documents."
              : "Upload a PDF and wait until it says ready, then ask about it."}
          </p>
        )}
        {messages.map((message, index) =>
          message.role === "user" ? (
            <div key={index} className="ml-auto w-fit max-w-[80%] rounded-lg bg-indigo-600 px-3 py-2 text-white">
              <p className="whitespace-pre-wrap">{message.text}</p>
            </div>
          ) : (
            <div key={index} data-state={message.state} className="max-w-[80%] rounded-lg bg-white px-3 py-2 shadow-sm">
              <p className="whitespace-pre-wrap">
                {message.text || (message.state === "streaming" && "Thinking…")}
              </p>
              {message.state === "stopped" && <p className="text-xs text-slate-500">Stopped.</p>}
              {message.error && (
                <p role="alert" className="text-sm text-red-700">
                  {message.error}
                </p>
              )}
              {message.sources.length > 0 && (
                <ul className="mt-2 flex flex-wrap gap-1">
                  {message.sources.map((source) => (
                    <li
                      key={`${source.document_id}:${source.page}`}
                      title={source.snippet}
                      className="rounded-full border border-indigo-200 bg-indigo-50 px-2 py-0.5 text-xs text-indigo-800"
                    >
                      {source.filename} · p.{source.page}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          ),
        )}
        <div ref={end} />
      </div>

      <form
        className="flex gap-2 border-t border-slate-200 bg-white p-3"
        onSubmit={(event) => {
          event.preventDefault();
          ask();
        }}
      >
        <input
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          maxLength={2000}
          placeholder="Ask about your documents"
          aria-label="Question"
          className="min-w-0 flex-1 rounded border border-slate-300 px-3 py-2"
        />
        {streaming ? (
          // The key stops React reusing this button as the submit button.
          <button key="stop" type="button" onClick={() => controller.current?.abort()} className="rounded bg-slate-700 px-4 text-white">
            Stop
          </button>
        ) : (
          <button key="ask" type="submit" disabled={!question.trim()} className="rounded bg-indigo-600 px-4 text-white disabled:opacity-40">
            Ask
          </button>
        )}
      </form>
    </main>
  );
}
