"""Roblox family Format: the episode schema and its frozen names (``docs/rbx-episode.md``,
``formats/roblox-family/``)."""

from pathlib import Path

SCHEMAS = {
    "episode": "cf-rbx-episode/3",
    "episode_v2": "cf-rbx-episode/2",
    "episode_v1": "cf-rbx-episode/1",
}


def series_root() -> Path:
    """The series assets folder, ``<local root>/channels/roblox-family`` (``CF_LOCAL_ROOT`` or ``.env``)."""
    from cf.research.store import local_root

    return local_root() / "channels" / "roblox-family"
