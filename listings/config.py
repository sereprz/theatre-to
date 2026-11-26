"""Load sources.yaml."""

from dataclasses import dataclass, field
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Source:
    id: str
    type: str  # venue | company | presenter
    adapter: str
    params: dict
    exclude_titles: list[str] = field(default_factory=list)


@dataclass
class Config:
    timezone: str
    llm: dict
    sources: list[Source]
    snapshot_retention_days: int = 10


def load(path: Path = ROOT / "sources.yaml") -> Config:
    raw = yaml.safe_load(path.read_text())
    sources = [
        Source(
            id=s["id"],
            type=s["type"],
            adapter=s["adapter"],
            params=s.get("params", {}),
            exclude_titles=s.get("exclude_titles", []),
        )
        for s in raw["sources"]
    ]
    ids = [s.id for s in sources]
    if len(ids) != len(set(ids)):
        raise ValueError(f"duplicate source ids in {path}")
    return Config(timezone=raw["timezone"], llm=raw.get("llm", {}), sources=sources,
                  snapshot_retention_days=raw.get("snapshot_retention_days", 10))
