import json
import math
from typing import Any

from causal_eval.core.exceptions import SnapshotError


class StateSerializer:
    """Portable strict JSON: no pickle, opaque handles, tuples or nonfinite numbers."""

    @classmethod
    def validate(cls, value: Any) -> None:
        if value is None or type(value) in (str, bool, int):
            return
        if type(value) is float and math.isfinite(value):
            return
        if type(value) is list:
            for item in value:
                cls.validate(item)
            return
        if type(value) is dict and all(type(k) is str for k in value):
            for item in value.values():
                cls.validate(item)
            return
        raise SnapshotError(f"Non-restorable value: {type(value).__name__}")

    @classmethod
    def dumps(cls, value: Any) -> bytes:
        cls.validate(value)
        return json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        ).encode()

    @classmethod
    def loads(cls, value: bytes) -> Any:
        result = json.loads(value)
        cls.validate(result)
        return result
