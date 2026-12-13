"""Minimal NBT reader and Sponge schematic loader (stdlib only)."""
import gzip
import struct


def _read(buf, pos, tag):
    if tag == 1:
        return struct.unpack_from(">b", buf, pos)[0], pos + 1
    if tag == 2:
        return struct.unpack_from(">h", buf, pos)[0], pos + 2
    if tag == 3:
        return struct.unpack_from(">i", buf, pos)[0], pos + 4
    if tag == 4:
        return struct.unpack_from(">q", buf, pos)[0], pos + 8
    if tag == 5:
        return struct.unpack_from(">f", buf, pos)[0], pos + 4
    if tag == 6:
        return struct.unpack_from(">d", buf, pos)[0], pos + 8
    if tag == 7:
        n = struct.unpack_from(">i", buf, pos)[0]
        pos += 4
        return bytes(buf[pos:pos + n]), pos + n
    if tag == 8:
        n = struct.unpack_from(">H", buf, pos)[0]
        pos += 2
        return bytes(buf[pos:pos + n]).decode("utf-8"), pos + n
    if tag == 9:
        t = buf[pos]
        n = struct.unpack_from(">i", buf, pos + 1)[0]
        pos += 5
        out = []
        for _ in range(n):
            v, pos = _read(buf, pos, t)
            out.append(v)
        return out, pos
    if tag == 10:
        out = {}
        while True:
            t = buf[pos]
            pos += 1
            if t == 0:
                return out, pos
            n = struct.unpack_from(">H", buf, pos)[0]
            pos += 2
            name = bytes(buf[pos:pos + n]).decode("utf-8")
            pos += n
            out[name], pos = _read(buf, pos, t)
    if tag in (11, 12):
        n = struct.unpack_from(">i", buf, pos)[0]
        pos += 4
        size = 4 if tag == 11 else 8
        fmt = ">%d%s" % (n, "i" if tag == 11 else "q")
        return list(struct.unpack_from(fmt, buf, pos)), pos + n * size
    raise ValueError("bad NBT tag %d" % tag)


def parse_nbt(data):
    """Parse an uncompressed NBT blob; returns (root_name, root_compound)."""
    if data[0] != 10:
        raise ValueError("NBT root is not a compound")
    n = struct.unpack_from(">H", data, 1)[0]
    name = data[3:3 + n].decode("utf-8")
    val, _ = _read(data, 3 + n, 10)
    return name, val


def read_varints(data, count=None):
    out = []
    pos = 0
    while pos < len(data):
        v = 0
        shift = 0
        while True:
            b = data[pos]
            pos += 1
            v |= (b & 0x7F) << shift
            if not b & 0x80:
                break
            shift += 7
            if shift > 35:
                raise ValueError("varint too long")
        out.append(v)
    if count is not None and len(out) != count:
        raise ValueError("varint count %d != %d" % (len(out), count))
    return out


class Schematic:
    def __init__(self, w, h, l, palette, indices):
        self.w, self.h, self.l = w, h, l
        self.palette = palette  # index -> state string
        self.indices = indices  # x + z*W + y*W*L

    def state(self, x, y, z):
        if not (0 <= x < self.w and 0 <= y < self.h and 0 <= z < self.l):
            return None
        return self.palette[self.indices[x + z * self.w + y * self.w * self.l]]


def load_schematic(path):
    with gzip.open(path) as f:
        _, root = parse_nbt(f.read())
    root = root.get("Schematic", root)
    w, h, l = root["Width"], root["Height"], root["Length"]
    blocks = root.get("Blocks", root)  # v3 nests under Blocks
    pal = blocks["Palette"]
    data = blocks.get("BlockData", blocks.get("Data"))
    palette = {v: k for k, v in pal.items()}
    return Schematic(w, h, l, palette, read_varints(data, w * h * l))
