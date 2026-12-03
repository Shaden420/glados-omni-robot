"""Web joystick for manual robot control.

Serves an HTML virtual joystick on a phone/tablet browser. Joystick movements
are sent as UDP motor commands to the ESP32-S3 on the car.

Security model:
- A random access token is generated at startup and printed to the console as a
  URL fragment (``/#token=...``).  The fragment never reaches the server, so it
  stays out of access logs and the URL bar history.  The page reads it from
  ``location.hash``, strips it, and sends it back only in the ``X-Auth-Token``
  header on every command.  Requests without the token are rejected; the token
  is never accepted from the query string.
- Binds to 127.0.0.1 by default; pass ``--lan`` to expose it on the local
  network for the phone. Only use on a trusted network.
- Strict JSON parsing, Origin check, and velocity clamping.

Requires: pip install flask
"""

from __future__ import annotations

import logging
import math
import secrets
import socket
import threading
from flask import Flask, render_template_string, request, jsonify  # type: ignore

app = Flask(__name__)
logger = logging.getLogger("web_joystick")

ESP32_IP = "192.168.1.50"
PORT_CMD = 4210
MAX_VELOCITY = 1.0  # m/s clamp for vx/vy
MAX_OMEGA = 2.0  # rad/s clamp

_cmd_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
_last_command: dict = {"vx": 0.0, "vy": 0.0, "omega": 0.0}
_lock = threading.Lock()

# Generated at startup; printed to console so the operator can open the URL.
ACCESS_TOKEN = secrets.token_urlsafe(16)


HTML = """
<!doctype html>
<html>
<head>
<meta name="viewport" content="width=device-width, initial-scale=1, user-scalable=no">
<title>GLaDOS Robot — Manual Control</title>
<style>
  * { box-sizing: border-box; }
  body { font-family: system-ui, sans-serif; background: #111; color: #e0e0e0;
         display: flex; flex-direction: column; align-items: center; gap: 1rem;
         min-height: 100vh; margin: 0; padding: 1rem; }
  h1 { color: #ff4444; margin-top: 1rem; }
  .joystick { position: relative; width: 260px; height: 260px; background: #222;
              border-radius: 50%; border: 4px solid #333; touch-action: none; }
  .knob { position: absolute; width: 70px; height: 70px; background: #ff4444;
          border-radius: 50%; top: 95px; left: 95px; border: 3px solid #fff;
          box-shadow: 0 0 15px #ff4444; user-select: none; }
  .cross { position: absolute; top: 123px; left: 123px; width: 14px; height: 14px;
           background: #555; }
  .cross.v { height: 14px; top: 123px; left: 128px; }
  .status { font-size: 0.9rem; color: #888; font-family: monospace; }
  .mode-badge { display: inline-block; padding: 2px 8px; border: 1px solid #ff4444;
                border-radius: 4px; font-size: 0.8rem; margin-top: 0.5rem; }
  button.stop { background: #ff4444; color: white; border: none; padding: 0.6rem 1.2rem;
                border-radius: 6px; font-size: 1rem; cursor: pointer; margin-top: 1rem; }
  button.stop:active { background: #cc0000; }
  .hint { font-size: 0.8rem; color: #666; margin-top: 0.5rem; }
</style>
</head>
<body>
<h1>GLaDOS Robot</h1>
<div class="mode-badge">MODE: MANUAL</div>
<div class="joystick">
  <div class="cross"></div><div class="cross v"></div>
  <div class="knob" id="knob"></div>
</div>
<div class="status" id="status">vx: 0.00  vy: 0.00  om: 0.00</div>
<button class="stop" id="stop">STOP</button>
<div class="hint">Place phone on table, drag the red knob to drive. Release to stop.</div>
<script>
// The token arrives in the URL fragment (#token=...); the server never sees it.
// Read it once, then scrub it from the address bar.
const TOKEN = (() => {
  const m = location.hash.match(/(?:^#|&)token=([^&]+)/);
  if (!m) return '';
  history.replaceState(null, '', location.pathname + location.search);
  return decodeURIComponent(m[1]);
})();
const knob = document.getElementById('knob');
const status = document.getElementById('status');
const stopBtn = document.getElementById('stop');
const joy = document.querySelector('.joystick');
const joyRect = joy.getBoundingClientRect();
const cx = joyRect.width / 2;
const cy = joyRect.height / 2;
const maxR = 80;

let active = false;

function updatePos(x, y) {
  let dx = x - cx;
  let dy = y - cy;
  let r = Math.hypot(dx, dy);
  if (r > maxR) { dx *= maxR / r; dy *= maxR / r; r = maxR; }
  knob.style.left = (cx + dx - 35) + 'px';
  knob.style.top = (cy + dy - 35) + 'px';
  sendCommand(dx, dy);
}

function sendCommand(dx, dy) {
  const vx = -dy / maxR;
  const vy = dx / maxR;
  const omega = 0.0;
  fetch('/cmd', {
    method: 'POST',
    headers: {'Content-Type': 'application/json', 'X-Auth-Token': TOKEN},
    body: JSON.stringify({vx: vx.toFixed(3), vy: vy.toFixed(3), omega: omega.toFixed(3)})
  });
  status.textContent = `vx: ${vx.toFixed(2)}  vy: ${vy.toFixed(2)}  om: ${omega.toFixed(2)}`;
}

function reset() {
  knob.style.left = (cx - 35) + 'px';
  knob.style.top = (cy - 35) + 'px';
  sendCommand(0, 0);
}

joy.addEventListener('mousedown', () => { active = true; });
joy.addEventListener('touchstart', (e) => { active = true; e.preventDefault(); }, {passive: false});
window.addEventListener('mousemove', (e) => { if (!active) return; updatePos(e.clientX - joyRect.left, e.clientY - joyRect.top); });
window.addEventListener('touchmove', (e) => { if (!active) return; const t = e.touches[0]; updatePos(t.clientX - joyRect.left, t.clientY - joyRect.top); e.preventDefault(); }, {passive: false});
window.addEventListener('mouseup', () => { active = false; reset(); });
window.addEventListener('touchend', () => { active = false; reset(); });
stopBtn.addEventListener('click', reset);
</script>
</body>
</html>
"""


def _check_token() -> bool:
    """Token is accepted only from the header, never the query string.

    Compare as bytes: ``secrets.compare_digest`` raises TypeError on
    non-ASCII ``str`` input, which would turn a junk header into a 500.
    """
    supplied = request.headers.get("X-Auth-Token", "").encode("latin-1", "ignore")
    return secrets.compare_digest(supplied, ACCESS_TOKEN.encode("ascii"))


def _check_origin() -> bool:
    """If a browser sends an Origin header, it must match this server."""
    origin = request.headers.get("Origin")
    if origin is None:
        return True  # non-browser client (e.g. curl with token)
    expected = request.host_url.rstrip("/")
    return origin.rstrip("/") == expected


def _clamp(value: float, limit: float) -> float:
    return max(-limit, min(limit, value))


@app.route("/")
def index():
    # The page shell carries no secrets; the token arrives in the URL fragment
    # and is only ever presented in the X-Auth-Token header by the page JS.
    resp = app.response_class(render_template_string(HTML), mimetype="text/html")
    resp.headers["Cache-Control"] = "no-store"
    resp.headers["Referrer-Policy"] = "no-referrer"
    return resp


@app.route("/cmd", methods=["POST"])
def cmd():
    if not _check_token():
        return jsonify({"error": "unauthorized"}), 401
    if not _check_origin():
        return jsonify({"error": "bad origin"}), 403
    if not request.is_json:
        return jsonify({"error": "application/json required"}), 415
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "invalid JSON body"}), 400

    try:
        vx = float(data.get("vx", 0.0))
        vy = float(data.get("vy", 0.0))
        omega = float(data.get("omega", 0.0))
    except (TypeError, ValueError):
        return jsonify({"error": "vx/vy/omega must be numbers"}), 400
    # Reject NaN/Infinity: min()/max() would otherwise promote garbage to
    # full throttle instead of failing closed.
    if not all(math.isfinite(v) for v in (vx, vy, omega)):
        return jsonify({"error": "vx/vy/omega must be finite"}), 400
    vx = _clamp(vx, MAX_VELOCITY)
    vy = _clamp(vy, MAX_VELOCITY)
    omega = _clamp(omega, MAX_OMEGA)

    with _lock:
        _last_command["vx"] = vx
        _last_command["vy"] = vy
        _last_command["omega"] = omega
    _send_udp(_last_command)
    return jsonify({"status": "ok", "command": _last_command})


@app.route("/status")
def status():
    if not _check_token():
        return jsonify({"error": "unauthorized"}), 401
    with _lock:
        return jsonify(_last_command)


def _send_udp(command: dict) -> None:
    """Convert vx/vy/omega to wheel speeds (kiwi kinematics) and send to ESP32."""
    L = 0.15
    angles = [0.0, 120.0, 240.0]
    ws = []
    for deg in angles:
        theta = math.radians(deg + 90.0)
        w = command["vx"] * math.cos(theta) + command["vy"] * math.sin(theta) - command["omega"]
        ws.append(max(-1.0, min(1.0, w)))
    msg = f"S {ws[0]:.3f} {ws[1]:.3f} {ws[2]:.3f}\n"
    try:
        _cmd_sock.sendto(msg.encode("ascii"), (ESP32_IP, PORT_CMD))
    except OSError as exc:
        logger.warning("UDP send failed: %s", exc)


def run(host: str = "127.0.0.1", port: int = 8080, esp32_ip: str = ESP32_IP) -> None:
    global ESP32_IP
    ESP32_IP = esp32_ip
    if host == "0.0.0.0":
        print("\n" + "=" * 60)
        print("WARNING: web joystick exposed on all interfaces.")
        print("Use only on a trusted network. Anyone with the URL can drive.")
        print("=" * 60 + "\n")
    print(f"\nOpen on your phone: http://<this-pc-ip>:{port}/#token={ACCESS_TOKEN}\n")
    app.run(host=host, port=port, debug=False, threaded=True)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="GLaDOS robot web joystick")
    parser.add_argument("--esp32-ip", default=ESP32_IP, help="ESP32-S3 IP address")
    parser.add_argument("--port", type=int, default=8080, help="HTTP port")
    parser.add_argument(
        "--lan",
        action="store_true",
        help="Bind to all interfaces (needed for phone access; trusted networks only)",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO)
    run(
        host="0.0.0.0" if args.lan else "127.0.0.1",
        port=args.port,
        esp32_ip=args.esp32_ip,
    )
