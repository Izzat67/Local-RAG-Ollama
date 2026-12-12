import { HealthBanner } from "../components/HealthBanner";

export function Landing({ message, onSignIn }: { message: string; onSignIn: () => void }) {
  return (
    <div className="min-h-screen bg-slate-100 text-slate-900">
      <HealthBanner />
      <div className="mx-auto mt-24 max-w-sm rounded-xl bg-white p-8 text-center shadow">
        <h1 className="text-xl font-semibold">Local PDF RAG</h1>
        <p className="mt-2 text-sm text-slate-600">Ask questions about your PDFs. Everything stays on this computer.</p>
        {message && (
          <p role="alert" className="mt-4 text-sm text-red-700">
            {message}
          </p>
        )}
        <button onClick={onSignIn} className="mt-6 w-full rounded bg-indigo-600 py-2 font-medium text-white hover:bg-indigo-700">
          Sign in with Okta
        </button>
      </div>
    </div>
  );
}
