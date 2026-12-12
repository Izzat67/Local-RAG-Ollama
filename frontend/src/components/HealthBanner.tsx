import { useEffect, useState } from "react";
import { getHealth } from "../api/client";

function problemWith(health: Awaited<ReturnType<typeof getHealth>>) {
  if (health.status === "ok") return "";
  if (!health.ollama_reachable) return "Ollama is not running. Start it to upload or ask questions.";
  const missing = Object.keys(health.models).filter((name) => !health.models[name]);
  return `Model not pulled: ${missing.join(", ")}. Run "ollama pull" for it.`;
}

export function HealthBanner() {
  const [problem, setProblem] = useState("");

  useEffect(() => {
    const check = () =>
      getHealth().then(
        (health) => setProblem(problemWith(health)),
        () => setProblem("Can't reach the backend. Is it running on port 8000?"),
      );
    check();
    const timer = setInterval(check, 15_000);
    return () => clearInterval(timer);
  }, []);

  if (!problem) return null;
  return (
    <div role="alert" className="bg-amber-100 px-4 py-2 text-center text-sm text-amber-900">
      {problem}
    </div>
  );
}
