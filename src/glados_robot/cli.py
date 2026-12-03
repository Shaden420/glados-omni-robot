"""Command-line entry point for the GLaDOS robot."""

from __future__ import annotations

import argparse
import logging

from .robot import Robot, main as robot_main
from .config import load_config

logger = logging.getLogger("glados")


def main() -> None:
    parser = argparse.ArgumentParser(description="GLaDOS omniwheel prank robot")
    parser.add_argument("--config", default="config.yaml", help="Path to config YAML")
    parser.add_argument(
        "--sim", action="store_true", help="Simulation mode (no hardware, logs only)"
    )
    parser.add_argument(
        "--mode",
        choices=["follow", "peekaboo", "free_roam"],
        help="Override default behavior mode",
    )
    args = parser.parse_args()

    config = load_config(args.config)
    if args.mode:
        config.modes.default = args.mode

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    robot = Robot(config=config, sim=args.sim)
    robot.run()


if __name__ == "__main__":
    main()
