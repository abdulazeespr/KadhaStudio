import { HealthStatus } from "./health-status";
import { Projects } from "./projects";

export default function Home() {
  return (
    <main className="mx-auto max-w-2xl space-y-6 p-8">
      <h1 className="text-2xl font-bold">Kadha Studio</h1>
      <Projects />
      <details className="text-sm">
        <summary className="cursor-pointer text-neutral-500">System health</summary>
        <div className="mt-3">
          <HealthStatus />
        </div>
      </details>
    </main>
  );
}
