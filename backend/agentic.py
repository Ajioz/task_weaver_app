"""Grounded technical blogging workflow built with Google Agent Development Kit.

Install: pip install google-adk python-dotenv
Configure GOOGLE_API_KEY and optionally MODEL in .env.
Run using your preferred ADK runner (for example, adk web from a project
where this module is exposed as the agent entrypoint).
"""

import datetime
import os
from typing import AsyncGenerator

from dotenv import load_dotenv
from google.adk.agents import Agent, BaseAgent, LoopAgent, SequentialAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events import Event, EventActions
from google.adk.tools import google_search

load_dotenv()

# Select a model that supports the built-in Google Search tool in your ADK setup.
MODEL = os.getenv("MODEL", "gemini-2.5-flash")


class StopLoopIfValid(BaseAgent):
    """Escalate from a LoopAgent only when its critic returns exactly 'ok'."""

    validation_key: str

    async def _run_async_impl(
        self, ctx: InvocationContext
    ) -> AsyncGenerator[Event, None]:
        result = str(ctx.session.state.get(self.validation_key, "")).strip().lower()
        yield Event(
            author=self.name,
            actions=EventActions(escalate=(result == "ok")),
        )


# Stage 1: Plan and validate the outline.
blog_planner = Agent(
    name="BlogPlanner",
    model=MODEL,
    description="Creates a practical, skimmable Markdown outline.",
    instruction="""
    You are a technical content strategist. Use the user's requested topic.
    Produce a Markdown outline with a title, short introduction, 4-6 main
    sections (each with 2-3 bullets), and a conclusion.
    If codebase_context is provided in the conversation, incorporate it.
    Address any feedback in {outline_validation?}.
    Return only the Markdown outline.
    """,
    output_key="blog_outline",
)

outline_critic = Agent(
    name="OutlineCritic",
    model=MODEL,
    description="Checks the outline's structure and usefulness.",
    instruction="""
    Validate this outline:
    {blog_outline}

    It must contain a title, introduction, 4-6 main sections with 2-3
    bullets each, and a conclusion. Respond with exactly 'ok' if valid.
    Otherwise respond with 'retry:' followed by concrete fixes.
    """,
    output_key="outline_validation",
)

robust_blog_planner = LoopAgent(
    name="RobustBlogPlanner",
    description="Retries planning until validation passes or the limit is reached.",
    sub_agents=[
        blog_planner,
        outline_critic,
        StopLoopIfValid(name="CheckOutlineLoop", validation_key="outline_validation"),
    ],
    max_iterations=3,
)


# Stage 2: Ground technical details in current external documentation.
# Keep google_search on its own LLM agent. The surrounding SequentialAgent
# shares session state through output_key without requiring AgentTool calls.
documentation_researcher = Agent(
    name="DocumentationResearcher",
    model=MODEL,
    description="Checks official documentation for current library/API syntax.",
    instruction="""
    Research the user's technical topic and this outline:
    {blog_outline}

    You MUST use Google Search before producing the research report.
    Prioritize official library documentation, official release notes,
    official repositories, and maintainers' migration guides. Verify:
    - Relevant libraries and their latest stable versions, if available.
    - Correct package names, imports, function signatures, and parameters.
    - Actual configuration and CLI syntax.
    - Deprecations, version-specific differences, and replacements.
    - Small, attributable implementation examples.

    Record source URLs next to the facts they support. Include the version
    and date when the source provides them. Do not invent facts, versions,
    imports, methods, or URLs. If something cannot be verified, say so.
    Distinguish official documentation from third-party examples.

    Return Markdown under these headings:
    ## Verified Libraries and Versions
    ## Verified Imports and API Syntax
    ## Implementation Examples
    ## Deprecated or Changed APIs
    ## Official Documentation Sources
    ## Unverified Details and Caveats
    """,
    tools=[google_search],
    output_key="documentation_research",
)


# Stage 3: Write and validate the grounded article.
blog_writer = Agent(
    name="BlogWriter",
    model=MODEL,
    description="Writes a technical article grounded in verified documentation.",
    instruction="""
    Write a complete Markdown article following this outline:
    {blog_outline}

    Verified documentation research:
    {documentation_research}

    Audience: experienced software engineers. Explain how and why.
    Follow the outline's H2/H3 structure, with an introduction and conclusion.
    Use only verified library names, import paths, methods, parameters,
    commands, and configuration syntax for concrete implementation examples.
    Respect the documented versions and avoid deprecated APIs unless
    explicitly explaining a migration. Cite official source URLs inline
    near version-sensitive technical claims and code examples.
    If the research is inconclusive, state the limitation instead of
    guessing or presenting unverified code as working.
    Address specific feedback in {post_validation?}.
    Output only the complete Markdown article, without a wrapping code fence.
    """,
    output_key="blog_post",
)

blog_post_critic = Agent(
    name="BlogPostCritic",
    model=MODEL,
    description="Reviews article quality and consistency with the research.",
    instruction="""
    Check this outline:
    {blog_outline}

    Check this verified research:
    {documentation_research}

    Review this article:
    {blog_post}

    Require an introduction, clear sections matching the outline, a
    conclusion, technical clarity, and correct use of the research.
    Flag unverified code syntax, unsupported version claims, deprecated
    APIs presented as current, and missing citations for technical claims.
    Respond with exactly 'ok' if it passes. Otherwise respond with
    'retry:' followed by specific, actionable corrections.
    """,
    output_key="post_validation",
)

robust_blog_writer = LoopAgent(
    name="RobustBlogWriter",
    description="Retries writing until the article passes or the limit is reached.",
    sub_agents=[
        blog_writer,
        blog_post_critic,
        StopLoopIfValid(name="CheckPostLoop", validation_key="post_validation"),
    ],
    max_iterations=3,
)


# Stage 4: Preserve the original root agent's concise user-facing response.
blog_marketing_agent = Agent(
    name="BlogMarketingAgent",
    model=MODEL,
    description="Creates alternative titles and short promotional hooks.",
    instruction="""
    Based only on the completed article below:
    {blog_post}

    Output exactly three alternative article titles and two tweet-length
    promotional hooks. Do not reproduce or rewrite the article.
    Avoid claims that are not supported by the article.
    """,
    output_key="blog_marketing_copy",
)


# Sequential execution ensures that output_key values are available to
# downstream agents in the same invocation/session state.
root_agent = SequentialAgent(
    name="Blogger",
    description=(
        "Plans, researches, writes, critiques, and promotes grounded "
        "technical blog articles."
    ),
    sub_agents=[
        robust_blog_planner,
        documentation_researcher,
        robust_blog_writer,
        blog_marketing_agent,
    ],
)

# The generated outline, research report, article, validation results, and
# marketing copy are available in session.state under their output_key names.
# The final visible response comes from BlogMarketingAgent, as requested.
