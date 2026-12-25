import datetime
import os

from typing import AsyncGenerator
from dotenv import load_dotenv
from google.adk.agents import Agent, BaseAgent, LoopAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events import Event, EventActions
from google.adk.tools import agent_tool

# --- Env Config -----------------------------------------
load_dotenv()

# Ensure GOOGLE_API_KEY is set in your .env file
MODEL = os.getenv("MODEL", "gemini-3.5-flash-lite")



# --- Loop Termination Helper ----------------------------
class StopLoopIfValid(BaseAgent):
    """Checks the critic's output in session state and escalates to break the loop if 'ok'."""

    validation_key: str

    async def _run_async_impl(
        self, ctx: InvocationContext
    ) -> AsyncGenerator[Event, None]:
        result = str(ctx.session.state.get(self.validation_key, "")).strip().lower()
        is_valid = result == "ok"
        yield Event(
            author=self.name,
            actions=EventActions(escalate=is_valid),
        )

"""
# same above
class StopLoopIfValid(BaseAgent):
    validation_key: str

    def __init__(self, name: str, validation_key: str):
        super().__init__(
            name=name,
            validation_key=validation_key
        )

    async def _run_async_impl(
        self, ctx: InvocationContext
    ) -> AsyncGenerator[Event, None]:

        result = str(
            ctx.session.state.get(self.validation_key, "")
        ).strip().lower()

        yield Event(
            author=self.name,
            actions=EventActions(
                escalate=(result == "ok")
            ),
        )
"""


# --- Sub-Agent: Planner ---------------------------------
blog_planner = Agent(
    name="BlogPlanner",
    model=MODEL,
    description="Creates a practical, skimmable outline in Markdown.",
    instruction="""
    You are a technical content strategist. Produce a clear Markdown outline with:
    - Title
    - Short intro
    - 4 - 6 main sections (each with 2-3 bullets)
    - Conclusion

    If `codebase_context` exists in state, weave in specific sections or snippets.
    If previous feedback exists in `{outline_validation?}`, address those issues.
    Return only the outline in Markdown.
    """,
    output_key="blog_outline",
)

outline_critic = Agent(
    name="OutlineCritic",
    model=MODEL,
    description="Validates that the outline is usable.",
    instruction="""
    Check the outline below:
    {blog_outline}

    If it has a title, intro, 4-6 main sections, and a conclusion, respond with the exact word: ok
    Otherwise, respond with "retry:" followed by the missing pieces.
    """,
    output_key="outline_validation",
)

robust_blog_planner = LoopAgent(
    name="RobustBlogPlanner",
    description="Retries planning until validation passes or max iterations are reached.",
    sub_agents=[
        blog_planner,
        outline_critic,
        StopLoopIfValid(
            name="CheckOutlineLoop", validation_key="outline_validation"
        ),
    ],
    max_iterations=3,
)


# --- Sub-Agent: Writer ----------------------------------
blog_writer = Agent(
    name="BlogWriter",
    model=MODEL,
    description="Writes a technical blog post from the outline.",
    instruction="""
    Write a complete Markdown article from the outline below:
    {blog_outline}

    Guidelines:
    - Audience: Software engineers; skip basics and focus on practical insight.
    - Explain both the "how" and the "why".
    - Include concise code snippets when helpful.
    - Follow the outline's structure (H2/H3).
    - If previous feedback exists in `{post_validation?}`, address those fixes.
    - Output only the final article in Markdown (do not wrap the whole post in a ```markdown code fence).
    """,
    output_key="blog_post",
)

blog_post_critic = Agent(
    name="BlogPostCritic",
    model=MODEL,
    description="Validates the final post.",
    instruction="""
    Check the blog post below for an intro, clear sections matching the outline, a conclusion, and technical clarity:
    {blog_post}

    If it passes, respond with the exact word: ok
    Otherwise, respond with "retry:" followed by specific fixes needed.
    """,
    output_key="post_validation",
)

robust_blog_writer = LoopAgent(
    name="RobustBlogWriter",
    description="Retries writing until validation passes or max iterations are reached.",
    sub_agents=[
        blog_writer,
        blog_post_critic,
        StopLoopIfValid(
            name="CheckPostLoop", validation_key="post_validation"
        ),
    ],
    max_iterations=3,
)


# --- Expose Sub-Agents as Tools -------------------------
AgentTool = agent_tool.AgentTool
planner_tool = AgentTool(agent=robust_blog_planner)
writer_tool = AgentTool(agent=robust_blog_writer)


# --- Root Agent -----------------------------------------
root_agent = Agent(
    name="Blogger",
    model=MODEL,
    description="Multi-agent blogger that plans and writes technical articles.",
    instruction=f"""
    When the user provides a topic:
    1) Call the `RobustBlogPlanner` tool to generate the outline.
    2) Call the `RobustBlogWriter` tool to produce the full draft.
    3) Do NOT rewrite or repeat the blog post. Output ONLY 3 alternate titles and 2 tweet-length hooks based on the generated article.

    Current Date: {datetime.datetime.now().strftime("%Y-%m-%d")}
    """,
    tools=[
        planner_tool,
        writer_tool,
    ],
)
