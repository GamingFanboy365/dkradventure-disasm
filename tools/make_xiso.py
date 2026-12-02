#!/usr/bin/env python3
"""Build an Xbox disc image (XDVDFS / "XISO") from a folder.

    python3 tools/make_xiso.py /path/to/ddk build/dkra.iso

Layout written:
  sector 32       volume descriptor ("MICROSOFT*XBOX*MEDIA", root dir, size)
  next sectors    directory tables (one per folder)
  then            file data, each file starting on a 2048-byte sector

Each directory table is a binary search tree ordered by upper-cased name.
Entries are written as a sorted chain (every entry's right child is the
next one), which is a valid tree that the Xbox kernel can search.
"""
import os
import struct
import sys

SECTOR = 2048
MAGIC = b"MICROSOFT*XBOX*MEDIA"
ATTR_DIR, ATTR_FILE = 0x10, 0x20


def sectors(n):
    return (n + SECTOR - 1) // SECTOR


class Node:
    def __init__(self, path, name):
        self.path, self.name = path, name
        self.is_dir = os.path.isdir(path)
        self.size = 0 if self.is_dir else os.path.getsize(path)
        self.children = []
        self.sector = 0
        self.table_size = 0  # filled in before the final encode
        if self.is_dir:
            for n in sorted(os.listdir(path), key=lambda s: s.upper()):
                self.children.append(Node(os.path.join(path, n), n))

    def walk(self):
        yield self
        for c in self.children:
            yield from c.walk()


def dir_table(node):
    """Encode a directory table; children's sectors must already be known."""
    out = bytearray()
    entries = []
    for c in node.children:
        name = c.name.encode("ascii")
        if len(name) > 255:
            raise ValueError(f"name too long: {c.path}")
        size = 14 + len(name)
        size = (size + 3) & ~3
        if (len(out) % SECTOR) + size > SECTOR:          # never cross a sector
            out += b"\xff" * (SECTOR - len(out) % SECTOR)
        entries.append((len(out), c, name, size))
        out += b"\x00" * size
    for i, (off, c, name, size) in enumerate(entries):
        right = entries[i + 1][0] // 4 if i + 1 < len(entries) else 0
        length = c.table_size if c.is_dir else c.size
        e = struct.pack("<HHIIBB", 0, right, c.sector, length,
                        ATTR_DIR if c.is_dir else ATTR_FILE, len(name)) + name
        out[off:off + len(e)] = e
        out[off + len(e):off + size] = b"\xff" * (size - len(e))
    if len(out) % SECTOR:
        out += b"\xff" * (SECTOR - len(out) % SECTOR)
    return bytes(out)


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        return 1
    src, dst = sys.argv[1], sys.argv[2]
    root = Node(src, "")
    dirs = [n for n in root.walk() if n.is_dir]
    files = [n for n in root.walk() if not n.is_dir]

    # directory table sizes do not depend on sector numbers, so size first
    for d in dirs:
        d.table_size = len(dir_table(d)) if d.children else SECTOR
    next_sector = 33
    for d in dirs:
        d.sector = next_sector
        next_sector += sectors(d.table_size)
    for f in files:
        f.sector = next_sector if f.size else 0
        next_sector += sectors(f.size)

    with open(dst, "wb") as out:
        out.truncate(next_sector * SECTOR)
        vd = bytearray(SECTOR)
        vd[0:20] = MAGIC
        struct.pack_into("<II", vd, 20, root.sector, root.table_size)
        vd[0x7EC:0x7EC + 20] = MAGIC
        out.seek(32 * SECTOR)
        out.write(vd)
        for d in dirs:
            out.seek(d.sector * SECTOR)
            out.write(dir_table(d) if d.children else b"\xff" * SECTOR)
        for f in files:
            if f.size:
                out.seek(f.sector * SECTOR)
                with open(f.path, "rb") as fh:
                    while True:
                        chunk = fh.read(1 << 20)
                        if not chunk:
                            break
                        out.write(chunk)
    print(f"wrote {dst}: {len(files)} files, {len(dirs)} folders, {next_sector * SECTOR / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
