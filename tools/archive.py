#!/usr/bin/env python3
"""Reader for the Climax "Metallica" engine archive pair (*.bin index + *.imp pack).

The .bin index is a serialized object tree.  Each object starts with the
marker F0 0D AB CD followed by a u32 type hash, then a list of fields
(u32 field hash + value) and is closed by DE AD DC BA.  Directory objects
contain child objects.  File objects describe a blob inside the .imp file.

The .imp starts with "iMp0" + FFFFFFFF.  Blobs whose index entry says
"lzss" carry a 12 byte header (u32 checksum?, u32 method=1, u32 uncompressed
size) followed by classic 4 KiB-window LZSS (Okumura style) data; blobs
marked "none" are stored verbatim.

Usage:
    python3 tools/archive.py list    <index.bin>
    python3 tools/archive.py extract <index.bin> <outdir> [--raw]
"""
import os
import struct
import sys

MARK_OBJ = b"\xf0\x0d\xab\xcd"
MARK_END = b"\xde\xad\xdc\xba"

T_ROOT = 0x4939A99A
T_ARCHIVE = 0x883F44F4
T_DIR = 0x3B763986
T_FILE = 0xD35266D1

# field hash -> kind
FIELDS = {
    0x48E65B4B: ("version", "f32"),
    0x3A8274CC: ("imp_name", "str"),
    0xB3CD22BE: ("flag", "str"),
    0x01EE2EC7: ("name", "str"),
    0x5499DBCE: ("path", "str"),
    0xA1593019: ("offset", "u64"),
    0x2BEAB2CB: ("size", "u64"),
    0x111D987D: ("compression", "str"),
}


class Node:
    def __init__(self, type_):
        self.type = type_
        self.fields = {}
        self.children = []

    def __getitem__(self, k):
        return self.fields.get(k)


def parse_index(data):
    pos = 4  # skip u32 header (0x00020040)
    stack = []
    roots = []
    while pos < len(data):
        tag = data[pos:pos + 4]
        if tag == MARK_OBJ:
            n = Node(struct.unpack_from("<I", data, pos + 4)[0])
            pos += 8
            (stack[-1].children if stack else roots).append(n)
            stack.append(n)
        elif tag == MARK_END:
            stack.pop()
            pos += 4
            if not stack:
                break  # rest of the file is uninitialised sector slack
        else:
            h = struct.unpack_from("<I", data, pos)[0]
            if h not in FIELDS:
                raise ValueError(f"unknown field {h:08X} at {pos:#x}")
            name, kind = FIELDS[h]
            pos += 4
            if kind == "str":
                ln = struct.unpack_from("<H", data, pos)[0]
                val = data[pos + 2:pos + 2 + ln].decode("latin-1")
                pos += 2 + ln
            elif kind == "u64":
                val = struct.unpack_from("<Q", data, pos)[0]
                pos += 8
            else:
                val = struct.unpack_from("<f", data, pos)[0]
                pos += 4
            stack[-1].fields[name] = val
    return roots


def walk(nodes, path=""):
    for n in nodes:
        if n.type == T_FILE:
            yield path + "/" + n["name"], n
        elif n.type == T_DIR:
            p = n["path"] if n["path"] not in (None, "/") else ""
            yield from walk(n.children, p)
        else:
            yield from walk(n.children, path)


def lzss_decompress(src, out_size):
    N, F, THRESH = 4096, 18, 2
    ring = bytearray(N)
    r = N - F
    out = bytearray()
    i = 0
    flags = 0
    while len(out) < out_size and i < len(src):
        flags >>= 1
        if not flags & 0x100:
            flags = src[i] | 0xFF00
            i += 1
            if i >= len(src):
                break
        if flags & 1:
            c = src[i]
            i += 1
            out.append(c)
            ring[r] = c
            r = (r + 1) & (N - 1)
        else:
            if i + 1 >= len(src):
                break
            lo, hi = src[i], src[i + 1]
            i += 2
            off = lo | ((hi & 0xF0) << 4)
            ln = (hi & 0x0F) + THRESH + 1
            for k in range(ln):
                c = ring[(off + k) & (N - 1)]
                out.append(c)
                ring[r] = c
                r = (r + 1) & (N - 1)
    return bytes(out[:out_size])


def read_blob(imp, node, raw=False):
    imp.seek(node["offset"])
    blob = imp.read(node["size"])
    if raw or node["compression"] != "lzss":
        return blob
    _chk, method, usize = struct.unpack_from("<3I", blob, 0)
    body = blob[12:]
    if method == 0:
        return body[:usize]
    if method == 1:
        return lzss_decompress(body, usize)
    raise ValueError(f"unknown compression method {method}")


def main(argv):
    if len(argv) < 3:
        print(__doc__)
        return 1
    cmd, index = argv[1], argv[2]
    roots = parse_index(open(index, "rb").read())
    files = list(walk(roots))
    if cmd == "list":
        for p, n in files:
            print(f"{n['offset']:10X} {n['size']:9d}  {n['compression'] or '-':5}  {p}")
        print(f"# {len(files)} files")
        return 0
    if cmd == "extract":
        out = argv[3]
        raw = "--raw" in argv
        imp_path = os.path.join(os.path.dirname(index), os.path.basename(index)[:-4] + ".imp")
        with open(imp_path, "rb") as imp:
            for p, n in files:
                dst = os.path.join(out, p.lstrip("/"))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                with open(dst, "wb") as f:
                    f.write(read_blob(imp, n, raw))
        print(f"extracted {len(files)} files to {out}")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
