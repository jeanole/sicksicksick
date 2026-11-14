"""Laser drivers. The portal never sees which one is in use (spec section 3 and 11)."""

from .base import Driver, DriverError, TextObject  # noqa: F401


def make_driver(name: str, **kwargs) -> Driver:
    if name == "mock":
        from .mock import MockDriver

        return MockDriver(**kwargs)
    if name == "ezcad":
        from .ezcad import EzCadDriver

        return EzCadDriver(**kwargs)
    raise ValueError("unknown driver %r (expected 'mock' or 'ezcad')" % name)
