"""Совместимая HTTP-служба эмбеддингов one-s-mcp для Linux."""

# Единственный источник версии: её же читает hatchling при сборке пакета
# ([tool.hatch.version] в pyproject.toml), поэтому метаданные и код не разъедутся.
__version__ = "0.1.8"

__all__ = ["Settings", "EmbeddingsEngine", "build_server", "main", "__version__"]

from .config import Settings
from .engine import EmbeddingsEngine
from .server import build_server, main
