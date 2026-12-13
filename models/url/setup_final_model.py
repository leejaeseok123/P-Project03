"""One-time download of the pinned snapshot needed by the bundled final model."""

import json
from pathlib import Path

import httpx

from .reputation import sha256_file

SNAPSHOT_DIR = Path(__file__).resolve().parent / "models/reputation"


def ensure_snapshot(directory=SNAPSHOT_DIR):
    directory = Path(directory)
    info = json.loads((directory / "snapshot.json").read_text(encoding="utf-8"))
    destination = directory / "tranco-GVWK.csv"
    if destination.is_file() and sha256_file(destination) == info["sha256"]:
        return destination
    temporary = destination.with_suffix(".download")
    with httpx.Client(timeout=90, follow_redirects=True, trust_env=False) as client:
        with client.stream("GET", info["source"]) as response:
            response.raise_for_status()
            count = 0
            with temporary.open("wb") as stream:
                for block in response.iter_bytes():
                    count += len(block)
                    if count > 40 * 1024 * 1024:
                        raise ValueError("Snapshot exceeds the 40 MiB download limit")
                    stream.write(block)
    if sha256_file(temporary) != info["sha256"]:
        raise ValueError("Snapshot checksum mismatch; existing snapshot was preserved")
    temporary.replace(destination)
    return destination


def main():
    path = ensure_snapshot()
    print(f"Final URL model snapshot ready: {path}")


if __name__ == "__main__":
    main()
