"""Inspect a Windows PE file (.exe/.dll, 32- or 64-bit): headers, strings, byte patterns, hex dumps, references.

  info     image base, entry point, sections, imports and exports
  strings  printable ASCII strings of at least N characters, with file offsets
  find     a hex byte pattern ("??" = any byte), with file offsets and virtual addresses
  dump     hex dump at a virtual address, with dwords and an ASCII column
  refs     E8 rel32 calls to a virtual address, and absolute pointers to it
  disasm   x86/x64 disassembly at a virtual address (needs capstone). A fixed address an instruction reads or
           pushes is followed by what the file holds there: as u32, f32 and f64, and as text if it is a string

Usage:
  python pe-inspect.py info    FILE [--imports-only | --exports-only]
  python pe-inspect.py strings FILE [-n 6]
  python pe-inspect.py find    FILE "C7 ?? A8 01 00 00"
  python pe-inspect.py dump    FILE VA [LENGTH]
  python pe-inspect.py refs    FILE VA
  python pe-inspect.py disasm  FILE VA [COUNT | --function]

Addresses are hex virtual addresses (image base + RVA). Needs pefile (pip install pefile); disasm also
needs capstone (pip install capstone). Read-only.
"""
import argparse
import re
import struct
import sys

try:
    import pefile
except ImportError:
    sys.exit('error: pefile is required (pip install pefile)')


def hex_int(text):
    try:
        return int(text, 16)
    except ValueError:
        raise argparse.ArgumentTypeError(f'not a hex number: {text}')


def load(path):
    try:
        return pefile.PE(path, fast_load=False)
    except FileNotFoundError:
        sys.exit(f'error: no such file: {path}')
    except pefile.PEFormatError as error:
        sys.exit(f'error: not a PE file ({error}): {path}')


def is64(pe):
    return pe.OPTIONAL_HEADER.Magic == 0x20b


def data_at(pe, va, length):
    rva = va - pe.OPTIONAL_HEADER.ImageBase
    if pe.get_section_by_rva(rva) is None:
        sys.exit(f'error: {va:#x} is not inside a section')
    return pe.get_data(rva, length)


def cmd_info(pe, args):
    base = pe.OPTIONAL_HEADER.ImageBase
    if not (args.imports_only or args.exports_only):
        print(f'{"PE32+" if is64(pe) else "PE32"} base {base:#x} entry {base + pe.OPTIONAL_HEADER.AddressOfEntryPoint:#x}')
        for s in pe.sections:
            name = s.Name.rstrip(b'\0').decode('latin-1')
            print(f'section {name:8} va {base + s.VirtualAddress:#x} size {s.Misc_VirtualSize:#x} raw {s.SizeOfRawData:#x}')
    if not args.exports_only:
        for entry in getattr(pe, 'DIRECTORY_ENTRY_IMPORT', []):
            for imp in entry.imports:
                name = imp.name.decode('latin-1') if imp.name else f'#{imp.ordinal}'
                print(f'import {entry.dll.decode("latin-1")}!{name} iat {imp.address:#x}')
    if not args.imports_only and hasattr(pe, 'DIRECTORY_ENTRY_EXPORT'):
        for exp in pe.DIRECTORY_ENTRY_EXPORT.symbols:
            print(f'export {exp.name.decode("latin-1") if exp.name else "#" + str(exp.ordinal)} {base + exp.address:#x}')


def cmd_strings(pe, args):
    if args.n < 1:
        sys.exit('error: -n must be at least 1')
    for m in re.finditer(rb'[\x20-\x7e]{%d,}' % args.n, pe.__data__):
        print(f'{m.start():#x}: {m.group().decode()}')


def cmd_find(pe, args):
    try:
        pattern = re.compile(b''.join(b'.' if t == '??' else re.escape(bytes([int(t, 16)])) for t in args.pattern.split()), re.S)
    except ValueError:
        sys.exit(f'error: pattern must be hex bytes or ??, got {args.pattern!r}')
    base, hits = pe.OPTIONAL_HEADER.ImageBase, 0
    for m in pattern.finditer(pe.__data__):
        rva = pe.get_rva_from_offset(m.start())
        print(f'offset {m.start():#x}' + (f' va {base + rva:#x}' if rva is not None else '') + f'  {m.group().hex(" ")}')
        hits += 1
    return 0 if hits else 1


def cmd_dump(pe, args):
    data = data_at(pe, args.va, args.length)
    for off in range(0, len(data), 16):
        chunk = data[off:off + 16]
        words = ' '.join(f'{w:08x}' for w in struct.unpack_from(f'<{len(chunk) // 4}I', chunk))
        text = ''.join(chr(b) if 32 <= b < 127 else '.' for b in chunk)
        print(f'{args.va + off:08x}  {words:<36}  {text}')


def cmd_refs(pe, args):
    base = pe.OPTIONAL_HEADER.ImageBase
    size, fmt = (8, '<Q') if is64(pe) else (4, '<I')
    hits = 0
    for s in pe.sections:
        data, start, name = s.get_data(), base + s.VirtualAddress, s.Name.rstrip(b'\0').decode('latin-1')
        for i in range(len(data) - size + 1):
            if struct.unpack_from(fmt, data, i)[0] == args.va:
                print(f'pointer {name} {start + i:#x}')
                hits += 1
        for i in range(1, len(data) - 3):
            if data[i - 1] == 0xE8 and start + i + 4 + struct.unpack_from('<i', data, i)[0] == args.va:
                print(f'call    {name} {start + i - 1:#x}')
                hits += 1
    return 0 if hits else 1


def note(pe, va):
    """What lies at a referenced address in the file: as u32, f32 and f64, and as text if it reads as a string."""
    rva = va - pe.OPTIONAL_HEADER.ImageBase
    section = pe.get_section_by_rva(rva) if 0 <= rva < 2 ** 32 else None
    if section is None or rva - section.VirtualAddress + 8 > section.SizeOfRawData:
        return ''
    data = pe.get_data(rva, 64)
    u32, f32, f64 = struct.unpack_from('<I', data)[0], struct.unpack_from('<f', data)[0], struct.unpack_from('<d', data)[0]
    text = data.split(b'\0')[0]
    text = f' "{text.decode()}"' if len(text) >= 4 and all(32 <= c < 127 for c in text) else ''
    return f'  ; [{va:#x}] u32={u32:#x} f32={f32:g} f64={f64:g}{text}'


def cmd_disasm(pe, args):
    try:
        import capstone
        from capstone import x86
    except ImportError:
        sys.exit('error: capstone is required for disasm (pip install capstone)')
    code = data_at(pe, args.va, 0x4000 if args.function else args.count * 15)
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64 if is64(pe) else capstone.CS_MODE_32)
    md.detail = True
    furthest = args.va
    for i, insn in enumerate(md.disasm(code, args.va)):
        if i >= args.count and not args.function:
            break
        notes = ''
        for op in insn.operands:
            if op.type == x86.X86_OP_MEM and op.mem.index == 0 and op.mem.base in (0, x86.X86_REG_RIP):
                target = op.mem.disp + (insn.address + insn.size if op.mem.base else 0)
                notes += note(pe, target & 0xffffffffffffffff)
            elif op.type == x86.X86_OP_IMM and not insn.mnemonic.startswith(('j', 'call', 'loop')):
                notes += note(pe, op.imm & 0xffffffffffffffff)
        print(f'{insn.address:08x}  {insn.bytes.hex(" "):<30} {insn.mnemonic} {insn.op_str}{notes}')
        if insn.mnemonic.startswith('j') and insn.operands and insn.operands[0].type == x86.X86_OP_IMM:
            furthest = max(furthest, insn.operands[0].imm)
        if args.function and insn.mnemonic.startswith('ret') and insn.address >= furthest:
            break  # the first ret that no forward jump passes


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0], formatter_class=argparse.RawDescriptionHelpFormatter,
                                     epilog='\n'.join(__doc__.splitlines()[2:]))
    sub = parser.add_subparsers(dest='command', required=True)
    info = sub.add_parser('info')
    info.add_argument('file')
    only = info.add_mutually_exclusive_group()
    only.add_argument('--imports-only', action='store_true')
    only.add_argument('--exports-only', action='store_true')
    strings = sub.add_parser('strings')
    strings.add_argument('file')
    strings.add_argument('-n', type=int, default=6, help='shortest string (default 6)')
    find = sub.add_parser('find')
    find.add_argument('file')
    find.add_argument('pattern', help='hex bytes, ?? for any byte')
    dump = sub.add_parser('dump')
    dump.add_argument('file')
    dump.add_argument('va', type=hex_int)
    dump.add_argument('length', type=int, nargs='?', default=64)
    refs = sub.add_parser('refs')
    refs.add_argument('file')
    refs.add_argument('va', type=hex_int)
    disasm = sub.add_parser('disasm')
    disasm.add_argument('file')
    disasm.add_argument('va', type=hex_int)
    disasm.add_argument('count', type=int, nargs='?', default=40)
    disasm.add_argument('--function', action='store_true', help='to the end of the function instead of COUNT instructions')
    args = parser.parse_args()
    return globals()['cmd_' + args.command](load(args.file), args) or 0


if __name__ == '__main__':
    sys.exit(main())
