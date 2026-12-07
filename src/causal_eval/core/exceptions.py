class CausalEvalError(Exception):
    """Base error for an invalid or unsupported experiment."""


class SnapshotError(CausalEvalError):
    pass


class InterventionError(CausalEvalError):
    pass


class ReplayError(CausalEvalError):
    pass
