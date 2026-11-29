"""Совместимая HTTP-служба эмбеддингов one-s-mcp для Linux."""

__version__ = "0.1.1"

__all__ = ["Settings", "EmbeddingsEngine", "build_server", "main", "__version__"]

from .config import Settings
from .engine import EmbeddingsEngine
from .server import build_server, main
