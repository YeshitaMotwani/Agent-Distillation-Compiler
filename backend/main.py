"""
FastAPI backend for Agent Distillation Compiler.
In cloud/API mode (SKIP_OLLAMA=1), uses the real ComplexityRouter (models/router.pkl)
to predict student vs. teacher routing, then generates code via agents/teacher_router.py.
"""

import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from agents.teacher_router import call_teacher
from inference.router import ComplexityRouter

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROUTER_PATH = os.path.join(PROJECT_ROOT, "models", "router.pkl")

app = FastAPI(
    title="Agent Distillation Compiler API",
    description="Hybrid student/teacher code generation with complexity routing.",
    version="1.0.0",
)

allowed_origins = [
    origin.strip().strip('"').strip("'").rstrip("/")
    for origin in os.environ.get("ALLOWED_ORIGINS", "http://localhost:3000").split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

router: ComplexityRouter | None = None


def _clean_code_output(text: str) -> str:
    """Return raw Python code even if the model wraps it in markdown fences/prose."""
    stripped = text.strip()
    single_block = re.match(
        r"^```(?:python|py)?\s*\n(.*?)\n?```$",
        stripped,
        flags=re.DOTALL | re.IGNORECASE,
    )
    if single_block:
        return single_block.group(1).strip()

    blocks = re.findall(
        r"```(?:python|py)?\s*\n(.*?)```",
        stripped,
        flags=re.DOTALL | re.IGNORECASE,
    )
    if blocks:
        return "\n\n".join(block.strip() for block in blocks if block.strip())

    # Handle an opening fence left unclosed on truncation
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:python|py)?\s*\n?", "", stripped, flags=re.IGNORECASE)
        stripped = re.sub(r"\n?```$", "", stripped)
    return stripped.strip()


@app.on_event("startup")
def load_router():
    global router
    if os.path.exists(ROUTER_PATH):
        router = ComplexityRouter.load(ROUTER_PATH)
        print(f"Loaded router from {ROUTER_PATH}")
    else:
        print(f"Warning: {ROUTER_PATH} not found; defaulting to 'student' route.")
        router = ComplexityRouter()


class GenerateRequest(BaseModel):
    problem: str
    max_new_tokens: int = 512
    force_route: str | None = None


class GenerateResponse(BaseModel):
    code: str
    route: str
    latency_seconds: float


@app.get("/health")
def health():
    return {
        "status": "ok",
        "router_loaded": router is not None and router.fitted,
        "mode": "api_fallback" if os.environ.get("SKIP_OLLAMA") else "local_ollama_with_fallback",
    }


@app.post("/generate", response_model=GenerateResponse)
def generate(request: GenerateRequest):
    if router is None:
        raise HTTPException(status_code=503, detail="Router not loaded yet.")
    if not request.problem.strip():
        raise HTTPException(status_code=400, detail="Problem cannot be empty.")

    t0 = time.time()
    route = (
        request.force_route
        if request.force_route in ("student", "teacher")
        else router.predict(request.problem)
    )

    if route == "teacher":
        prompt = (
            "Write clean, well-documented Python code for the problem below. "
            "Include a brief docstring outlining your approach, concise inline comments, "
            "and a small example inside `if __name__ == '__main__':`. "
            "Output ONLY valid Python code with no markdown prose or triple-backtick fences.\n\n"
            f"Problem:\n{request.problem}"
        )
    else:
        prompt = (
            "Solve the following problem concisely in Python. "
            "Output ONLY valid Python code with no markdown prose, explanations, or triple-backtick fences.\n\n"
            f"Problem:\n{request.problem}"
        )

    # Keep a 3072-token floor so reasoning tokens + lengthy solutions don't clip mid-code
    max_tokens = min(max(request.max_new_tokens, 3072), 4096)

    try:
        raw_output = call_teacher(prompt, max_tokens=max_tokens)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Generation failed: {e}")

    code = _clean_code_output(raw_output)
    latency = time.time() - t0
    return GenerateResponse(
        code=code,
        route=route,
        latency_seconds=round(latency, 3),
    )


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)