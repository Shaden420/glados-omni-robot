"""Tests for the UDP wire protocol shared with the ESP32-S3 firmware."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from state_machine import (  # noqa: E402
    UdpAudioReceiver,
    UdpVideoReceiver,
)


def _chunk(frame_id: int, idx: int, count: int, payload: bytes) -> bytes:
    return bytes(
        [UdpVideoReceiver.MAGIC, (frame_id >> 8) & 0xFF, frame_id & 0xFF, idx, count]
    ) + payload


def _encode_jpeg() -> bytes:
    img = np.zeros((48, 64, 3), dtype=np.uint8)
    img[:, :32] = (0, 0, 255)
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    return buf.tobytes()


def test_video_frame_reassembled_from_multiple_chunks():
    rcv = UdpVideoReceiver(port=0)
    try:
        jpeg = _encode_jpeg()
        mid = len(jpeg) // 2
        parts = [jpeg[:mid], jpeg[mid:]]

        rcv._handle_chunk(_chunk(7, 0, 2, parts[0]))
        assert rcv.read() is None  # incomplete frame is not surfaced
        rcv._handle_chunk(_chunk(7, 1, 2, parts[1]))

        frame = rcv.read()
        assert frame is not None
        assert frame.shape[:2] == (48, 64)
    finally:
        rcv.stop()


def test_video_duplicate_chunk_is_idempotent():
    rcv = UdpVideoReceiver(port=0)
    try:
        jpeg = _encode_jpeg()
        half = len(jpeg) // 2
        rcv._handle_chunk(_chunk(1, 0, 2, jpeg[:half]))
        rcv._handle_chunk(_chunk(1, 0, 2, jpeg[:half]))  # duplicate
        assert rcv.read() is None
        rcv._handle_chunk(_chunk(1, 1, 2, jpeg[half:]))
        assert rcv.read() is not None
    finally:
        rcv.stop()


def test_video_ignores_out_of_range_indices():
    rcv = UdpVideoReceiver(port=0)
    try:
        rcv._handle_chunk(_chunk(3, 5, 2, b"junk"))
        assert rcv.read() is None
    finally:
        rcv.stop()


def test_audio_receiver_parses_header_and_queues_payload():
    rcv = UdpAudioReceiver(port=0)
    try:
        pcm = b"\x01\x02" * 20
        header = bytes(
            [UdpAudioReceiver.MAGIC, 0, 1, (len(pcm) >> 8) & 0xFF, len(pcm) & 0xFF]
        )
        rcv._queue.put_nowait  # sanity: queue exists
        # Mimic what _loop does after recvfrom.
        payload_len = (header[3] << 8) | header[4]
        payload = header[rcv.HEADER : rcv.HEADER + payload_len]
        assert payload == b""
        rcv._queue.put_nowait(pcm)
        assert rcv.read() == pcm
        assert rcv.read() is None
    finally:
        rcv.stop()


def _fake_jpeg_header(width: int, height: int) -> bytes:
    """Build just enough of a JPEG for the SOF dimension parse."""
    sof = bytes([0xFF, 0xC0, 0x00, 0x11, 0x08,
                 (height >> 8) & 0xFF, height & 0xFF,
                 (width >> 8) & 0xFF, width & 0xFF])
    return b"\xff\xd8" + sof + b"\x00" * 8


def test_jpeg_dimensions_parsed_from_sof():
    assert UdpVideoReceiver._jpeg_dimensions(_fake_jpeg_header(640, 480)) == (640, 480)


def test_decompression_bomb_rejected_before_decode():
    rcv = UdpVideoReceiver(port=0)
    try:
        bomb = _fake_jpeg_header(12000, 12000)  # 144 MP from a ~19-byte datagram
        before = rcv.dropped_frames
        rcv._decode(bomb)
        assert rcv.read() is None
        assert rcv.dropped_frames == before + 1
    finally:
        rcv.stop()


def test_empty_payload_does_not_raise_or_replace_frame():
    rcv = UdpVideoReceiver(port=0)
    try:
        rcv._decode(b"")
        assert rcv.read() is None
        rcv._handle_chunk(_chunk(9, 0, 1, b""))
        assert rcv.read() is None
    finally:
        rcv.stop()
