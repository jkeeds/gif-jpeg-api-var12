"""Process queued GIF conversions in a separate process."""

import argparse
import configparser
import logging
import subprocess
import sys
import time
from pathlib import Path

from src.storage import SQLiteStore

LOGGER = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent
MAX_SECONDS = 60


def finish_assignment(store, assignment_id, result_id,
                      stage, response="", error=""):
    """Update assignment status and its existing result."""
    store.result_update(
        result_id,
        stage=stage,
        response=response,
        exception=error,
        datetime=int(time.time()),
    )
    store.assignment_stage(assignment_id, stage)


def run_converter(source, destination):
    """Run the CLI converter as a subprocess."""
    command = [
        sys.executable,
        "-m",
        "src.converter",
        str(source),
        str(destination),
    ]
    subprocess.run(
        command,
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
        timeout=MAX_SECONDS,
    )


def process_assignment(store, assignment):
    """Process one queued assignment and update its result."""
    identifier = assignment["identifier"]
    input_name = assignment["input"]

    results = store.result_read(assignment=identifier)
    result_id = results[0]["identifier"]

    output_name = f"{identifier}_{Path(input_name).stem}.jpg"
    source = ROOT / "data" / "uploads" / input_name
    destination = ROOT / "data" / "outputs" / output_name
    destination.parent.mkdir(parents=True, exist_ok=True)

    finish_assignment(store, identifier, result_id, "processing")
    LOGGER.info("Processing assignment %s", identifier)

    try:
        run_converter(source, destination)
    except (OSError, subprocess.SubprocessError) as error:
        finish_assignment(
            store, identifier, result_id, "error", error=str(error),
        )
        LOGGER.error("Assignment %s failed: %s", identifier, error)
    else:
        finish_assignment(
            store, identifier, result_id, "done",
            response=output_name,
        )
        LOGGER.info("Assignment %s completed", identifier)


def process_batch(store):
    """Process pending and interrupted assignments sequentially."""
    pending = store.assignment_read(stage="pending")
    processing = store.assignment_read(stage="processing")

    jobs = sorted(
        pending + processing,
        key=lambda item: item["identifier"],
    )

    for assignment in jobs:
        process_assignment(store, assignment)

    return len(jobs)


def main(argv=None):
    """Start the worker using configuration settings."""
    parser = argparse.ArgumentParser(
        description="GIF to JPEG worker",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=ROOT / "config.ini",
    )
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args(argv)

    config = configparser.ConfigParser()
    if not config.read(args.config, encoding="utf-8"):
        parser.error(f"Cannot read config: {args.config}")

    interval = config.getfloat("worker", "interval_minutes")
    if interval <= 0:
        parser.error("Worker interval must be positive")

    logging.basicConfig(
        stream=sys.stdout,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )

    store = SQLiteStore(ROOT / "data" / "database.sqlite3")
    LOGGER.info("Worker started, interval=%s minutes", interval)

    try:
        while True:
            count = process_batch(store)
            if args.once:
                break
            if count == 0:
                LOGGER.info("No assignments. Waiting.")
                time.sleep(interval * 60)
    except KeyboardInterrupt:
        LOGGER.info("Worker stopped")


if __name__ == "__main__":
    main()
