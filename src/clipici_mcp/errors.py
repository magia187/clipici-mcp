"""Human-readable error normalization.

Ported from mobile/src/lib/api/client.ts so an MCP tool surfaces the backend's
Romanian message (or its FastAPI 422 validation array) as readable text, never
`[object Object]` or a raw JSON blob. No `mcp` dependency — standalone testable.
"""
from __future__ import annotations

from typing import Any

# Mirrors the statusMessages map in the mobile client. None = prefer the
# server-provided detail (e.g. 422 validation messages).
_STATUS_MESSAGES: dict[int, str | None] = {
    400: "Cerere invalidă. Verifică datele introduse.",
    401: "Autentificare eșuată. Verifică CLIPICI_API_KEY (cheia ta clpc_live_…).",
    402: "Ai depășit limita lunară. Fă upgrade pentru mai multe minute.",
    403: "Nu ai acces la această resursă.",
    404: "Resursa nu a fost găsită.",
    413: "Fișierul este prea mare.",
    422: None,
    429: "Prea multe cereri. Așteaptă un moment și reîncearcă.",
    500: "Eroare internă de server. Încearcă din nou.",
    502: "Serverul nu răspunde. Verifică conexiunea.",
    503: "Serviciul este temporar indisponibil. Reîncearcă în câteva momente.",
}


class ClipiciError(Exception):
    """A tool-facing error with an optional HTTP status code."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def format_api_error(body: Any, status: int | None = None) -> str:
    """Normalize a FastAPI error body (`{detail: str | [{msg}]}`) to a string."""
    detail = body.get("detail") if isinstance(body, dict) else None

    if isinstance(detail, str) and detail.strip():
        return detail

    if isinstance(detail, list):
        msgs: list[str] = []
        for e in detail:
            if isinstance(e, dict) and isinstance(e.get("msg"), str):
                msgs.append(e["msg"])
            elif isinstance(e, str):
                msgs.append(e)
        msgs = [m for m in msgs if m and m.strip()]
        if msgs:
            # de-dupe while preserving order
            return " · ".join(dict.fromkeys(msgs))

    mapped = _STATUS_MESSAGES.get(status) if status is not None else None
    if mapped:
        return mapped
    return f"Eroare {status}" if status else "Eroare server"
