"""Tests for actuator endpoint authentication and input validation."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

pytest.importorskip("flask")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import web_joystick  # noqa: E402


@pytest.fixture()
def client():
    web_joystick.app.config["TESTING"] = True
    with web_joystick.app.test_client() as c:
        yield c


def test_cmd_without_token_is_unauthorized(client):
    r = client.post("/cmd", json={"vx": 0, "vy": 0, "omega": 0})
    assert r.status_code == 401


def test_cmd_ignores_token_in_query_string(client):
    r = client.post(
        f"/cmd?token={web_joystick.ACCESS_TOKEN}",
        json={"vx": 0, "vy": 0, "omega": 0},
    )
    assert r.status_code == 401


def test_cmd_rejects_non_ascii_token_without_500(client):
    r = client.post(
        "/cmd",
        json={"vx": 0, "vy": 0, "omega": 0},
        headers={"X-Auth-Token": "é"},
    )
    assert r.status_code == 401


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity", "1e400"])
def test_cmd_rejects_non_finite_velocity(client, value):
    r = client.post(
        "/cmd",
        data=f'{{"vx": {value}, "vy": 0, "omega": 0}}',
        content_type="application/json",
        headers={"X-Auth-Token": web_joystick.ACCESS_TOKEN},
    )
    assert r.status_code == 400


def test_cmd_rejects_non_json(client):
    r = client.post(
        "/cmd",
        data="vx=1",
        headers={"X-Auth-Token": web_joystick.ACCESS_TOKEN},
    )
    assert r.status_code == 415


def test_index_does_not_embed_token(client):
    r = client.get("/")
    assert r.status_code == 200
    assert web_joystick.ACCESS_TOKEN.encode() not in r.data
    assert r.headers["Cache-Control"] == "no-store"
    assert r.headers["Referrer-Policy"] == "no-referrer"
