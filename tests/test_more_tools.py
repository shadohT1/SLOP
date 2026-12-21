"""The archive, Tribes, Unity, NUnit, image and PE tools on synthetic input. Image tools are skipped without Pillow,
pe-metadata without pefile. usage: python tests/test_more_tools.py"""
import os
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run(tool, *args, code=0):
    out = subprocess.run([sys.executable, str(ROOT / tool), *map(str, args)], capture_output=True, text=True)
    if code is not None and out.returncode != code:
        raise AssertionError(f'{tool} exit {out.returncode}\n{out.stdout}\n{out.stderr}')
    return out.stdout + out.stderr


def need(module):
    try:
        __import__(module)
        return True
    except ImportError:
        return False


class MoreTools(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def zip(self, name, members):
        path = self.dir / name
        with zipfile.ZipFile(path, 'w') as z:
            for member, data in members.items():
                z.writestr(member, data)
        return path

    def test_pk3_find_and_zip_usage(self):
        (self.dir / 'paks').mkdir()
        bsp = b'IBSP' + b'\0' * 100
        with zipfile.ZipFile(self.dir / 'paks' / 'a.pk3', 'w') as z:
            z.writestr('maps/mymap1.bsp', bsp)
            z.writestr('textures/wall/brick.tga', b'x' * 1000)
        self.assertIn('textures/wall/brick.tga', run('pk3-find.py', 'brick', self.dir / 'paks'))
        self.assertIn('104 bytes sha256', run('pk3-find.py', '--map', 'mymap1', self.dir / 'paks'))
        run('pk3-find.py', '--map', 'nothere', self.dir / 'paks', code=1)
        out = run('zip-usage.py', self.dir / 'paks' / 'a.pk3')
        self.assertIn('textures', out.splitlines()[0])  # the largest group first
        self.assertIn('2 files', out)

    def test_zip_vorbis_info(self):
        ident = b'\x01vorbis' + struct.pack('<IBI', 0, 2, 44100) + b'\0' * 16
        page = lambda granule, body: b'OggS\0\0' + struct.pack('<q', granule) + b'\0' * 13 + body
        archive = self.zip('sounds.zip', {'sound/a/hit.ogg': page(0, ident) + page(88200, b''), 'sound/b/hit.ogg': b'x',
                                          'sound/noise.wav': b'RIFF'})
        self.assertIn('channels 2 rate 44100 samples 88200 (2.00 s)', run('zip-vorbis-info.py', archive, 'sound/a/hit.ogg'))
        self.assertIn('ambiguous', run('zip-vorbis-info.py', archive, 'hit.ogg', code=1))
        self.assertIn('not an Ogg file', run('zip-vorbis-info.py', archive, 'sound/b/hit.ogg', code=1))

    def test_tribes_mission_and_script_tools(self):
        missions = self.dir / 'missions'
        missions.mkdir()
        (missions / 'Test.mis').write_text('$Game::missionType = "CTF";\n$teamScoreLimit = 5;\n'
                                           'instant SimTerrain "Terrain" {\n contGravity = "0 0 -20";\n contDrag = "0";\n};\n'
                                           'instant StaticShape "flag" {\n dataBlock = "Flag";\n};\n'
                                           'instant StaticShape "flag2" {\n dataBlock = "Flag";\n};\n')
        summary = run('tribes-mis-inspect.py', 'summary', missions)
        self.assertIn('Test.mis\tCTF\t\t5\t0 0 -20\t0', summary)
        self.assertIn('2 StaticShape Flag', run('tribes-mis-inspect.py', 'objects', missions / 'Test.mis'))
        self.assertIn('$teamScoreLimit\t5', run('tribes-mis-inspect.py', 'globals', missions))
        stock, mod = self.dir / 'stock', self.dir / 'mod.cs'
        stock.mkdir()
        (stock / 'armor.cs').write_text('PlayerData larmor {\n maxJet = 10;\n mass = 9;\n};\n$Max = 3;\n'
                                        'function Go(%a) { return %a; }\nfunction Stay() { return 1; }\n')
        mod.write_text('PlayerData larmor {\n maxJet = 12;\n mass = 9;\n};\n$Max = 4;\n$New = 1;\n'
                       'function Go(%a) { return %a + 1; }\nfunction Stay() {  return 1;  }  // same body\n')
        self.assertIn('PlayerData\tlarmor\tmaxjet\t10\t12', run('tribes-script-diff.py', 'datablocks', stock, mod))
        globals_out = run('tribes-script-diff.py', 'globals', stock, mod)
        self.assertIn('changed\t$Max\t3\t4', globals_out)
        self.assertIn('new\t$New', globals_out)
        functions = run('tribes-script-diff.py', 'functions', stock, mod)
        self.assertIn('changed\tGo', functions)
        self.assertIn('same\tStay', functions)

    def test_tribes_server_info(self):
        server = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        server.bind(('127.0.0.1', 0))
        port = server.getsockname()[1]

        def answer():
            data, addr = server.recvfrom(64)
            server.sendto(b'\x63' + data[1:] + b'Test Server\0Raindance', addr)
        threading.Thread(target=answer, daemon=True).start()
        out = run('tribes-server-info.py', '127.0.0.1', port, '--timeout', '3')
        server.close()
        self.assertIn('Test Server.Raindance', out)

    def test_unity_scene_path(self):
        scene = self.dir / 'test.unity'
        scene.write_text('%YAML 1.1\n'
                         '--- !u!1 &100\nGameObject:\n  m_Component:\n  - component: {fileID: 101}\n  m_Name: Root\n'
                         '--- !u!4 &101\nTransform:\n  m_GameObject: {fileID: 100}\n  m_Father: {fileID: 0}\n'
                         '--- !u!1 &200\nGameObject:\n  m_Component:\n  - component: {fileID: 201}\n  - component: {fileID: 202}\n'
                         '  m_Name: Child\n'
                         '--- !u!4 &201\nTransform:\n  m_GameObject: {fileID: 200}\n  m_Father: {fileID: 101}\n'
                         '--- !u!65 &202\nBoxCollider:\n  m_GameObject: {fileID: 200}\n')
        self.assertIn('202 Root/Child', run('unity-scene-path.py', scene, '202'))
        self.assertIn('no object', run('unity-scene-path.py', scene, '999', code=1))

    def test_nunit_select(self):
        xml = self.dir / 'r.xml'
        xml.write_text('<test-run><test-case fullname="A.B.One(1)" result="Passed"/><test-case fullname="A.B.One(2)" result="Passed"/>'
                       '<test-case fullname="A.B.Two" result="Failed"/></test-run>')
        self.assertEqual(run('nunit-select.py', xml, '--passed').strip(), 'A.B.One')
        self.assertEqual(run('nunit-select.py', xml, '--failed', '--regex').strip(), r'^(A\.B\.Two)$')
        run('nunit-select.py', xml, '--suffix', 'Three', code=1)

    @unittest.skipUnless(need('PIL'), 'Pillow is not installed')
    def test_image_tools(self):
        from PIL import Image
        base = Image.new('RGB', (40, 40), (0, 0, 0))
        for x in range(10, 20):
            for y in range(10, 20):
                base.putpixel((x, y), (255, 255, 255))
        base.save(self.dir / 'f0.png')
        moved = Image.new('RGB', (40, 40), (0, 0, 0))
        moved.paste(base.crop((10, 10, 20, 20)), (12, 11))
        moved.save(self.dir / 'f1.png')
        self.assertIn('dx=2 dy=1', run('frame-shift.py', '--box', 8, 8, 22, 22, self.dir / 'f0.png', self.dir / 'f1.png'))
        out = run('crop-compare.py', self.dir / 'strip.png', '--box', 10, 10, 20, 20, '--scale', 3, self.dir / 'f0.png', self.dir / 'f1.png')
        self.assertIn('2 crops, 64x30', out)
        out = run('image-label-sheet.py', self.dir / 'sheet.png', f'a={self.dir / "f0.png"}', f'b={self.dir / "f1.png"}', '--size', 32)
        self.assertIn('2 tiles, 64x52', out)
        run('image-label-sheet.py', self.dir / 'bad.png', 'nolabel', code=2)
        rgba = Image.new('RGBA', (2, 2), (255, 0, 0, 0))
        rgba.putpixel((0, 0), (10, 20, 30, 255))
        rgba.save(self.dir / 'icon.png')
        archive = self.zip('tex.zip', {'textures/icon.png': (self.dir / 'icon.png').read_bytes()})
        self.assertIn('alpha min/mean/max 0/63.8/255 alpha>0 1', run('zip-image-stats.py', archive, 'icon.png'))

    @unittest.skipUnless(need('pefile') and sys.platform == 'win32', 'needs pefile and a Windows python.exe')
    def test_pe_inspect(self):
        exe = sys.executable  # the running Python is a PE file on Windows
        info = run('pe-inspect.py', 'info', exe)
        self.assertIn('section .text', info)
        entry = info.split()[4]
        self.assertIn(entry[2:].lstrip('0')[:6], run('pe-inspect.py', 'dump', exe, entry, 16))
        self.assertIn('This program cannot be run in DOS mode', run('pe-inspect.py', 'strings', exe, '-n', 20))
        self.assertIn('offset 0x0', run('pe-inspect.py', 'find', exe, '4D 5A ?? 00'))
        run('pe-inspect.py', 'info', ROOT / 'README.md', code=1)
        if need('capstone'):
            self.assertIn(entry[2:], run('pe-inspect.py', 'disasm', exe, entry, 2))
            self.assertIn('ret', run('pe-inspect.py', 'disasm', exe, entry, '--function').splitlines()[-1])
            # lea rcx, [rip + x] (or [x] in 32-bit code): some of them load a string the note shows
            leas = [line.split()[3] for line in run('pe-inspect.py', 'find', exe, '48 8D 0D' if info.startswith('PE32+') else '8D 0D',
                                                     code=None).splitlines() if ' va ' in line][:40]
            notes = [run('pe-inspect.py', 'disasm', exe, va, 1) for va in leas]
            self.assertTrue(any('"' in n and '; [0x' in n for n in notes), notes[:3])

    def test_window_input(self):
        steps = self.dir / 'steps.txt'
        steps.write_text('# menu\n3 drag:310,149,450\n1.5 Alt+K  # open\n\n2 click:460,181\n')
        out = run('window-input.py', '--exe', 'game.exe', '--file', steps, '0.5 down', '--dry-run')
        self.assertEqual(out.split(), ['0.50', 'keys', 'down', '1.50', 'keys', 'alt+k', '2.00', 'click', '460,181',
                                       '3.00', 'drag', '310,149,450'])
        self.assertIn("unknown key 'altt'", run('window-input.py', '--exe', 'game.exe', '1 altt+k', '--dry-run', code=1))
        self.assertIn('drag needs 3', run('window-input.py', '--exe', 'game.exe', '1 drag:1,2', '--dry-run', code=1))
        out = run('window-input.py', '--exe', 'no-such-program.exe', '--wait', 0, '1 a', code=1)
        self.assertIn('no visible window' if sys.platform == 'win32' else 'needs Windows', out)

    def test_darkstar_vol(self):
        names = b'a.txt\0b.dat\0'
        blocks = [b'VBLK' + struct.pack('<I', 5) + b'hello', b'VBLK' + struct.pack('<I', 3) + b'xyz']
        body = b''.join(blocks)
        foot = 8 + len(body)
        index = struct.pack('<IIIIB', 0, 0, 8, 5, 0) + struct.pack('<IIIIB', 0, 6, 8 + len(blocks[0]), 3, 1)
        vol = (b'PVOL' + struct.pack('<I', foot) + body + b'vols' + struct.pack('<I', len(names)) + names +
               b'voli' + struct.pack('<I', len(index)) + index)
        (self.dir / 'test.vol').write_bytes(vol)
        self.assertIn('b.dat 3 type 1', run('darkstar-vol.py', self.dir / 'test.vol'))
        self.assertIn('1 extracted, 1 compressed', run('darkstar-vol.py', self.dir / 'test.vol', '--extract', self.dir / 'out'))
        self.assertEqual((self.dir / 'out' / 'a.txt').read_bytes(), b'hello')
        # Starsiege's " VOL": the footer starts with an empty name block and index
        starsiege = (b' VOL' + struct.pack('<I', foot) + body + b'vols' + bytes(4) + b'voli' + bytes(4) + vol[foot:])
        (self.dir / 'game' / 'sub').mkdir(parents=True)
        (self.dir / 'game' / 'sub' / 'terrain.ted.vol').write_bytes(starsiege)
        self.assertIn('b.dat 3 type 1', run('darkstar-vol.py', self.dir / 'game' / 'sub' / 'terrain.ted.vol'))
        with zipfile.ZipFile(self.dir / 'game' / 'mod.zip', 'w') as z:  # a volume inside a ZIP, and one inside that
            inner = (b'PVOL' + struct.pack('<I', 8 + len(blocks[0])) + blocks[0] + b'vols' + struct.pack('<I', 6) +
                     b'a.txt\0' + b'voli' + struct.pack('<I', 17) + struct.pack('<IIIIB', 0, 0, 8, 5, 0))
            outer_names = b'inner.vol\0'
            outer_body = b'VBLK' + struct.pack('<I', len(inner)) + inner
            z.writestr('base.vol', b'PVOL' + struct.pack('<I', 8 + len(outer_body)) + outer_body + b'vols' +
                       struct.pack('<I', len(outer_names)) + outer_names + b'voli' + struct.pack('<I', 17) +
                       struct.pack('<IIIIB', 0, 0, 8, len(inner), 0))
        rows = run('darkstar-vol.py', self.dir / 'game').splitlines()
        self.assertEqual(rows[0], 'container\tentry\tsize\tcompression')
        self.assertIn('mod.zip!base.vol!inner.vol\ta.txt\t5\t0', rows)
        self.assertIn(f'sub{os.sep}terrain.ted.vol\tb.dat\t3\t1', rows)
        self.assertIn(f'\tsub{os.sep}terrain.ted.vol\t{len(starsiege)}\t', rows)

    def test_zip_grep(self):
        archive = self.zip('scripts.vl2', {'scripts/armor.cs': 'datablock PlayerData(Light)\n{\n   jetForce = 236;\n};\n',
                                           'readme.txt': 'nothing here'})
        self.assertIn('scripts.vl2:scripts/armor.cs:3: jetForce = 236;', run('zip-grep.py', archive, '-e', 'JETFORCE'))
        self.assertIn('scripts/armor.cs (', run('zip-grep.py', self.dir, '--name', 'armor'))
        run('zip-grep.py', archive, '-e', 'jetForce', '--ext', '.txt', code=1)

    def test_text_tools(self):
        mixed = self.dir / 'mixed.txt'
        mixed.write_bytes(b'a\r\nb\nc\r\n')
        self.assertIn('mixed', run('line-endings.py', mixed, code=1))
        run('line-endings.py', mixed, '--to', 'lf')
        self.assertEqual(mixed.read_bytes(), b'a\nb\nc\n')
        conflict = self.dir / 'list.txt'
        conflict.write_text('start\n<<<<<<< HEAD\nours\n=======\ntheirs\n>>>>>>> branch\nend\n')
        self.assertIn('1 hunk(s) kept', run('conflict-keep-both.py', conflict))
        self.assertEqual(conflict.read_text(), 'start\nours\n\ntheirs\nend\n')
        diff = self.dir / 'change.diff'
        diff.write_text('--- a/f.txt\n+++ b/f.txt\n@@ -1,1 +1,1 @@\n-a\n+A\n@@ -9,1 +9,1 @@\n-z\n+Z\n')
        self.assertIn('2 @@ -9,1 +9,1 @@', run('diff-pick-hunks.py', diff, '--list'))
        run('diff-pick-hunks.py', diff, self.dir / 'one.diff', '2')
        self.assertEqual((self.dir / 'one.diff').read_text(), '--- a/f.txt\n+++ b/f.txt\n@@ -9,1 +9,1 @@\n-z\n+Z\n')
        guide = self.dir / 'guide.md'
        guide.write_text('# Guide\n\n1. Press the button to ensure the unit starts.\n')
        out = run('ste-check.py', guide, code=1)
        self.assertIn("'Press' -> push", out)
        self.assertIn("'ensure' -> make sure", out)

    def test_delta_zip(self):
        old, new = self.dir / 'old', self.dir / 'new'
        for root in (old, new):
            (root / 'data').mkdir(parents=True)
            (root / 'same.txt').write_text('same')
        (old / 'data' / 'level.bin').write_bytes(b'v1')
        (new / 'data' / 'level.bin').write_bytes(b'v2')
        (new / 'added.txt').write_text('new')
        out = run('delta-zip.py', 'make', old, new, self.dir / 'update.zip')
        self.assertIn('2 changed or new files of 3', out)
        with zipfile.ZipFile(self.dir / 'update.zip') as z:
            self.assertEqual(sorted(z.namelist()), ['added.txt', 'data/level.bin'])
        self.assertIn('OK', run('delta-zip.py', 'check', old, self.dir / 'update.zip', new))
        (old / 'gone.txt').write_text('old only')
        self.assertIn('lacks files', run('delta-zip.py', 'make', old, new, self.dir / 'u2.zip', code=1))

    def test_unity_scene_remove_roots(self):
        scene = self.dir / 'scene.unity'
        scene.write_text('%YAML 1.1\n'
                         '--- !u!1 &100\nGameObject:\n  m_Component:\n  - component: {fileID: 101}\n  m_Name: Keep\n'
                         '--- !u!4 &101\nTransform:\n  m_GameObject: {fileID: 100}\n  m_Father: {fileID: 0}\n'
                         '--- !u!1 &200\nGameObject:\n  m_Component:\n  - component: {fileID: 201}\n  m_Name: Drop\n'
                         '--- !u!4 &201\nTransform:\n  m_GameObject: {fileID: 200}\n  m_Father: {fileID: 0}\n'
                         '--- !u!1 &300\nGameObject:\n  m_Component:\n  - component: {fileID: 301}\n  m_Name: DropChild\n'
                         '--- !u!4 &301\nTransform:\n  m_GameObject: {fileID: 300}\n  m_Father: {fileID: 201}\n')
        self.assertIn('would remove 1 roots, 4 objects', run('unity-scene-remove-roots.py', scene, 'Drop', '--dry-run'))
        self.assertIn('&300', scene.read_text())
        run('unity-scene-remove-roots.py', scene, 'Drop')
        text = scene.read_text()
        self.assertIn('m_Name: Keep', text)
        self.assertNotIn('&200', text)
        self.assertNotIn('&300', text)
        self.assertIn('missing or ambiguous', run('unity-scene-remove-roots.py', scene, 'Nope', code=1))

    def test_mission_tree(self):
        mis = self.dir / 'T.mis'
        mis.write_text('instant SimGroup "MissionGroup" {\n  instant SimGroup "Teams" {\n'
                       '    instant StaticShape "flag" {\n      dataBlock = "Flag";\n    };\n'
                       '    instant Marker "m" {\n      dataBlock = "PathMarker";\n    };\n  };\n};\n')
        out = run('tribes-mis-inspect.py', 'tree', mis)
        self.assertIn('    StaticShape flag : Flag', out)
        self.assertNotIn('Marker', out)
        self.assertIn('Marker m : PathMarker', run('tribes-mis-inspect.py', 'tree', mis, '--markers'))

    @unittest.skipUnless(need('PIL'), 'Pillow is not installed')
    def test_frames_to_gif_and_vertical_strip(self):
        from PIL import Image
        frames = self.dir / 'frames'
        frames.mkdir()
        for i in range(3):
            Image.new('RGB', (64, 32), (i * 80, 0, 0)).save(frames / f'frame{i}.png')
        (frames / 'captions.txt').write_text('0\tStart\n2\tEnd\n')
        out = run('frames-to-gif.py', frames, self.dir / 'clip.gif', '--width', 64, '--captions', frames / 'captions.txt')
        self.assertIn('3 frames', out)
        with Image.open(self.dir / 'clip.gif') as gif:
            self.assertEqual(gif.n_frames, 3)
        out = run('crop-compare.py', self.dir / 'v.png', '--box', 0, 0, 10, 5, '--scale', 1, '--gap', 2, '--vertical',
                  frames / 'frame0.png', frames / 'frame1.png')
        self.assertIn('2 crops, 10x12', out)

    def test_obs_record_without_config(self):
        out = run('obs-record.py', 'status', '--config', self.dir / 'none.json', code=1)
        self.assertIn('no usable OBS config', out)


if __name__ == '__main__':
    unittest.main()
