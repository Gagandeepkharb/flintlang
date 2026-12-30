"""Flint: Python syntax compiled to native code. See FLINT.md for the language."""

__all__ = ["freeze", "jit", "jit_report"]


def __getattr__(name):
    # Imported on first use, so `flint run` of a cached program does not load the hybrid runner it may not need.
    if name in __all__:
        from flintlang import hybrid
        return getattr(hybrid, name)
    raise AttributeError(f"module 'flintlang' has no attribute {name!r}")
