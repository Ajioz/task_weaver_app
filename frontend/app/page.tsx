"use client";

import { useState, type FormEvent } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import styles from "./page.module.css";

// --------------------------------------------------
// Types
// --------------------------------------------------

interface BlogResult {
  session_id: string;

  outline: string;
  research: string;
  blog_post: string;

  outline_validation: string;
  post_validation: string;
  code_validation: string;

  article_path: string | null;

  final_output: string;
}

type ResultTab =
  | "article"
  | "outline"
  | "research"
  | "validation"
  | "marketing";

// --------------------------------------------------
// Configuration
// --------------------------------------------------

const API_URL = process.env.NEXT_PUBLIC_API_URL?.replace(/\/+$/, "");

// --------------------------------------------------
// Helpers
// --------------------------------------------------

function getErrorMessage(error: unknown): string {
  if (error instanceof Error) {
    return error.message;
  }

  return "An unexpected error occurred.";
}

function createFilename(title: string): string {
  const slug = title
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 80);

  return `${slug || "technical-article"}.md`;
}

function getArticleTitle(markdown: string): string {
  const match = markdown.match(/^#\s+(.+)$/m);

  return match?.[1]?.trim() || "technical-article";
}

function isValidResult(data: unknown): data is BlogResult {
  if (!data || typeof data !== "object") {
    return false;
  }

  const result = data as Record<string, unknown>;

  return (
    typeof result.session_id === "string" &&
    typeof result.outline === "string" &&
    typeof result.research === "string" &&
    typeof result.blog_post === "string" &&
    typeof result.final_output === "string" &&
    typeof result.outline_validation === "string" &&
    typeof result.post_validation === "string" &&
    typeof result.code_validation === "string" &&
    (result.article_path === null || typeof result.article_path === "string")
  );
}

// --------------------------------------------------
// Main Component
// --------------------------------------------------

export default function Home() {
  // Form state
  const [topic, setTopic] = useState("");
  const [context, setContext] = useState("");

  // Request state
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<BlogResult | null>(null);
  const [error, setError] = useState("");

  // UI state
  const [activeTab, setActiveTab] = useState<ResultTab>("article");
  const [copied, setCopied] = useState(false);

  // --------------------------------------------------
  // Generate Blog
  // --------------------------------------------------

  async function handleGenerate(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();

    if (loading) return;

    const cleanTopic = topic.trim();
    const cleanContext = context.trim();

    if (cleanTopic.length < 5) {
      setError("Please enter a topic with at least 5 characters.");
      return;
    }

    if (cleanTopic.length > 300) {
      setError("Blog topic cannot exceed 300 characters.");
      return;
    }

    setLoading(true);
    setError("");
    setResult(null);
    setCopied(false);

    try {
      if (!API_URL) {
        throw new Error(
          "API URL is not configured. Check NEXT_PUBLIC_API_URL.",
        );
      }

      const response = await fetch(`${API_URL}/api/generate-blog`, {
        method: "POST",

        headers: {
          "Content-Type": "application/json",
        },

        body: JSON.stringify({
          topic: cleanTopic,
          codebase_context: cleanContext || null,
        }),
      });

      if (!response.ok) {
        const errorData = await response.json().catch(() => null);

        let message = `Blog generation failed (${response.status}).`;

        if (typeof errorData?.detail === "string") {
          message = errorData.detail;
        } else if (Array.isArray(errorData?.detail)) {
          message = errorData.detail
            .map((item: { msg?: string }) => item.msg || "Validation error")
            .join("; ");
        }

        throw new Error(message);
      }

      const data: unknown = await response.json();

      if (!isValidResult(data)) {
        throw new Error("The API returned an unexpected response format.");
      }

      // Confirm validation results
      const validationPassed =
        data.outline_validation.trim().toLowerCase() === "ok" &&
        data.post_validation.trim().toLowerCase() === "ok" &&
        data.code_validation.trim().toLowerCase() === "ok";

      if (!validationPassed) {
        throw new Error(
          "The generated article did not pass all validation checks.",
        );
      }

      setResult(data);
      setActiveTab("article");
    } catch (err: unknown) {
      setError(getErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }

  // --------------------------------------------------
  // Copy Article
  // --------------------------------------------------

  async function handleCopy() {
    if (!result?.blog_post) return;

    try {
      await navigator.clipboard.writeText(result.blog_post);

      setCopied(true);
    } catch {
      setError("Unable to copy the article to the clipboard.");
    }
  }

  // --------------------------------------------------
  // Download Markdown
  // --------------------------------------------------

  function handleDownload() {
    if (!result?.blog_post) return;

    const title = getArticleTitle(result.blog_post);

    const filename = createFilename(title);

    const blob = new Blob([result.blog_post], {
      type: "text/markdown;charset=utf-8",
    });

    const url = URL.createObjectURL(blob);

    const link = document.createElement("a");

    link.href = url;
    link.download = filename;

    document.body.appendChild(link);

    link.click();

    document.body.removeChild(link);

    URL.revokeObjectURL(url);
  }

  // --------------------------------------------------
  // Markdown Renderer
  // --------------------------------------------------

  function renderMarkdown(content: string) {
    return (
      <article className={styles.markdown}>
        <ReactMarkdown remarkPlugins={[remarkGfm]}>{content}</ReactMarkdown>
      </article>
    );
  }

  // --------------------------------------------------
  // Validation Status
  // --------------------------------------------------

  function renderValidation() {
    if (!result) return null;

    const checks = [
      {
        label: "Outline Validation",
        value: result.outline_validation,
      },
      {
        label: "Article Validation",
        value: result.post_validation,
      },
      {
        label: "Python Syntax Validation",
        value: result.code_validation,
      },
    ];

    return (
      <section className={styles.card}>
        <h2 className={styles.cardHeading}>Validation Results</h2>

        {checks.map((check) => {
          const passed = check.value.trim().toLowerCase() === "ok";

          return (
            <div key={check.label}>
              <p>
                <strong>{check.label}: </strong>

                <span
                  style={{
                    color: passed ? "#15803d" : "#dc2626",
                    fontWeight: 600,
                  }}
                >
                  {passed ? "Passed" : "Failed"}
                </span>
              </p>

              {!passed && <p>{check.value}</p>}
            </div>
          );
        })}

        {result.article_path && (
          <p>
            <strong>Saved Article:</strong> {result.article_path}
          </p>
        )}

        <p>
          <strong>Session ID:</strong> <code>{result.session_id}</code>
        </p>
      </section>
    );
  }

  // --------------------------------------------------
  // Render Active Tab
  // --------------------------------------------------

  function renderActiveTab() {
    if (!result) return null;

    switch (activeTab) {
      case "article":
        return (
          <section className={styles.card}>
            <h2 className={styles.cardHeading}>Full Technical Article</h2>

            {renderMarkdown(result.blog_post)}
          </section>
        );

      case "outline":
        return (
          <section className={`${styles.card} ${styles.outlineCard}`}>
            <h2 className={styles.cardHeading}>Generated Outline</h2>

            {renderMarkdown(result.outline)}
          </section>
        );

      case "research":
        return (
          <section className={styles.card}>
            <h2 className={styles.cardHeading}>Verified Technical Research</h2>

            {renderMarkdown(result.research)}
          </section>
        );

      case "validation":
        return renderValidation();

      case "marketing":
        return (
          <section className={styles.card}>
            <h2 className={styles.cardHeading}>
              Alternate Titles & Social Hooks
            </h2>

            {renderMarkdown(result.final_output)}
          </section>
        );

      default:
        return null;
    }
  }

  // --------------------------------------------------
  // JSX
  // --------------------------------------------------

  return (
    <main className={styles.container}>
      {/* Page Title */}

      <h1 className={styles.title}>TaskWeaver — AI Technical Blog Generator</h1>

      {/* Blog Generation Form */}

      <form onSubmit={handleGenerate} className={styles.form}>
        {/* Topic */}

        <div className={styles.field}>
          <label htmlFor="blog-topic" className={styles.label}>
            Blog Topic
          </label>

          <input
            id="blog-topic"
            type="text"
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            placeholder="e.g., Building Multi-Agent Loops with Google ADK"
            className={styles.input}
            minLength={5}
            maxLength={300}
            required
            disabled={loading}
          />
        </div>

        {/* Optional Context */}

        <div className={styles.field}>
          <label htmlFor="codebase-context" className={styles.label}>
            Codebase Context (Optional)
          </label>

          <textarea
            id="codebase-context"
            value={context}
            onChange={(e) => setContext(e.target.value)}
            placeholder="Paste relevant code snippets or notes to weave into the post..."
            rows={4}
            className={styles.textarea}
            disabled={loading}
          />
        </div>

        {/* Submit */}

        <button
          type="submit"
          disabled={loading}
          className={styles.button}
          aria-busy={loading}
        >
          {loading ? "Researching, Writing & Validating..." : "Generate Post"}
        </button>

        {loading && (
          <p role="status" aria-live="polite">
            Your article is being generated. Research and validation may take
            several minutes.
          </p>
        )}
      </form>

      {/* Error Message */}

      {error && (
        <div className={styles.error} role="alert">
          {error}
        </div>
      )}

      {/* Results */}

      {result && (
        <div className={styles.results}>
          {/* Result Navigation */}

          <nav
            aria-label="Blog generation results"
            style={{
              display: "flex",
              flexWrap: "wrap",
              gap: "10px",
              marginBottom: "20px",
            }}
          >
            {(
              [
                ["article", "Article"],
                ["outline", "Outline"],
                ["research", "Research"],
                ["validation", "Validation"],
                ["marketing", "Marketing"],
              ] as const
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                onClick={() => setActiveTab(key)}
                aria-pressed={activeTab === key}
                style={{
                  padding: "10px 16px",
                  borderRadius: "6px",
                  border: "1px solid #d1d5db",
                  cursor: "pointer",
                  background: activeTab === key ? "#2563eb" : "transparent",
                  color: activeTab === key ? "#ffffff" : "inherit",
                  fontWeight: activeTab === key ? 600 : 400,
                }}
              >
                {label}
              </button>
            ))}
          </nav>

          {/* Article Actions */}

          {activeTab === "article" && (
            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                gap: "10px",
                marginBottom: "20px",
              }}
            >
              <button
                type="button"
                onClick={handleCopy}
                className={styles.button}
              >
                {copied ? "Copied!" : "Copy Article"}
              </button>

              <button
                type="button"
                onClick={handleDownload}
                className={styles.button}
              >
                Download Markdown
              </button>
            </div>
          )}

          {/* Active Result */}

          {renderActiveTab()}
        </div>
      )}
    </main>
  );
}
