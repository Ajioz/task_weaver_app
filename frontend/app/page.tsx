"use client";

import { useState } from "react";
import ReactMarkdown from "react-markdown";

interface BlogResult {
  session_id: string;
  outline: string;
  blog_post: string;
  final_output: string;
}

export default function Home() {
  const [topic, setTopic] = useState("");
  const [context, setContext] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<BlogResult | null>(null);
  const [error, setError] = useState("");

  async function handleGenerate(e: React.FormEvent) {
    e.preventDefault();
    if (!topic.trim()) return;

    setLoading(true);
    setError("");
    setResult(null);

    try {
      const res = await fetch("http://localhost:8000/api/generate-blog", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          topic,
          codebase_context: context.trim() || null,
        }),
      });

      if (!res.ok) {
        const errData = await res.json();
        throw new Error(errData.detail || "Failed to generate blog");
      }

      const data: BlogResult = await res.json();
      setResult(data);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="max-w-4xl mx-auto p-8 space-y-8">
      <h1 className="text-3xl font-bold">AI Technical Blog Generator</h1>

      <form onSubmit={handleGenerate} className="space-y-4">
        <div>
          <label className="block font-medium mb-1">Blog Topic</label>
          <input
            type="text"
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            placeholder="e.g., Building Multi-Agent Loops with Google ADK"
            className="w-full border rounded-lg p-3"
            required
          />
        </div>

        <div>
          <label className="block font-medium mb-1">
            Codebase Context (Optional)
          </label>
          <textarea
            value={context}
            onChange={(e) => setContext(e.target.value)}
            placeholder="Paste relevant code snippets or notes to weave into the post..."
            rows={4}
            className="w-full border rounded-lg p-3 font-mono text-sm"
          />
        </div>

        <button
          type="submit"
          disabled={loading}
          className="bg-black text-white px-6 py-3 rounded-lg font-medium disabled:opacity-50"
        >
          {loading
            ? "Planning & Writing (this takes ~20s)..."
            : "Generate Post"}
        </button>
      </form>

      {error && (
        <div className="p-4 bg-red-50 text-red-700 rounded-lg border border-red-200">
          {error}
        </div>
      )}

      {result && (
        <div className="space-y-8">
          <section className="p-6 border rounded-lg bg-gray-50">
            <h2 className="text-xl font-semibold mb-4">Generated Outline</h2>
            <article className="prose max-w-none">
              <ReactMarkdown>{result.outline}</ReactMarkdown>
            </article>
          </section>

          <section className="p-6 border rounded-lg">
            <h2 className="text-xl font-semibold mb-4">Full Article & Hooks</h2>
            <article className="prose max-w-none">
              <ReactMarkdown>{result.final_output}</ReactMarkdown>
            </article>
          </section>
        </div>
      )}
    </main>
  );
}
