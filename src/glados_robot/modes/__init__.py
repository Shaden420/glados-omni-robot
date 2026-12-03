"""Behavior modes package."""

from .base import ModeBase, ModeCommand
from .follow import FollowMode
from .peekaboo import PeekabooMode
from .free_roam import FreeRoamMode
from .manual import ManualMode

MODES: dict[str, type[ModeBase]] = {
    "follow": FollowMode,
    "peekaboo": PeekabooMode,
    "free_roam": FreeRoamMode,
    "manual": ManualMode,
}

__all__ = [
    "ModeBase",
    "ModeCommand",
    "FollowMode",
    "PeekabooMode",
    "FreeRoamMode",
    "ManualMode",
    "MODES",
]
