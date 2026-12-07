from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class ReplayPolicy:
    mode: Literal["recorded", "live", "intervention"] = "live"
    allow_external_side_effects: bool = False

    def __post_init__(self) -> None:
        if self.mode not in {"recorded", "live", "intervention"}:
            raise ValueError("Unknown replay mode")


def invalidated_events(events: list, changed_components: set[str]) -> set[str]:
    invalid = {e.event_id for e in events if e.component in changed_components}
    while True:
        descendants = {
            e.event_id
            for e in events
            if set(e.depends_on + ([e.parent_event_id] if e.parent_event_id else [])) & invalid
        }
        updated = invalid | descendants
        if updated == invalid:
            return invalid
        invalid = updated
