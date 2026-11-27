import time
from collections.abc import Iterable

from google.protobuf.json_format import Error as JsonError, MessageToDict
from google.protobuf.message import DecodeError, Message
from rich.live import Live
from rich.tree import Tree


def _add(node: Tree, value) -> None:
    if isinstance(value, dict):
        for k, v in value.items():
            if isinstance(v, (dict, list)):
                _add(node.add(str(k)), v)
            else:
                node.add(f"{k}: {v}")
    elif isinstance(value, list):
        for i, v in enumerate(value):
            if isinstance(v, (dict, list)):
                _add(node.add(f"[{i}]"), v)
            else:
                node.add(f"[{i}]: {v}")


def render(cls: type[Message], t: int, raw: bytes) -> Tree:
    s, ns = divmod(t, 1_000_000_000)
    tree = Tree(f"{time.strftime('%H:%M:%S', time.localtime(s))}.{ns // 1_000_000:03d}")
    try:
        d = MessageToDict(cls.FromString(raw), preserving_proto_field_name=True,
                          always_print_fields_with_no_presence=True)
    except (DecodeError, JsonError, ValueError) as e:  # JsonError: e.g. out-of-range Timestamp
        tree.add(f"decode error: {e}")
        return tree
    _add(tree, d)
    return tree


def run(cls: type[Message], source: Iterable[tuple[int, bytes]], replay: bool = False) -> None:
    prev = None
    with Live(refresh_per_second=20) as live:
        for t, raw in source:
            if replay and prev is not None:
                time.sleep(min(max((t - prev) / 1e9, 0), 1.0))  # ponytail: gap capped at 1 s
            prev = t
            live.update(render(cls, t, raw))
