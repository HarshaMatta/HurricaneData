"""
Interactive Climatology Map Viewer Package
Provides a local HTTP server and data adapter for interactive HURDAT2 climatology exploration.
"""

from .adapter import ClimatologyAdapter, get_default_adapter


def __getattr__(name: str):
    if name == "run_server":
        from .server import run_server
        return run_server
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = ["ClimatologyAdapter", "get_default_adapter", "run_server"]
