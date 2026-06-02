"""Minimal runner for demo mode - only project_root_from_file is needed."""

from pathlib import Path


def project_root_from_file(app_file: Path) -> Path:
    p = app_file.resolve()
    if p.parent.name == "pages":
        return p.parents[2]
    return p.parents[1]


def run_wrapper(*args, **kwargs):
    """Stub - pipeline execution disabled in demo mode."""
    return 1, "[DEMO] Pipeline execution disabled in cloud demo."
