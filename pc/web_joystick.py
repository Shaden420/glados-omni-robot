"""Web joystick for manual robot control.

Serves an HTML virtual joystick on a phone/tablet browser. Joystick movements
are sent as UDP motor commands to the ESP32-S3 on the car.

Requires: pip install flask
"""

from __future__ import annotations

import json
import logging
import socket
import threading
from flask import Flask, render_template_string, request, jsonify  # type: ignore

app = Flask(__name__)
logger = logging.getLogger("web_joystick")

ESP32_IP = "192.168.1.50"
PORT_CMD = 4210

_cmd_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
_last_command: dict = {"vx": 0.0, "vy": 0.0, "omega": 0.0}
_lock = threading.Lock()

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
  // Map joystick to robot velocity: forward = -dy, strafe = dx, rotate = 0 (no twist)
  const vx = -dy / maxR;   // forward/back
  const vy = dx / maxR;    // strafe left/right
  const omega = 0.0;
  fetch('/cmd', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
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

@app.route("/")
def index():
    return render_template_string(HTML)


@app.route("/cmd", methods=["POST"])
def cmd():
    data = request.get_json(force=True)
    with _lock:
        _last_command["vx"] = float(data.get("vx", 0.0))
        _last_command["vy"] = float(data.get("vy", 0.0))
        _last_command["omega"] = float(data.get("omega", 0.0))
    _send_udp(_last_command)
    return jsonify({"status": "ok", "command": _last_command})


@app.route("/status")
def status():
    with _lock:
        return jsonify(_last_command)


def _send_udp(command: dict) -> None:
    # Convert vx/vy/omega to wheel speeds using kiwi kinematics (same as PC side)
    import math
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


def run(host: str = "0.0.0.0", port: int = 8080, esp32_ip: str = ESP32_IP) -> None:
    global ESP32_IP
    ESP32_IP = esp32_ip
    app.run(host=host, port=port, debug=False, threaded=True)


if __name__ == "__main__":
    run()
