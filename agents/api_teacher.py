"""
API-based teacher fallback client.
Tries Groq first (fast, free-tier), falls back to Gemini if Groq fails/rate-limits.
"""

import os
from dotenv import load_dotenv

load_dotenv()


class APITeacher:
    def __init__(
        self,
        groq_model: str | None = None,
        gemini_model: str | None = None,
    ):
        self.groq_model = groq_model or os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
        self.gemini_model = gemini_model or os.getenv("GEMINI_MODEL", "gemini-2.0-flash")

        self._groq_client = None
        self._gemini_client = None

        groq_api_key = os.getenv("GROQ_API_KEY")
        gemini_api_key = os.getenv("GEMINI_API_KEY")

        if groq_api_key:
            try:
                from groq import Groq
                self._groq_client = Groq(api_key=groq_api_key)
            except Exception as e:
                print(f"[api_teacher] Failed to initialize Groq client: {e}")

        if gemini_api_key:
            try:
                import google.generativeai as genai
                genai.configure(api_key=gemini_api_key)
                self._gemini_client = genai.GenerativeModel(self.gemini_model)
            except Exception as e:
                print(f"[api_teacher] Failed to initialize Gemini client: {e}")

    def _call_groq(self, prompt: str, max_tokens: int = 1024) -> str:
        if not self._groq_client:
            raise RuntimeError("Groq client not configured (missing GROQ_API_KEY)")
        response = self._groq_client.chat.completions.create(
            model=self.groq_model,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=max_tokens,
        )
        return response.choices[0].message.content

    def _call_gemini(self, prompt: str, max_tokens: int = 1024) -> str:
        if not self._gemini_client:
            raise RuntimeError("Gemini client not configured (missing GEMINI_API_KEY)")
        response = self._gemini_client.generate_content(
            prompt,
            generation_config={"max_output_tokens": max_tokens},
        )
        return response.text

    def generate(self, prompt: str, max_tokens: int = 1024) -> str:
        """
        Try Groq first. On any failure (rate limit, error, missing key),
        fall back to Gemini. Raises if both fail.
        """
        try:
            return self._call_groq(prompt, max_tokens=max_tokens)
        except Exception as groq_err:
            print(f"[api_teacher] Groq failed ({groq_err}), falling back to Gemini...")
            try:
                return self._call_gemini(prompt, max_tokens=max_tokens)
            except Exception as gemini_err:
                raise RuntimeError(
                    f"Both teachers failed. Groq error: {groq_err} | Gemini error: {gemini_err}"
                )


if __name__ == "__main__":
    teacher = APITeacher()
    result = teacher.generate("Write a Python function that reverses a string.")
    print(result)