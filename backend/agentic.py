"""Google ADK grounded technical blog pipeline.

Dependencies: pip install google-adk python-dotenv
.env: GOOGLE_API_KEY=... ; MODEL=gemini-2.5-flash (optional)
Run as an ADK agent package (export root_agent from your package's agent.py).
Approved articles are written to ARTICLES_DIR (default: ./articles).
"""

import ast
import os
import re
from pathlib import Path
from typing import AsyncGenerator

from dotenv import load_dotenv
from google.adk.agents import Agent, BaseAgent, LoopAgent, SequentialAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events import Event, EventActions
from google.adk.tools import google_search

load_dotenv()
MODEL = os.getenv("MODEL", "gemini-2.5-flash")
ARTICLES_DIR = Path(os.getenv("ARTICLES_DIR", "articles"))
STATE_KEYS = (
    "blog_outline", "outline_validation", "documentation_research",
    "blog_post", "post_validation", "code_validation", "article_path",
    "blog_marketing_copy", "workflow_error",
)


def emit(agent: BaseAgent, *, escalate: bool = False) -> Event:
    return Event(author=agent.name, actions=EventActions(escalate=escalate))


class ResetArticleState(BaseAgent):
    """Discard results from previous requests, but not the current user message."""

    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        for key in STATE_KEYS:
            ctx.session.state.pop(key, None)
        yield emit(self)


class StopLoopIfValid(BaseAgent):
    """Escalation exits the containing LoopAgent when the critic says 'ok'."""

    validation_key: str

    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        approved = str(ctx.session.state.get(self.validation_key, "")).strip().lower() == "ok"
        yield emit(self, escalate=approved)


class RequireApproval(BaseAgent):
    """Stop the enclosing workflow when a loop exhausts its retries."""

    validation_key: str
    stage: str

    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        approved = str(ctx.session.state.get(self.validation_key, "")).strip().lower() == "ok"
        if not approved:
            ctx.session.state["workflow_error"] = (
                f"{self.stage} failed validation after the allowed attempts: "
                f"{ctx.session.state.get(self.validation_key, 'no verdict')}"
            )
        yield emit(self, escalate=not approved)


class CheckPythonSyntax(BaseAgent):
    """Deterministically parse Python code fences; does not execute snippets."""

    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        post = str(ctx.session.state.get("blog_post", ""))
        snippets = re.findall(r"```(?:python|py)\s*\n(.*?)```", post, re.I | re.S)
        failures = []
        for index, snippet in enumerate(snippets, start=1):
            try:
                ast.parse(snippet)
            except SyntaxError as exc:
                failures.append(f"Python snippet {index}: line {exc.lineno}: {exc.msg}")
        ctx.session.state["code_validation"] = (
            "ok" if not failures else "retry: " + "; ".join(failures)
        )
        yield emit(self)


class SaveApprovedArticle(BaseAgent):
    """Persist an approved article to a local Markdown file, without overwriting."""

    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        post = str(ctx.session.state.get("blog_post", "")).strip()
        title_match = re.search(r"^#\s+(.+)$", post, flags=re.M)
        title = title_match.group(1).strip() if title_match else "technical-article"
        slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:80] or "article"
        if not post:
            ctx.session.state["workflow_error"] = "Cannot save an empty article."
            yield emit(self, escalate=True)
            return
        try:
            ARTICLES_DIR.mkdir(parents=True, exist_ok=True)
            path = ARTICLES_DIR / f"{slug}.md"
            number = 2
            while path.exists():
                path = ARTICLES_DIR / f"{slug}-{number}.md"
                number += 1
            with path.open("x", encoding="utf-8") as file:
                file.write(post + "\n")
            ctx.session.state["article_path"] = str(path.resolve())
        except OSError as exc:
            ctx.session.state["workflow_error"] = f"Article save failed: {exc}"
            yield emit(self, escalate=True)
            return
        yield emit(self)


blog_planner = Agent(
    name="BlogPlanner", model=MODEL,
    description="Creates a structured technical article outline.",
    instruction="""Create a Markdown outline for the user's requested topic:
    title, short introduction, 4-6 H2 sections (2-3 bullets each), conclusion.
    Incorporate relevant user-provided codebase context when present.
    If prior feedback is provided, address it: {outline_validation?}
    Output only the outline.""",
    output_key="blog_outline",
)

outline_critic = Agent(
    name="OutlineCritic", model=MODEL,
    description="Checks outline structure and relevance.",
    instruction="""Review this outline: {blog_outline}
    Require a title, introduction, 4-6 main sections, 2-3 bullets per section,
    and a conclusion. Respond with exactly 'ok' if approved; otherwise
    respond with 'retry:' and concrete fixes.""",
    output_key="outline_validation",
)

robust_blog_planner = LoopAgent(
    name="RobustBlogPlanner",
    sub_agents=[blog_planner, outline_critic,
                StopLoopIfValid(name="CheckOutlineLoop", validation_key="outline_validation")],
    max_iterations=3,
)

documentation_researcher = Agent(
    name="DocumentationResearcher", model=MODEL,
    description="Grounds library usage in current official documentation.",
    instruction="""Research the user's topic using Google Search, based on this outline:
    {blog_outline}
    Prioritize official docs, release notes, and maintainer repositories.
    Verify package names, supported versions, imports, signatures, options,
    CLI syntax, deprecations and replacements. Attach actual source URLs
    to each important finding. Never fabricate versions, APIs or links.
    Distinguish unverified details clearly. Return concise Markdown with
    sections for versions, API syntax, examples, deprecations, source URLs,
    and caveats. Search before responding.""",
    tools=[google_search], output_key="documentation_research",
)

blog_writer = Agent(
    name="BlogWriter", model=MODEL,
    description="Writes an article using the grounded documentation.",
    instruction="""Write a complete Markdown article for experienced software engineers.
    Outline: {blog_outline}
    Research and authoritative source URLs: {documentation_research}
    Prior review feedback: {post_validation?}
    Prior syntax check feedback: {code_validation?}
    Follow the outline; explain how and why; use concise examples and inline
    citations for version-sensitive claims. Use verified APIs only. Do not
    guess syntax or claim that untested snippets have been executed.
    Make Python code fences syntactically complete and self-contained.
    Output only the article, without an enclosing Markdown fence.""",
    output_key="blog_post",
)

blog_post_critic = Agent(
    name="BlogPostCritic", model=MODEL,
    description="Reviews accuracy, structure, citations and code examples.",
    instruction="""Review this outline: {blog_outline}
    Verified research: {documentation_research}
    Article: {blog_post}
    Python syntax result: {code_validation}
    Require an introduction, matching sections, conclusion, technical clarity,
    cited version-sensitive claims and APIs consistent with the research.
    Reject if Python syntax result is not 'ok'. Flag unsupported code,
    incorrect signatures, invented links, and deprecated APIs presented as current.
    Respond with exactly 'ok' if approved, otherwise 'retry:' and specific fixes.
    This review does not prove that examples run successfully.""",
    output_key="post_validation",
)

# Syntax check runs before the critic, so failed Python syntax becomes retry feedback.
robust_blog_writer = LoopAgent(
    name="RobustBlogWriter",
    sub_agents=[blog_writer, CheckPythonSyntax(name="CheckPythonSyntax"),
                blog_post_critic,
                StopLoopIfValid(name="CheckPostLoop", validation_key="post_validation")],
    max_iterations=3,
)

blog_marketing_agent = Agent(
    name="BlogMarketingAgent", model=MODEL,
    description="Produces promotional copy for an approved, saved article.",
    instruction="""Approved article: {blog_post}
    Saved Markdown file: {article_path}
    Output exactly three alternative titles and two tweet-length promotional
    hooks. Include the saved article path on one final line. Do not repeat
    the article or make claims unsupported by it.""",
    output_key="blog_marketing_copy",
)

root_agent = SequentialAgent(
    name="Blogger",
    description="Grounded technical blogging with bounded retries and persistence.",
    sub_agents=[
        ResetArticleState(name="ResetArticleState"),
        robust_blog_planner,
        RequireApproval(name="RequireOutlineApproval", validation_key="outline_validation", stage="Outline"),
        documentation_researcher,
        robust_blog_writer,
        RequireApproval(name="RequirePostApproval", validation_key="post_validation", stage="Article"),
        SaveApprovedArticle(name="SaveApprovedArticle"),
        blog_marketing_agent,
    ],
)
