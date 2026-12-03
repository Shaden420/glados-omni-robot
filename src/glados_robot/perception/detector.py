"""Person detection backends.

Two backends:
- ``mediapipe`` — MediaPipe Pose, CPU-friendly, good enough for person-shaped blobs
- ``yolo`` — placeholder for YOLOv8n via ultralytics (heavier, needs more compute)

Returns a list of detected persons with bounding box + center + confidence.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Person:
    """A detected person."""

    x: float  # center x in normalized coords (0-1)
    y: float  # center y in normalized coords (0-1)
    width: float  # bbox width (0-1)
    height: float  # bbox height (0-1)
    confidence: float  # 0-1

    @property
    def center_x(self) -> float:
        return self.x

    @property
    def center_y(self) -> float:
        return self.y


class PersonDetector:
    """Abstract person detector."""

    def detect(self, frame_bgr) -> list[Person]:  # noqa: ANN001
        raise NotImplementedError

    def close(self) -> None:
        pass


class MediapipeDetector(PersonDetector):
    """MediaPipe Pose-based person detector."""

    def __init__(self, min_confidence: float = 0.5) -> None:
        try:
            import mediapipe as mp  # type: ignore
        except ImportError as exc:
            raise RuntimeError("mediapipe required for MediapipeDetector") from exc
        self._mp = mp
        self._mp_drawing = mp.solutions.drawing_utils
        self._mp_pose = mp.solutions.pose
        self._pose = self._mp_pose.Pose(
            static_image_mode=False,
            model_complexity=1,
            smooth_landmarks=True,
            enable_segmentation=False,
            min_detection_confidence=min_confidence,
            min_tracking_confidence=0.5,
        )
        self._min_confidence = min_confidence

    def detect(self, frame_bgr) -> list[Person]:  # noqa: ANN001
        import cv2  # type: ignore

        h, w = frame_bgr.shape[:2]
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        result = self._pose.process(rgb)
        persons: list[Person] = []
        if result.pose_landmarks is not None:
            lm = result.pose_landmarks.landmark
            # Use nose (0) and hips (23, 24) to estimate person bbox
            xs = [lm[i].x for i in (0, 11, 12, 23, 24) if lm[i].visibility > self._min_confidence]
            ys = [lm[i].y for i in (0, 11, 12, 23, 24) if lm[i].visibility > self._min_confidence]
            if xs and ys:
                x0, x1 = min(xs), max(xs)
                y0, y1 = min(ys), max(ys)
                cx = (x0 + x1) / 2.0
                cy = (y0 + y1) / 2.0
                bw = x1 - x0
                bh = y1 - y0
                conf = min(1.0, bw * bh * 4.0)  # rough confidence from size
                persons.append(Person(cx, cy, bw, bh, conf))
        return persons

    def close(self) -> None:
        self._pose.close()


class YoloDetector(PersonDetector):
    """Placeholder for YOLOv8n person detection.

    Requires: pip install ultralytics
    """

    def __init__(self, min_confidence: float = 0.5, model: str = "yolov8n.pt") -> None:
        try:
            from ultralytics import YOLO  # type: ignore
        except ImportError as exc:
            raise RuntimeError("ultralytics required for YoloDetector") from exc
        self._model = YOLO(model)
        self._min_confidence = min_confidence

    def detect(self, frame_bgr) -> list[Person]:  # noqa: ANN001
        results = self._model(frame_bgr, verbose=False)[0]
        persons: list[Person] = []
        for box in results.boxes or []:
            cls = int(box.cls[0])
            # class 0 = person in COCO
            if cls != 0:
                continue
            conf = float(box.conf[0])
            if conf < self._min_confidence:
                continue
            x1, y1, x2, y2 = [float(v) for v in box.xyxy[0]]
            h, w = frame_bgr.shape[:2]
            cx = (x1 + x2) / 2.0 / w
            cy = (y1 + y2) / 2.0 / h
            bw = (x2 - x1) / w
            bh = (y2 - y1) / h
            persons.append(Person(cx, cy, bw, bh, conf))
        return persons
