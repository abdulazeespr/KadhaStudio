import Link from "next/link";
import { ProjectView } from "./project-view";

export default async function ProjectPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <main className="mx-auto max-w-3xl space-y-6 p-8">
      <Link href="/" className="text-sm text-neutral-500 hover:underline">
        ← All projects
      </Link>
      <ProjectView id={id} />
    </main>
  );
}
