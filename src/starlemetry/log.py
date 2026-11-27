import base64
import json
from collections.abc import Iterable, Iterator
from pathlib import Path


def write(path: Path, frames: Iterable[tuple[int, bytes]]) -> None:
    with Path(path).open("a", encoding="ascii") as f:
        for t, b in frames:
            f.write(json.dumps({"t": t, "b": base64.b64encode(b).decode("ascii")}) + "\n")
            f.flush()


def read(path: Path) -> Iterator[tuple[int, bytes]]:
    with Path(path).open(encoding="ascii", errors="replace") as f:
        for line in f:
            try:
                d = json.loads(line)
                yield int(d["t"]), base64.b64decode(d["b"], validate=True)
            except (ValueError, KeyError, TypeError):  # truncated/garbled line
                continue
