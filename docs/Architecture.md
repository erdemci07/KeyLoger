# MinikFistik Studio Architecture

## Memory Engine

The Memory Engine provides provider-independent long-term continuity for educational episodes. It is implemented without OpenAI or external AI dependencies and uses local JSON files plus lightweight token-overlap matching for topic similarity.

### Memory lifecycle

1. A completed episode is converted into an `EpisodeMemory` dataclass.
2. `MemoryEngine.save_episode()` creates an automatic backup of the current memory folder.
3. The episode JSON is written atomically to disk.
4. Cumulative global and statistics JSON files are regenerated.
5. Planner-facing queries read through the engine API, which uses an `RLock` and an mtime-aware cache.

### Episode storage

Episodes are stored under `memory/episodes/<episode_id>.json`. Each record includes the episode ID, topic, date, characters, learning goals, storyboard summary, introduced vocabulary, environment usage, camera usage, animations, duration, and scene-level dialogue history.

### Global memory

Global rollups are stored in `memory/global/memory.json`, while statistics are also mirrored in `memory/statistics/summary.json`. The rollup includes topic frequency, learning-goal frequency, character/environment/camera frequency, dialogue repetition percentage, vocabulary growth, average episode duration, and average scene duration.

### Planner integration

The Planner may query `MemoryEngine` before producing a new episode plan. Useful calls include `find_similar_topics()` to avoid reteaching the same topic, `find_known_vocabulary()` to scaffold vocabulary progression, `find_learning_progress()` to choose Beginner/Intermediate/Advanced pacing, and the repetition checks for dialogue, environments, and camera shots.

### Backup and restore

Backups are stored in `memory_backup/latest`. `backup()` copies the current memory tree, and `restore()` replaces active memory with a backup and clears cache state so subsequent reads reflect restored files.
