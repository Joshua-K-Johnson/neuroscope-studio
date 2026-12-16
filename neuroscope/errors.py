from __future__ import annotations


class ImportProblem(ValueError):
    """An expected, actionable failure, never a cue to guess the data meaning."""
    def __init__(self, message: str, code: str = 'invalid_recording', *, fields=None, status=422):
        super().__init__(message)
        self.code, self.fields, self.status = code, fields or [], status

    def payload(self):
        return {'error': {'code': self.code, 'message': str(self), 'fields': self.fields}}


def require_module(name: str, install: str | None = None):
    import importlib
    try:
        return importlib.import_module(name)
    except ImportError as exc:
        raise ImportProblem(f'This reader requires {install or name}. Install the corresponding NeuroScope optional dependency locally.',
                            'dependency_missing', status=424) from exc
