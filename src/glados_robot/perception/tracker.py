"""Simple centroid tracker for a single person.

Keeps track of the most recently detected person and estimates distance
from bbox height (calibrated).  Smooths jitter with an EMA.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class TrackedPerson:
    x: float  # smoothed center x (0-1)
    y: float  # smoothed center y (0-1)
    width: float
    height: float
    confidence: float
    distance_m: float | None = None  # estimated distance, if calibrated


class PersonTracker:
    """Tracks the primary person in view.

    ``alpha`` is the EMA smoothing factor (0 = no smoothing, 1 = instant).
    ``bbox_height_to_m`` converts bbox height fraction to meters — calibrate
    by measuring a person at a known distance.
    """

    def __init__(
        self,
        alpha: float = 0.3,
        bbox_height_to_m: float | None = None,
    ) -> None:
        self.alpha = alpha
        self._bbox_height_to_m = bbox_height_to_m
        self._tracked: TrackedPerson | None = None

    def update(self, persons) -> TrackedPerson | None:  # noqa: ANN001
        if not persons:
            # Decay confidence on missed frames
            if self._tracked is not None:
                t = self._tracked
                self._tracked = TrackedPerson(
                    t.x, t.y, t.width, t.height, max(0.0, t.confidence - 0.2), t.distance_m
                )
            return self._tracked

        # Pick highest confidence person
        p = max(persons, key=lambda person: person.confidence)
        if self._tracked is None:
            tracked = TrackedPerson(p.x, p.y, p.width, p.height, p.confidence)
        else:
            t = self._tracked
            tracked = TrackedPerson(
                self.alpha * p.x + (1 - self.alpha) * t.x,
                self.alpha * p.y + (1 - self.alpha) * t.y,
                self.alpha * p.width + (1 - self.alpha) * t.width,
                self.alpha * p.height + (1 - self.alpha) * t.height,
                p.confidence,
            )

        if tracked.height > 0 and self._bbox_height_to_m is not None:
            tracked.distance_m = self._bbox_height_to_m / tracked.height

        self._tracked = tracked
        return tracked

    def reset(self) -> None:
        self._tracked = None
