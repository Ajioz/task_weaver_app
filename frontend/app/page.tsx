"use client";

import { useState } from "react";
import ReactMarkdown from "react-markdown";
import styles from "./page.module.css";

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
    <main className={styles.container}>
      <h1 className={styles.title}>TaskWeaver — AI Technical Blog Generator</h1>

      <form onSubmit={handleGenerate} className={styles.form}>
        <div className={styles.field}>
          <label className={styles.label}>Blog Topic</label>
          <input
            type="text"
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            placeholder="e.g., Building Multi-Agent Loops with Google ADK"
            className={styles.input}
            required
          />
        </div>

        <div className={styles.field}>
          <label className={styles.label}>Codebase Context (Optional)</label>
          <textarea
            value={context}
            onChange={(e) => setContext(e.target.value)}
            placeholder="Paste relevant code snippets or notes to weave into the post..."
            rows={4}
            className={styles.textarea}
          />
        </div>

        <button type="submit" disabled={loading} className={styles.button}>
          {loading ? "Planning & Writing (~20s)..." : "Generate Post"}
        </button>
      </form>

      {error && <div className={styles.error}>{error}</div>}

      {result && (
        <div className={styles.results}>
          <section className={`${styles.card} ${styles.outlineCard}`}>
            <h2 className={styles.cardHeading}>Generated Outline</h2>
            <article className={styles.markdown}>
              <ReactMarkdown>{result.outline}</ReactMarkdown>
            </article>
          </section>

          <section className={styles.card}>
            <h2 className={styles.cardHeading}>Full Technical Article</h2>
            <article className={styles.markdown}>
              <ReactMarkdown>{result.blog_post}</ReactMarkdown>
            </article>
          </section>

          <section className={styles.card}>
            <h2 className={styles.cardHeading}>
              Alternate Titles & Social Hooks
            </h2>
            <article className={styles.markdown}>
              <ReactMarkdown>{result.final_output}</ReactMarkdown>
            </article>
          </section>
        </div>
      )}
    </main>
  );
}
