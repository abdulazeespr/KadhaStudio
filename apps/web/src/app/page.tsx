import { HealthStatus } from "./health-status";

export default function Home() {
  return (
    <main className="mx-auto max-w-xl space-y-6 p-8">
      <h1 className="text-2xl font-bold">Kadha Studio</h1>
      <HealthStatus />
    </main>
  );
}
