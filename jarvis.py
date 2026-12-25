"""Jarvis entry point.

Usage:
    python jarvis.py            # headless voice agent (default)
    python jarvis.py --gui      # launch with desktop GUI
    python jarvis.py --debug    # verbose logging
"""

from __future__ import annotations

import argparse
import logging
import sys

from core import JarvisAgent, JarvisConfig


def setup_logging(debug: bool, log_file: str) -> None:
    level = logging.DEBUG if debug else logging.INFO
    handlers: list[logging.Handler] = [
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(log_file, encoding="utf-8"),
    ]
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=handlers,
    )


def run_headless(debug: bool) -> None:
    config = JarvisConfig.load()
    setup_logging(debug, config.log_file)
    agent = JarvisAgent(config)
    try:
        agent.run()
    except KeyboardInterrupt:
        agent.stop()


def run_gui(debug: bool) -> None:
    from gui import main

    main(debug=debug)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DARVIS - Professional Voice Agent")
    parser.add_argument("--gui", action="store_true", help="launch desktop GUI")
    parser.add_argument("--debug", action="store_true", help="debug logging")
    args = parser.parse_args(argv)

    if args.gui:
        run_gui(args.debug)
    else:
        run_headless(args.debug)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
