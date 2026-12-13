"""Pinned historical popularity data, not a whitelist or a threat feed."""

import csv
from functools import lru_cache
import hashlib
import math
from pathlib import Path


def sha256_file(path):
    value = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


@lru_cache(maxsize=2)
def load_ranks(filename, expected_sha256):
    path = Path(filename).resolve()
    if sha256_file(path) != expected_sha256:
        raise ValueError("Reputation snapshot checksum mismatch")
    values = {}
    with path.open(encoding="utf-8", newline="") as stream:
        for index, row in enumerate(csv.reader(stream), 1):
            if len(row) != 2 or int(row[0]) != index or index > 1_000_000:
                raise ValueError("Unexpected Tranco rank format")
            domain = row[1].strip().lower().rstrip(".")
            if not domain or "/" in domain or domain in values:
                raise ValueError("Invalid or duplicate ranking domain")
            values[domain] = index
    if len(values) != 1_000_000:
        raise ValueError("Expected the full pinned million-domain snapshot")
    return values


def log_rank(domain, ranks):
    rank = ranks.get(domain)
    return math.log10(rank) if rank is not None else float("nan")
