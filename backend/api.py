import logging
import uuid
import os
from dotenv import load_dotenv

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from agentic import root_agent


# --------------------------------------------------
# Application Configuration
# --------------------------------------------------
load_dotenv()

app = FastAPI(
    title="ADK Blog Generator API",
    description="AI-powered technical blog generation with Google Search grounding.",
    version="1.0.0",
)

APP_NAME = "write_blog_app"

logger = logging.getLogger(__name__)

ALLOWED_ORIGINS = [
    origin.strip().rstrip("/")
    for origin in os.getenv(
        "ALLOWED_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000"
    ).split(",")
    if origin.strip()
]

# --------------------------------------------------
# CORS Configuration
# --------------------------------------------------

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)



# --------------------------------------------------
# Google ADK Configuration
# --------------------------------------------------

session_service = InMemorySessionService()

runner = Runner(
    agent=root_agent,
    app_name=APP_NAME,
    session_service=session_service,
)


# --------------------------------------------------
# Request and Response Models
# --------------------------------------------------

class BlogRequest(BaseModel):
    topic: str = Field(
        ...,
        min_length=5,
        max_length=300,
        description="Technical topic for article generation",
    )

    codebase_context: str | None = Field(
        default=None,
        description="Optional codebase information",
    )


class BlogResponse(BaseModel):
    session_id: str

    outline: str
    research: str
    blog_post: str

    outline_validation: str
    post_validation: str
    code_validation: str

    article_path: str | None = None

    final_output: str


# --------------------------------------------------
# Health Check
# --------------------------------------------------

@app.get("/api/health")
async def health_check():
    return {
        "status": "ok",
        "service": APP_NAME,
    }


# --------------------------------------------------
# Blog Generation Endpoint
# --------------------------------------------------

@app.post(
    "/api/generate-blog",
    response_model=BlogResponse,
)
async def generate_blog(req: BlogRequest):

    user_id = "web_user"
    session_id = str(uuid.uuid4())

    # Initialize session state
    initial_state = {}

    if req.codebase_context:
        initial_state["codebase_context"] = req.codebase_context

    try:

        # Create a unique session
        await session_service.create_session(
            app_name=APP_NAME,
            user_id=user_id,
            session_id=session_id,
            state=initial_state,
        )

        # Prepare user request
        user_message = types.Content(
            role="user",
            parts=[
                types.Part(
                    text=(
                        "Write a technically accurate, "
                        "research-grounded blog article about: "
                        f"{req.topic}"
                    )
                )
            ],
        )

        marketing_extras = ""

        # Execute the ADK pipeline
        async for event in runner.run_async(
            user_id=user_id,
            session_id=session_id,
            new_message=user_message,
        ):

            if (
                event.is_final_response()
                and event.content
                and event.content.parts
            ):

                marketing_extras = "".join(
                    part.text
                    for part in event.content.parts
                    if part.text
                )

        # Retrieve final session state
        updated_session = await session_service.get_session(
            app_name=APP_NAME,
            user_id=user_id,
            session_id=session_id,
        )

        if updated_session is None:
            raise HTTPException(
                status_code=500,
                detail="Unable to retrieve generated article.",
            )

        state = updated_session.state

        # Check workflow-level errors
        workflow_error = state.get("workflow_error")

        if workflow_error:
            raise HTTPException(
                status_code=422,
                detail=workflow_error,
            )

        # Confirm successful validation
        outline_validation = state.get(
            "outline_validation", ""
        )

        post_validation = state.get(
            "post_validation", ""
        )

        code_validation = state.get(
            "code_validation", ""
        )

        if (
            outline_validation.strip().lower() != "ok"
            or post_validation.strip().lower() != "ok"
            or code_validation.strip().lower() != "ok"
        ):
            raise HTTPException(
                status_code=422,
                detail="Article failed validation.",
            )

        # Confirm article was saved
        article_path = state.get("article_path")

        if not article_path:
            raise HTTPException(
                status_code=500,
                detail="Article was generated but not saved.",
            )

        # Return structured response
        return BlogResponse(
            session_id=session_id,
            outline=state.get("blog_outline", ""),
            research=state.get(
                "documentation_research", ""
            ),
            blog_post=state.get("blog_post", ""),
            outline_validation=outline_validation,
            post_validation=post_validation,
            code_validation=code_validation,
            article_path=article_path,
            final_output=(
                state.get("blog_marketing_copy")
                or marketing_extras
            ),
        )

    except HTTPException:
        raise

    except Exception:
        logger.exception(
            "Blog generation failed for session %s",
            session_id,
        )

        raise HTTPException(
            status_code=500,
            detail="An internal error occurred during blog generation.",
        )