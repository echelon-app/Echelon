"""Local-only Gemini connectivity check. Run from backend/ with:

    uv run uvicorn local_gemini:app --host 127.0.0.1 --port 8001 --no-proxy-headers
    curl -H "X-Local-Diagnostic: 1" http://127.0.0.1:8001/test/gemini
"""

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel

from app.services.gemini_service import GeminiServiceError, ping_gemini

app = FastAPI(title="Local Gemini diagnostic")


class GeminiTestResponse(BaseModel):
    status: str
    provider: str
    response: str


@app.get("/test/gemini", response_model=GeminiTestResponse)
def test_gemini(request: Request) -> GeminiTestResponse:
    """Verify end-to-end connectivity to the Gemini Agent Platform."""
    # The custom header prevents simple cross-origin browser requests from spending quota.
    if (
        request.client is None
        or request.client.host not in {"127.0.0.1", "::1"}
        or request.url.hostname not in {"127.0.0.1", "::1", "localhost"}
        or request.headers.get("X-Local-Diagnostic") != "1"
    ):
        raise HTTPException(status_code=403)

    try:
        text = ping_gemini()
        return GeminiTestResponse(
            status="ok",
            provider="gemini-agent-platform",
            response=text,
        )
    except GeminiServiceError as exc:
        # Return a structured error body — never expose raw exception details.
        return GeminiTestResponse(
            status="error",
            provider="gemini-agent-platform",
            response=str(exc),
        )
