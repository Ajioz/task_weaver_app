import uuid
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from agent import root_agent

app = FastAPI(title="ADK Blog Generator API")

# Allow your Next.js dev server to call this API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

APP_NAME = "write_blog_app"

session_service = InMemorySessionService()

runner = Runner(
    agent=root_agent,
    app_name=APP_NAME,
    session_service=session_service,
)

class BlogRequest(BaseModel):
    topic: str
    codebase_context: str | None = None

class BlogResponse(BaseModel):
    session_id: str
    outline: str
    blog_post: str
    final_output: str

@app.post("/api/generate-blog", response_model=BlogResponse)
async def generate_blog(req: BlogRequest):
    user_id = "web_user"
    session_id = str(uuid.uuid4())

    # Seed initial state (e.g., optional codebase_context used by BlogPlanner)
    initial_state = {}
    if req.codebase_context:
        initial_state["codebase_context"] = req.codebase_context

    await session_service.create_session(
        app_name=APP_NAME,
        user_id=user_id,
        session_id=session_id,
        state=initial_state,
    )

    user_message = types.Content(
        role="user",
        parts=[types.Part(text=f"Write a technical blog post about: {req.topic}")],
    )

    marketing_extras = ""
    try:
        async for event in runner.run_async(
            user_id=user_id,
            session_id=session_id,
            new_message=user_message,
        ):
            if event.is_final_response() and event.content and event.content.parts:
                marketing_extras = "".join(
                    part.text for part in event.content.parts if part.text
                )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    # Fetch updated session state to return structured outline & post separately
    updated_session = await session_service.get_session(
        app_name=APP_NAME, user_id=user_id, session_id=session_id
    )
    state = updated_session.state if updated_session else {}

    return BlogResponse(
        session_id=session_id,
        outline=state.get("blog_outline", ""),
        blog_post=state.get("blog_post", ""),
        final_output=marketing_extras 
    )
