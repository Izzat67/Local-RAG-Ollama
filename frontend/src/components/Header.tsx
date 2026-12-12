import type { Me } from "../api/types";

export function Header({ me, onLogout }: { me: Me; onLogout: () => void }) {
  return (
    <header className="flex items-center justify-between border-b border-slate-200 bg-white px-4 py-3">
      <h1 className="font-semibold">Local PDF RAG</h1>
      <div className="flex items-center gap-3 text-sm">
        <span>{me.name || me.email}</span>
        {me.groups.map((group) => (
          <span key={group} className="rounded-full bg-indigo-100 px-2 py-0.5 text-xs text-indigo-800">
            {group}
          </span>
        ))}
        <button onClick={onLogout} className="rounded border border-slate-300 px-3 py-1 hover:bg-slate-50">
          Log out
        </button>
      </div>
    </header>
  );
}
