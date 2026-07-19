"""Extensible character loading, validation, and prompt assembly."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json
import threading
from typing import Any


class CharacterEngineError(Exception):
    """Base exception for character engine failures."""


class CharacterNotFoundError(CharacterEngineError):
    """Raised when a requested character folder cannot be found."""


class CharacterValidationError(CharacterEngineError):
    """Raised when a character definition is incomplete or invalid."""


@dataclass(frozen=True)
class CharacterProfile:
    name: str
    id: str
    age: str
    gender: str
    role: str
    description: str
    default_expression: str
    default_pose: str


@dataclass(frozen=True)
class CharacterVoice:
    engine: str
    voice: str
    speed: float = 1.0
    pitch: float = 1.0


@dataclass(frozen=True)
class CharacterMetadata:
    version: str
    author: str
    created_at: str


@dataclass(frozen=True)
class CharacterAssets:
    root: Path
    reference_image: Path
    face_image: Path | None
    body_image: Path | None
    positive_prompt: Path
    negative_prompt: Path


@dataclass(frozen=True)
class Character:
    profile: CharacterProfile
    voice: CharacterVoice
    metadata: CharacterMetadata
    assets: CharacterAssets
    positive_prompt: str
    negative_prompt: str


@dataclass(frozen=True)
class _CacheEntry:
    character: Character
    fingerprint: tuple[tuple[str, int | None, int | None], ...]


class CharacterEngine:
    """Loads file-backed character definitions from assets/characters."""

    REQUIRED_FILES = (
        "profile.json",
        "voice.json",
        "metadata.json",
        "reference.png",
        "prompt_positive.txt",
        "prompt_negative.txt",
    )
    OPTIONAL_FILES = ("face.png", "body.png")
    POSITIVE_ADDITIONS = (
        "camera neutral framing",
        "consistent appearance",
        "same face",
        "same clothes",
        "same proportions",
        "high quality animation",
    )

    def __init__(self, characters_dir: str | Path | None = None) -> None:
        base_dir = Path(__file__).resolve().parents[1]
        self.characters_dir = (
            Path(characters_dir)
            if characters_dir
            else base_dir / "assets" / "characters"
        )
        self._cache: dict[str, _CacheEntry] = {}
        self._lock = threading.RLock()

    def list_characters(self) -> list[str]:
        with self._lock:
            if not self.characters_dir.exists():
                return []
            return sorted(
                path.name for path in self.characters_dir.iterdir() if path.is_dir()
            )

    def exists(self, name: str) -> bool:
        with self._lock:
            return self._character_path(name).is_dir()

    def load_all(self) -> dict[str, Character]:
        with self._lock:
            return {name: self.load_character(name) for name in self.list_characters()}

    def load_character(self, name: str) -> Character:
        with self._lock:
            path = self._character_path(name)
            if not path.is_dir():
                raise CharacterNotFoundError(
                    f"Character '{name}' was not found in {self.characters_dir}."
                )
            self.validate_character(name)
            fingerprint = self._fingerprint(path)
            cached = self._cache.get(path.name)
            if cached and cached.fingerprint == fingerprint:
                return cached.character
            character = self._read_character(path)
            self._cache[path.name] = _CacheEntry(
                character=character, fingerprint=fingerprint
            )
            return character

    def reload(self) -> dict[str, Character]:
        with self._lock:
            stale = [
                key for key in self._cache if not (self.characters_dir / key).is_dir()
            ]
            for key in stale:
                self._cache.pop(key, None)
            return self.load_all()

    def build_positive_prompt(self, name: str) -> str:
        with self._lock:
            character = self.load_character(name)
            parts = [character.positive_prompt.strip(), *self.POSITIVE_ADDITIONS]
            return "\n".join(part for part in parts if part)

    def build_negative_prompt(self, name: str) -> str:
        with self._lock:
            return self.load_character(name).negative_prompt.strip()

    def get_reference_image(self, name: str) -> Path:
        return self.load_character(name).assets.reference_image

    def get_face_image(self, name: str) -> Path | None:
        return self.load_character(name).assets.face_image

    def get_body_image(self, name: str) -> Path | None:
        return self.load_character(name).assets.body_image

    def get_voice(self, name: str) -> CharacterVoice:
        return self.load_character(name).voice

    def validate_character(self, name: str) -> bool:
        with self._lock:
            path = self._character_path(name)
            if not path.is_dir():
                raise CharacterNotFoundError(
                    f"Character '{name}' was not found in {self.characters_dir}."
                )
            missing = [
                file_name
                for file_name in self.REQUIRED_FILES
                if not (path / file_name).is_file()
            ]
            if missing:
                raise CharacterValidationError(
                    f"Character '{path.name}' is missing required file(s): {', '.join(missing)}."
                )
            for json_file in ("profile.json", "voice.json", "metadata.json"):
                self._load_json(path / json_file)
            return True

    def _character_path(self, name: str) -> Path:
        direct = self.characters_dir / name
        if direct.exists():
            return direct
        normalized = self._normalize(name)
        if self.characters_dir.exists():
            for child in self.characters_dir.iterdir():
                if child.is_dir() and self._normalize(child.name) == normalized:
                    return child
        return direct

    def _read_character(self, path: Path) -> Character:
        profile = CharacterProfile(**self._load_json(path / "profile.json"))
        voice = CharacterVoice(**self._load_json(path / "voice.json"))
        metadata = CharacterMetadata(**self._load_json(path / "metadata.json"))
        assets = CharacterAssets(
            root=path,
            reference_image=path / "reference.png",
            face_image=(path / "face.png") if (path / "face.png").is_file() else None,
            body_image=(path / "body.png") if (path / "body.png").is_file() else None,
            positive_prompt=path / "prompt_positive.txt",
            negative_prompt=path / "prompt_negative.txt",
        )
        return Character(
            profile=profile,
            voice=voice,
            metadata=metadata,
            assets=assets,
            positive_prompt=(path / "prompt_positive.txt").read_text(encoding="utf-8"),
            negative_prompt=(path / "prompt_negative.txt").read_text(encoding="utf-8"),
        )

    def _fingerprint(
        self, path: Path
    ) -> tuple[tuple[str, int | None, int | None], ...]:
        entries = []
        for file_name in (*self.REQUIRED_FILES, *self.OPTIONAL_FILES):
            file_path = path / file_name
            stat = file_path.stat() if file_path.exists() else None
            entries.append(
                (
                    file_name,
                    stat.st_mtime_ns if stat else None,
                    stat.st_size if stat else None,
                )
            )
        return tuple(entries)

    def _load_json(self, path: Path) -> dict[str, Any]:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise CharacterValidationError(f"Invalid JSON in {path}: {exc}") from exc
        if not isinstance(data, dict):
            raise CharacterValidationError(f"Expected JSON object in {path}.")
        return data

    def _normalize(self, value: str) -> str:
        return "".join(char for char in value.casefold() if char.isalnum())
