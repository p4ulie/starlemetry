"""Read the telemetry protobuf schema out of StarCitizen.exe.

Port of crypticsh/sctelemetry server/telemetry/protoset.js (extractFromBuffer + walk).
"""
from pathlib import Path

from google.protobuf import descriptor_pb2, descriptor_pool, message_factory
# imported so well-known deps exist in the default pool
from google.protobuf import any_pb2, duration_pb2, empty_pb2, field_mask_pb2, struct_pb2, timestamp_pb2, wrappers_pb2  # noqa: F401
from google.protobuf.message import DecodeError

RESPONSE = "sc.game.telemetry.v1.TelemetryStreamResponse"
NEEDLE = b"sc/game/telemetry"
# FileDescriptorProto field number -> wire type (0 varint, 2 length-delimited)
FDP_FIELDS = {**dict.fromkeys(range(1, 10), 2), 10: 0, 11: 0, 12: 2, 14: 0}


class SchemaError(Exception):
    pass


def _varint(b, i):
    """Return (value, next index); ValueError on a bad or truncated varint."""
    result = shift = 0
    while i < len(b):
        c = b[i]; i += 1
        result |= (c & 0x7F) << shift
        if not c & 0x80:
            return result, i
        shift += 7
        if shift > 63:
            break
    raise ValueError("bad varint")


def _walk(b, start, limit=4 << 20):
    """Follow fields from start while they look like a FileDescriptorProto."""
    i, end, seen_name = start, min(len(b), start + limit), False
    while i < end:
        try:
            tag, j = _varint(b, i)
            field, wt = tag >> 3, tag & 7
            if FDP_FIELDS.get(field) != wt or (field == 1 and seen_name):
                break
            if wt == 0:
                _, j = _varint(b, j)
            else:
                ln, j = _varint(b, j)
                j += ln
        except ValueError:
            break
        if j > end:
            break
        seen_name = seen_name or field == 1
        i = j
    return b[start:i]


def extract(exe: Path) -> descriptor_pb2.FileDescriptorSet:
    data = exe.read_bytes()  # ponytail: whole ~190 MB exe in memory, mmap if that matters
    found = {}  # name -> (bytes, FileDescriptorProto), longest slice wins
    at = data.find(NEEDLE)
    while at >= 0:
        for back in (2, 3):
            s = at - back
            if s < 0 or data[s] != 0x0A:
                continue
            try:
                ln, j = _varint(data, s + 1)
            except ValueError:
                continue
            if j != at or not data[at:at + ln].endswith(b".proto"):
                continue
            raw = bytes(_walk(data, s))
            try:
                fdp = descriptor_pb2.FileDescriptorProto.FromString(raw)
            except DecodeError:
                continue
            if fdp.name not in found or len(raw) > len(found[fdp.name][0]):
                found[fdp.name] = (raw, fdp)
        at = data.find(NEEDLE, at + 1)

    if not any(f"{f.package}.{m.name}" == RESPONSE for _, f in found.values() for m in f.message_type):
        raise SchemaError(f"no sc.game.telemetry schema in {exe} — wrong file or a build without telemetry")

    # Dependencies first; google/protobuf/* deps come from the default pool.
    ordered, pending = [], [f for _, f in found.values()]
    for f in pending:
        for dep in f.dependency:
            if not dep.startswith("google/protobuf/") and dep not in found:
                raise SchemaError(f"{exe} imports {dep}, not found in the exe")
            if dep.startswith("google/protobuf/") and dep not in found and not any(o.name == dep for o in ordered):
                p = descriptor_pb2.FileDescriptorProto()
                try:
                    descriptor_pool.Default().FindFileByName(dep).CopyToProto(p)
                except KeyError:
                    raise SchemaError(f"{exe} imports {dep}, which is not available") from None
                ordered.append(p)
    while pending:
        ready = [f for f in pending if all(d in {o.name for o in ordered} or d not in found for d in f.dependency)]
        ready = ready or pending  # cycle or unknown deps: keep going
        ordered += ready
        pending = [f for f in pending if f not in ready]
    fds = descriptor_pb2.FileDescriptorSet(file=ordered)
    response_class(fds)  # never hand back a set that will not load
    return fds


def load(path: Path) -> descriptor_pb2.FileDescriptorSet:
    if path.suffix == ".protoset":
        return descriptor_pb2.FileDescriptorSet.FromString(path.read_bytes())
    return extract(path)


def response_class(fds: descriptor_pb2.FileDescriptorSet):
    pool = descriptor_pool.DescriptorPool()
    try:
        for f in fds.file:
            pool.Add(f)
        return message_factory.GetMessageClass(pool.FindMessageTypeByName(RESPONSE))
    except (TypeError, KeyError) as e:
        raise SchemaError(f"schema does not load: {e}") from None
