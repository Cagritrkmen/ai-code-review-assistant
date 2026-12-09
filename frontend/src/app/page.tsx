// Milestone 1 placeholder. The real review UI (editor, findings panel,
// filters, states) is built in Milestone 3.
export default function Home() {
  return (
    <main className="mx-auto flex w-full max-w-2xl flex-1 flex-col justify-center gap-4 px-4 py-16">
      <h1 className="text-2xl font-semibold tracking-tight">AI Code Review Assistant</h1>
      <p className="text-zinc-600 dark:text-zinc-400">
        Scaffold only. The API is available at <code className="font-mono">POST /api/reviews</code>,
        proxied to the FastAPI backend.
      </p>
    </main>
  );
}
