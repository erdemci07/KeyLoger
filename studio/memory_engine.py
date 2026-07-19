"""Provider-independent long-term Memory Engine for MinikFistik Studio."""

from __future__ import annotations

import threading
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

from studio.memory.episode_memory import DialogueMemory, EpisodeMemory, StatisticsMemory
from studio.memory.knowledge_graph import KnowledgeGraph
from studio.memory.memory_store import MemoryStore


class MemoryEngine:
    """Maintains educational continuity between completed episodes."""

    def __init__(
        self, root: str | Path = "memory", backup_root: str | Path = "memory_backup"
    ) -> None:
        self._lock = threading.RLock()
        self.store = MemoryStore(root=root, backup_root=backup_root)
        self.graph = KnowledgeGraph()

    def save_episode(self, episode: EpisodeMemory | Dict[str, Any]) -> EpisodeMemory:
        with self._lock:
            memory = EpisodeMemory.from_dict(episode)
            if not memory.episode_id:
                raise ValueError("episode_id is required")
            self.store.backup()
            self.store.save_episode(memory.episode_id, memory.to_dict())
            self._write_statistics()
            return memory

    def load_episode(self, episode_id: str) -> Optional[EpisodeMemory]:
        with self._lock:
            data = self.store.load_episode(episode_id)
            return EpisodeMemory.from_dict(data) if data else None

    def episode_exists(self, episode_id: str) -> bool:
        with self._lock:
            return self.store.episode_exists(episode_id)

    def load_recent(self, limit: int = 5) -> List[EpisodeMemory]:
        with self._lock:
            episodes = [
                self.load_episode(episode_id)
                for episode_id in self.store.list_episode_ids()
            ]
            existing = [episode for episode in episodes if episode is not None]
            return sorted(existing, key=lambda episode: episode.date, reverse=True)[
                :limit
            ]

    def find_similar_topics(
        self, topic: str, threshold: float = 0.2
    ) -> List[Dict[str, Any]]:
        with self._lock:
            episodes = self.load_recent(limit=10_000)
            matches = self.graph.similar_topics(
                topic, [episode.topic for episode in episodes], threshold
            )
            return [{"topic": match, "score": score} for match, score in matches]

    def find_repeated_dialogues(self) -> List[str]:
        return self.graph.repeated([dialogue.text for dialogue in self._dialogues()])

    def find_repeated_environments(self) -> List[str]:
        return self._repeated_counter(self._environment_counter())

    def find_repeated_camera(self) -> List[str]:
        return self._repeated_counter(self._camera_counter())

    def find_learning_progress(self) -> Dict[str, Any]:
        with self._lock:
            episodes = self.load_recent(limit=10_000)
            levels = Counter(episode.learning.level for episode in episodes)
            goals = Counter(
                goal for episode in episodes for goal in episode.learning.goals
            )
            return {
                "levels": dict(levels),
                "goals": dict(goals),
                "episode_count": len(episodes),
            }

    def find_known_vocabulary(self) -> List[str]:
        with self._lock:
            words = {
                word.lower()
                for episode in self.load_recent(limit=10_000)
                for word in episode.vocabulary.words
            }
            return sorted(words)

    def statistics(self) -> Dict[str, Any]:
        with self._lock:
            return self._build_statistics().to_dict()

    def backup(self) -> Path:
        with self._lock:
            return self.store.backup()

    def restore(self, source: str | Path | None = None) -> None:
        with self._lock:
            self.store.restore(source)
            self._write_statistics()

    def _episodes(self) -> List[EpisodeMemory]:
        return [
            episode
            for episode in (
                self.load_episode(eid) for eid in self.store.list_episode_ids()
            )
            if episode
        ]

    def _dialogues(self) -> List[DialogueMemory]:
        dialogues: List[DialogueMemory] = []
        for episode in self._episodes():
            for scene in episode.scenes:
                dialogues.extend(scene.dialogues)
        return dialogues

    def _environment_counter(self) -> Counter[str]:
        return Counter(
            env.name
            for episode in self._episodes()
            for env in episode.environments
            if env.name
        )

    def _camera_counter(self) -> Counter[str]:
        return Counter(
            cam.shot_type
            for episode in self._episodes()
            for cam in episode.cameras
            if cam.shot_type
        )

    @staticmethod
    def _repeated_counter(counter: Counter[str]) -> List[str]:
        return sorted(name for name, count in counter.items() if count > 1)

    def _build_statistics(self) -> StatisticsMemory:
        episodes = self._episodes()
        topics = Counter(episode.topic for episode in episodes if episode.topic)
        goals = Counter(goal for episode in episodes for goal in episode.learning.goals)
        environments = self._environment_counter()
        characters = Counter(
            char.name
            for episode in episodes
            for char in episode.characters
            if char.name
        )
        cameras = self._camera_counter()
        dialogues = [
            self.graph.normalize(dialogue.text)
            for dialogue in self._dialogues()
            if dialogue.text
        ]
        repeated_dialogues = sum(
            count for count in Counter(dialogues).values() if count > 1
        )
        total_scene_duration = sum(
            scene.duration for episode in episodes for scene in episode.scenes
        )
        total_scenes = sum(len(episode.scenes) for episode in episodes)
        return StatisticsMemory(
            topic_frequency=dict(topics),
            learning_goal_frequency=dict(goals),
            environment_frequency=dict(environments),
            character_frequency=dict(characters),
            camera_frequency=dict(cameras),
            dialogue_repetition_percent=(
                (repeated_dialogues / len(dialogues) * 100.0) if dialogues else 0.0
            ),
            vocabulary_growth=len(self.find_known_vocabulary()),
            average_episode_duration=(
                (sum(ep.duration for ep in episodes) / len(episodes))
                if episodes
                else 0.0
            ),
            average_scene_duration=(
                (total_scene_duration / total_scenes) if total_scenes else 0.0
            ),
            most_used_environment=(
                environments.most_common(1)[0][0] if environments else None
            ),
            most_used_character=characters.most_common(1)[0][0] if characters else None,
            most_used_camera=cameras.most_common(1)[0][0] if cameras else None,
            least_used_topic=(
                min(topics.items(), key=lambda item: item[1])[0] if topics else None
            ),
            episode_count=len(episodes),
        )

    def _write_statistics(self) -> None:
        stats = self._build_statistics().to_dict()
        self.store.write_json(self.store.statistics_dir / "summary.json", stats)
        self.store.write_json(self.store.global_dir / "memory.json", stats)
