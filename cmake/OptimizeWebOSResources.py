#!/usr/bin/env python3
"""Optimize staged webOS audio and maximize the IPK data archive gzip level."""

import gzip
import os
import subprocess
import sys
import tempfile
from pathlib import Path


BITRATE = "32k"
SAMPLE_RATE = "22050"


def java_hash(filename):
    value = 0
    for byte in filename.encode("ascii"):
        value = (value * 31 + byte) & 0xFFFFFFFF
    return value


def transform_mus(data, filename, encrypt):
    seed = java_hash(filename)
    transformed = bytearray(len(data))
    for index, value in enumerate(data):
        plain = value if encrypt else value ^ ((seed >> 8) & 0xFF)
        transformed[index] = plain ^ ((seed >> 8) & 0xFF) if encrypt else plain
        signed = plain if plain < 128 else plain - 256
        seed = (seed * 498729871 + 85731 * signed) & 0xFFFFFFFF
    return bytes(transformed)


def encode_audio(ffmpeg, data):
    command = [
        ffmpeg,
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        "pipe:0",
        "-map_metadata",
        "-1",
        "-vn",
        "-ac",
        "1",
        "-ar",
        SAMPLE_RATE,
        "-c:a",
        "libvorbis",
        "-b:a",
        BITRATE,
        "-f",
        "ogg",
        "pipe:1",
    ]
    result = subprocess.run(command, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        raise RuntimeError("ffmpeg audio conversion failed: " + result.stderr.decode("utf-8", "replace"))
    if not result.stdout.startswith(b"OggS"):
        raise RuntimeError("ffmpeg produced an invalid OGG stream")
    return result.stdout


def optimize_resources(root, ffmpeg):
    root = Path(root)
    changed = 0
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in {".ogg", ".mus"}:
            continue
        original = path.read_bytes()
        is_mus = path.suffix.lower() == ".mus"
        decoded = transform_mus(original, path.name, encrypt=False) if is_mus else original
        encoded = encode_audio(ffmpeg, decoded)
        replacement = transform_mus(encoded, path.name, encrypt=True) if is_mus else encoded
        if len(replacement) >= len(original):
            continue
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
            temporary.write(replacement)
            temporary_path = temporary.name
        os.replace(temporary_path, path)
        changed += 1
    print("Optimized {} staged audio files at mono/{} Hz (Vorbis {})".format(changed, SAMPLE_RATE, BITRATE))


def optimize_ipk(path):
    archive_path = Path(path)
    archive = archive_path.read_bytes()
    if not archive.startswith(b"!<arch>\n"):
        raise RuntimeError("ares-package output is not an ar-format IPK")

    members = []
    offset = 8
    replaced_data = False
    while offset < len(archive):
        header = archive[offset : offset + 60]
        if len(header) != 60 or header[58:60] != b"`\n":
            raise RuntimeError("Malformed IPK ar member header")
        name = header[:16].decode("ascii").strip().rstrip("/")
        size = int(header[48:58].decode("ascii").strip())
        offset += 60
        body = archive[offset : offset + size]
        if len(body) != size:
            raise RuntimeError("Truncated IPK ar member")
        offset += size + (size & 1)

        if name == "data.tar.gz":
            if not body.startswith(b"\x1f\x8b"):
                raise RuntimeError("IPK data.tar.gz is not gzip encoded")
            body = gzip.compress(gzip.decompress(body), compresslevel=9, mtime=0)
            header = header[:48] + "{:>10}".format(len(body)).encode("ascii") + header[58:]
            replaced_data = True
        members.append((header, body))

    if not replaced_data:
        raise RuntimeError("IPK does not contain data.tar.gz")

    output = bytearray(b"!<arch>\n")
    for header, body in members:
        output.extend(header)
        output.extend(body)
        if len(body) & 1:
            output.extend(b"\n")
    with tempfile.NamedTemporaryFile(dir=archive_path.parent, delete=False) as temporary:
        temporary.write(output)
        temporary_path = temporary.name
    os.replace(temporary_path, archive_path)
    print("Recompressed IPK data.tar.gz with gzip level 9")


def main():
    if len(sys.argv) < 2:
        raise RuntimeError("expected optimize-resources or optimize-ipk operation")
    if sys.argv[1] == "optimize-resources" and len(sys.argv) == 4:
        optimize_resources(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == "optimize-ipk" and len(sys.argv) == 3:
        optimize_ipk(sys.argv[2])
    else:
        raise RuntimeError("invalid optimizer arguments")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("webOS package optimization failed: {}".format(error), file=sys.stderr)
        sys.exit(1)
