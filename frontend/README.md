# Agent Distillation Compiler — Frontend

Next.js web interface for the [Agent Distillation Compiler](../README.md) project, built with Tailwind CSS, Recharts, and Framer Motion.

- **Live Site:** https://agent-distillation-compiler.vercel.app
- **Interactive Demo:** https://agent-distillation-compiler.vercel.app/demo
- **Backend API:** https://agent-distillation-compiler.onrender.com

## Pages

- `/` — landing page with hero, feature cards, and pipeline overview
- `/demo` — live code generation against the FastAPI backend (`ComplexityRouter` + Groq/Gemini fallback in cloud mode) with route, latency, and copy/download support
- `/benchmarks` — pass@1 comparison, latency, VRAM footprint, CUDA vs. Vulkan throughput, DPO improvement, and router accuracy charts
- `/architecture` — pipeline walkthrough, tech stack, and bugs found & fixed
- `/about` — team roles and project overview

## Local Development

1. Start the FastAPI backend from the repository root (see the root `README.md`), listening on `http://localhost:8000`.
2. Create `frontend/.env.local`:
   ```env
   NEXT_PUBLIC_API_URL=http://localhost:8000
   ```
3. Install dependencies and start the dev server:
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
4. Open [http://localhost:3000](http://localhost:3000).

## Environment Variables

| Variable | Description | Example |
|---|---|---|
| `NEXT_PUBLIC_API_URL` | Base URL of the FastAPI backend (trailing slashes are stripped automatically in `lib/api.js`) | `https://agent-distillation-compiler.onrender.com` |

## Deployment (Vercel)

- **Root Directory:** `frontend`
- **Build Command / Output:** Next.js defaults
- **Environment Variable:** `NEXT_PUBLIC_API_URL` set to the deployed Render backend URL (no trailing slash). Because `NEXT_PUBLIC_*` values are inlined at build time, trigger a fresh redeploy after changing it.
- **CORS:** Ensure the Vercel origin (e.g. `https://agent-distillation-compiler.vercel.app`) is included in the backend's `ALLOWED_ORIGINS` environment variable on Render.