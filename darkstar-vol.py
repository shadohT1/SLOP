"""List or extract a Darkstar engine volume (Starsiege, Tribes 1 .vol files: "PVOL" and Starsiege's " VOL").

Usage:
  python darkstar-vol.py VOLUME.vol                 list: name, size, compression type
  python darkstar-vol.py VOLUME.vol --extract DIR   write the uncompressed entries into DIR
  python darkstar-vol.py FOLDER                     every file under FOLDER and every entry of every volume
                                                    and ZIP in it, volumes inside volumes or ZIPs included:
                                                    container, entry, size, compression (tab-separated)

Only uncompressed entries (type 0) are extracted; compressed ones are listed and skipped, and a compressed
volume inside another is listed but not opened. Entry names are written as plain file names in DIR: a name
with a path separator or ".." is refused. A nested container is named outer.vol!inner.vol.
"""
import argparse
import io
import os
import struct
import sys
import zipfile


def entries(data):
    if data[:4] not in (b'PVOL', b' VOL'):
        raise ValueError('not a PVOL or " VOL" volume')
    foot = struct.unpack_from('<I', data, 4)[0]
    while data[foot:foot + 4] in (b'vols', b'voli') and data[foot + 4:foot + 8] == bytes(4):
        foot += 8  # Starsiege's " VOL" starts its footer with an empty name block and index
    if data[foot:foot + 4] != b'vols':
        raise ValueError('no "vols" name block')
    size = struct.unpack_from('<I', data, foot + 4)[0]
    names = data[foot + 8:foot + 8 + size]
    i = data.find(b'voli', foot + 8 + size)  # the name block is padded
    if i < 0:
        raise ValueError('no "voli" index block')
    for k in range(struct.unpack_from('<I', data, i + 4)[0] // 17):
        _, name_at, offset, length, kind = struct.unpack_from('<IIIIB', data, i + 8 + 17 * k)
        yield names[name_at:names.index(b'\0', name_at)].decode('latin-1'), offset, length, kind


def members(data):
    """(entry name, size, compression, stored bytes or None) of a volume or ZIP held in data."""
    if data[:2] == b'PK':
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            return [(i.filename, i.file_size, f'zip-{i.compress_type}',
                     z.read(i) if i.filename.lower().endswith(('.vol', '.zip')) else None)
                    for i in z.infolist() if not i.is_dir()]
    return [(entry, length, kind, data[offset + 8:offset + 8 + length] if kind == 0 else None)
            for entry, offset, length, kind in entries(data)]


def walk(container, data, rows):
    try:
        found = members(data)
    except Exception as error:  # a damaged volume, an encrypted ZIP, a ZIP method zipfile lacks: list it, go on
        rows.append((container, f'<unreadable: {error}>', 0, ''))
        return
    for entry, size, kind, stored in found:
        rows.append((container, entry, size, kind))
        if stored is not None and entry.lower().endswith(('.vol', '.zip')):
            walk(f'{container}!{entry}', stored, rows)


def inventory(folder):
    rows = []
    for top, dirs, files in os.walk(folder):
        dirs.sort()
        for f in sorted(files):
            rel = os.path.relpath(os.path.join(top, f), folder)
            rows.append(('', rel, os.path.getsize(os.path.join(top, f)), ''))
            if f.lower().endswith(('.vol', '.zip')):
                with open(os.path.join(top, f), 'rb') as fh:
                    walk(rel, fh.read(), rows)
    print('container\tentry\tsize\tcompression')
    for row in rows:
        print('\t'.join(map(str, row)))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0], formatter_class=argparse.RawDescriptionHelpFormatter,
                                     epilog='\n'.join(__doc__.splitlines()[2:]))
    parser.add_argument('volume', help='a .vol file, or a folder to list')
    parser.add_argument('--extract', metavar='DIR')
    args = parser.parse_args()
    if os.path.isdir(args.volume):
        if args.extract:
            sys.exit('error: --extract takes one volume, not a folder')
        return inventory(args.volume)
    try:
        data = open(args.volume, 'rb').read()
        items = list(entries(data))
    except (OSError, ValueError, struct.error) as error:
        sys.exit(f'error: {args.volume}: {error}')
    skipped = 0
    for name, offset, length, kind in items:
        print(f'{name} {length} type {kind}')
        if not args.extract:
            continue
        if kind != 0:
            skipped += 1
            continue
        if os.path.basename(name) != name or name in ('', '.', '..') or '/' in name or '\\' in name:
            sys.exit(f'error: refusing unsafe entry name {name!r}')
        if data[offset:offset + 4] != b'VBLK':
            sys.exit(f'error: {name}: no VBLK header at {offset:#x}')
        os.makedirs(args.extract, exist_ok=True)
        with open(os.path.join(args.extract, name), 'wb') as out:
            out.write(data[offset + 8:offset + 8 + length])
    if args.extract:
        print(f'{len(items) - skipped} extracted, {skipped} compressed entries skipped')


if __name__ == '__main__':
    main()
