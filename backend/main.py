"""
FastAPI backend for Agent Distillation Compiler.
In cloud/API mode (SKIP_OLLAMA=1), uses the real ComplexityRouter (models/router.pkl)
to predict student vs. teacher routing, then generates code via agents/teacher_router.py.
"""

import os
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
    origin.strip()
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
            "You are an expert Python engineer. Briefly plan your approach, then write clean, "
            "correct Python code that solves the following problem.\n\n"
            f"Problem:\n{request.problem}"
        )
    else:
        prompt = f"Problem:\n{request.problem}\n\nSolve this concisely in Python."

    try:
        code = call_teacher(prompt)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Generation failed: {e}")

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