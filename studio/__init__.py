"""Core package for the MinikFistik local AI animation studio."""

from .config import StudioConfig
from .memory import (
    CameraMemory,
    CharacterMemory,
    DialogueMemory,
    EnvironmentMemory,
    EpisodeMemory,
    KnowledgeGraph,
    LearningMemory,
    MemoryStore,
    SceneMemory,
    StatisticsMemory,
    VocabularyMemory,
)
from .memory_engine import MemoryEngine
from .progress import ProgressEngine
from .audio import AudioEngine
from .animation import AnimationEngine
from .production import ProductionController

__all__ = [
    "StudioConfig",
    "AudioEngine",
    "AnimationEngine",
    "StudioController",
    "ProductionController",
    "CameraMemory",
    "CharacterMemory",
    "DialogueMemory",
    "EnvironmentMemory",
    "EpisodeMemory",
    "KnowledgeGraph",
    "LearningMemory",
    "MemoryEngine",
    "MemoryStore",
    "ProgressEngine",
    "SceneMemory",
    "StatisticsMemory",
    "VocabularyMemory",
]


def __getattr__(name: str):
    if name == "StudioController":
        from .controller import StudioController

        return StudioController
    raise AttributeError(f"module 'studio' has no attribute {name!r}")
