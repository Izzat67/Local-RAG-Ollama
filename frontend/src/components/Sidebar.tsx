import { useRef, useState } from "react";
import type { Doc } from "../api/types";

const BADGES: Record<Doc["status"], string> = {
  processing: "bg-amber-100 text-amber-800 animate-pulse",
  ready: "bg-emerald-100 text-emerald-800",
  failed: "bg-red-100 text-red-800",
};

interface Props {
  documents: Doc[];
  error: string;
  onUpload: (files: File[]) => void;
  onDelete: (document: Doc) => void;
}

export function Sidebar({ documents, error, onUpload, onDelete }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  return (
    <aside
      className={`flex w-72 shrink-0 flex-col border-r border-slate-200 ${dragging ? "bg-indigo-50" : "bg-slate-50"}`}
      onDragOver={(event) => {
        event.preventDefault();
        setDragging(true);
      }}
      onDragLeave={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget as Node)) setDragging(false);
      }}
      onDrop={(event) => {
        event.preventDefault();
        setDragging(false);
        onUpload([...event.dataTransfer.files]);
      }}
    >
      <div className="p-3">
        <button
          onClick={() => input.current?.click()}
          className="w-full rounded bg-indigo-600 py-2 text-sm font-medium text-white hover:bg-indigo-700"
        >
          Upload PDF
        </button>
        <p className="mt-1 text-center text-xs text-slate-500">or drop files here (25 MB max)</p>
        <input
          ref={input}
          type="file"
          accept="application/pdf,.pdf"
          multiple
          hidden
          onChange={(event) => {
            onUpload([...(event.target.files ?? [])]);
            event.target.value = "";
          }}
        />
        {error && (
          <p role="alert" className="mt-2 text-xs text-red-700">
            {error}
          </p>
        )}
      </div>

      <ul className="flex-1 space-y-2 overflow-y-auto px-3 pb-3">
        {documents.length === 0 && <li className="text-sm text-slate-500">No documents yet.</li>}
        {documents.map((document) => (
          <li key={document.id} className="rounded border border-slate-200 bg-white p-2 text-sm">
            <div className="flex items-start justify-between gap-2">
              <span className="break-all">{document.filename}</span>
              <button
                aria-label={`Delete ${document.filename}`}
                onClick={() => {
                  if (window.confirm(`Delete ${document.filename}?`)) onDelete(document);
                }}
                className="text-slate-400 hover:text-red-600"
              >
                ✕
              </button>
            </div>
            <div className="mt-1 flex items-center gap-2 text-xs text-slate-500">
              <span className={`rounded-full px-2 py-0.5 ${BADGES[document.status]}`}>{document.status}</span>
              {document.status === "ready" && <span>{document.page_count} pages</span>}
              {!document.is_mine && <span className="truncate">{document.owner_email}</span>}
            </div>
            {document.error && <p className="mt-1 text-xs text-red-700">{document.error}</p>}
          </li>
        ))}
      </ul>
    </aside>
  );
}
