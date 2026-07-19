from concurrent.futures import ThreadPoolExecutor
import json
import shutil
import time
from pathlib import Path

import pytest

from studio.character_engine import (
    CharacterEngine,
    CharacterNotFoundError,
    CharacterValidationError,
    CharacterVoice,
)


def copy_character_tree(tmp_path: Path) -> Path:
    source = Path("assets/characters")
    target = tmp_path / "characters"
    shutil.copytree(source, target)
    return target


def test_loading_character(tmp_path):
    engine = CharacterEngine(copy_character_tree(tmp_path))
    character = engine.load_character("MinikFistik")
    assert character.profile.id == "minik_fistik"
    assert character.assets.reference_image.name == "reference.png"


def test_validation_passes_for_complete_character(tmp_path):
    engine = CharacterEngine(copy_character_tree(tmp_path))
    assert engine.validate_character("BulutDede") is True


def test_missing_required_file_raises_informative_error(tmp_path):
    characters_dir = copy_character_tree(tmp_path)
    (characters_dir / "MinikFistik" / "voice.json").unlink()
    engine = CharacterEngine(characters_dir)
    with pytest.raises(CharacterValidationError, match="voice.json"):
        engine.validate_character("MinikFistik")


def test_missing_character_raises_not_found(tmp_path):
    engine = CharacterEngine(copy_character_tree(tmp_path))
    with pytest.raises(CharacterNotFoundError, match="Unknown"):
        engine.load_character("Unknown")


def test_cache_returns_same_object_when_files_unchanged(tmp_path):
    engine = CharacterEngine(copy_character_tree(tmp_path))
    first = engine.load_character("MinikFistik")
    second = engine.load_character("minik fistik")
    assert first is second


def test_reload_reloads_changed_files(tmp_path):
    characters_dir = copy_character_tree(tmp_path)
    engine = CharacterEngine(characters_dir)
    first = engine.load_character("MinikFistik")
    profile_path = characters_dir / "MinikFistik" / "profile.json"
    data = json.loads(profile_path.read_text(encoding="utf-8"))
    data["description"] = "Updated description."
    time.sleep(0.001)
    profile_path.write_text(json.dumps(data), encoding="utf-8")
    reloaded = engine.reload()["MinikFistik"]
    assert reloaded is not first
    assert reloaded.profile.description == "Updated description."


def test_thread_safety_for_concurrent_loads(tmp_path):
    engine = CharacterEngine(copy_character_tree(tmp_path))
    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(
            executor.map(lambda _: engine.load_character("MinikFistik"), range(32))
        )
    assert all(character is results[0] for character in results)


def test_prompt_generation_adds_consistency_and_quality(tmp_path):
    engine = CharacterEngine(copy_character_tree(tmp_path))
    prompt = engine.build_positive_prompt("MinikFistik")
    assert "cheerful preschool child" in prompt
    assert "camera neutral framing" in prompt
    assert "same face" in prompt
    assert "high quality animation" in prompt


def test_negative_prompt_generation(tmp_path):
    engine = CharacterEngine(copy_character_tree(tmp_path))
    assert "distorted anatomy" in engine.build_negative_prompt("MinikFistik")


def test_voice_loading(tmp_path):
    engine = CharacterEngine(copy_character_tree(tmp_path))
    voice = engine.get_voice("MinikFistik")
    assert isinstance(voice, CharacterVoice)
    assert voice.engine == "kokoro"
    assert voice.voice == "child_tr"
