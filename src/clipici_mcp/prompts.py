"""Guided prompts that turn the multi-step async workflow into one click."""
from __future__ import annotations

from .deps import Deps


def register(mcp, deps: Deps) -> None:
    @mcp.prompt(title="Fă clipuri virale")
    def make_viral_clips(source: str, style: str = "") -> str:
        """Guided workflow: turn a video (local path or URL) into viral clips."""
        style_line = f"\nStil de subtitrare dorit: {style}" if style else ""
        is_url = source.strip().lower().startswith(("http://", "https://"))
        arg = "url" if is_url else "file_path"
        return (
            "Folosește serverul MCP Clipici pentru a transforma acest video în clipuri "
            "virale cu subtitrări în română.\n\n"
            f"Sursă: {source}{style_line}\n\n"
            "Pași:\n"
            f"1. Apelează clipici_create_clips cu {arg}=\"{source}\""
            f"{' și caption_style corespunzător stilului cerut' if style else ''}.\n"
            "2. Apelează clipici_wait_for_job cu job_id-ul primit și așteaptă să se termine.\n"
            "3. Apelează clipici_list_clips ca să vezi clipurile generate.\n"
            "4. Descarcă cele mai bune 3 clipuri (după virality_score) cu "
            "clipici_download_clip, salvându-le în ./clips/.\n"
            "5. Rezumă pe scurt titlul și scorul de viralitate al fiecărui clip descărcat."
        )
