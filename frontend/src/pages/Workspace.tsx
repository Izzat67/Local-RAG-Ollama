import { useCallback, useEffect, useState } from "react";
import type { Api } from "../api/client";
import type { Doc, Me } from "../api/types";
import { Chat } from "../components/Chat";
import { Header } from "../components/Header";
import { HealthBanner } from "../components/HealthBanner";
import { Sidebar } from "../components/Sidebar";

export function Workspace({ api, onLogout }: { api: Api; onLogout: () => void }) {
  const [me, setMe] = useState<Me>();
  const [documents, setDocuments] = useState<Doc[]>([]);
  const [loadError, setLoadError] = useState("");
  const [actionError, setActionError] = useState("");

  const refresh = useCallback(async () => {
    try {
      // /me is retried here too, in case the backend was down at first.
      const [user, list] = await Promise.all([api.me(), api.documents()]);
      setMe(user);
      setDocuments(list);
      setLoadError("");
    } catch (error) {
      setLoadError((error as Error).message);
    }
  }, [api]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  // Poll while something is processing, or after a failed load.
  const waiting = loadError !== "" || documents.some((d) => d.status === "processing");
  useEffect(() => {
    if (!waiting) return;
    const timer = setInterval(refresh, 2000);
    return () => clearInterval(timer);
  }, [waiting, refresh]);

  async function change(action: () => Promise<void>) {
    setActionError("");
    try {
      await action();
    } catch (error) {
      setActionError((error as Error).message);
    }
    await refresh();
  }

  if (!me) {
    return (
      <div className="p-8 text-center text-slate-600">
        <p>{loadError || "Loading…"}</p>
        <button onClick={onLogout} className="mt-4 underline">
          Log out
        </button>
      </div>
    );
  }

  return (
    <div className="flex h-screen flex-col bg-slate-100 text-slate-900">
      <Header me={me} onLogout={onLogout} />
      <HealthBanner />
      <div className="flex min-h-0 flex-1">
        <Sidebar
          documents={documents}
          error={actionError || loadError}
          onUpload={(files) => change(async () => {
            for (const file of files) await api.upload(file);
          })}
          onDelete={(document) => change(() => api.remove(document.id))}
        />
        <Chat api={api} hasReadyDocument={documents.some((d) => d.is_mine && d.status === "ready")} />
      </div>
    </div>
  );
}
