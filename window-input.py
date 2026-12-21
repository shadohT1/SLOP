"""Send timed key presses, clicks and drags to a program's window (Windows), to test games and other programs with real input.

Each step is "SECONDS ACTION", given as arguments or one per line in a file (# starts a comment):
  1.5 alt+k             keys pressed together, released in reverse order
  3 click:460,181       left click at a pixel of the window's client area
  4 drag:310,149,450    press at (310,149), move along the row to x 450, release
Keys go as scan codes, so programs that read DirectInput see them: a-z, 0-9, f1-f12, up, down, left, right,
enter, esc, space, tab, backspace, delete, insert, home, end, pageup, pagedown, minus, equals, grave, shift,
ctrl, alt. Times count from when the window is first in front.

The window is the first visible top-level window of the named program. A step whose time comes while the
window is not in front is skipped and reported, so input never goes to another program. Exit code 1 if
any step was skipped. A game that draws its own mouse cursor may need its system cursor turned on for clicks.

Usage:
  python window-input.py --exe Tribes.exe "1 alt+k" "3 down" "5 click:460,181"
  python window-input.py --exe Tribes.exe --file steps.txt [--wait 90] [--start-file ready.txt]
  python window-input.py --exe Tribes.exe --file steps.txt --dry-run
"""
import argparse
import ctypes
import os
import sys
import time

SCAN = {'esc': 0x01, 'minus': 0x0C, 'equals': 0x0D, 'backspace': 0x0E, 'tab': 0x0F, 'enter': 0x1C, 'ctrl': 0x1D,
        'shift': 0x2A, 'grave': 0x29, 'alt': 0x38, 'space': 0x39, 'f11': 0x57, 'f12': 0x58}
SCAN.update({c: 0x02 + i for i, c in enumerate('123456789')}, **{'0': 0x0B})
for row, first in (('qwertyuiop', 0x10), ('asdfghjkl', 0x1E), ('zxcvbnm', 0x2C)):
    SCAN.update({c: first + i for i, c in enumerate(row)})
SCAN.update({f'f{n}': 0x3A + n for n in range(1, 11)})
EXTENDED = {'up': 0x48, 'down': 0x50, 'left': 0x4B, 'right': 0x4D, 'home': 0x47, 'end': 0x4F, 'pageup': 0x49,
            'pagedown': 0x51, 'insert': 0x52, 'delete': 0x53}


def parse_step(text):
    """'3 click:10,20' -> (3.0, 'click', (10, 20)); keys -> (t, 'keys', ['alt', 'k'])."""
    parts = text.split()
    if len(parts) != 2:
        raise ValueError(f'expected "SECONDS ACTION": {text!r}')
    try:
        at = float(parts[0])
    except ValueError:
        raise ValueError(f'not a time in seconds: {parts[0]!r}')
    action = parts[1].lower()
    for kind, count in (('click', 2), ('drag', 3)):
        if action.startswith(kind + ':'):
            try:
                numbers = tuple(int(n) for n in action[len(kind) + 1:].split(','))
            except ValueError:
                numbers = ()
            if len(numbers) != count:
                raise ValueError(f'{kind} needs {count} whole numbers: {text!r}')
            return at, kind, numbers
    keys = action.split('+')
    unknown = [k for k in keys if k not in SCAN and k not in EXTENDED]
    if unknown:
        raise ValueError(f'unknown key {unknown[0]!r} in {text!r}')
    return at, 'keys', keys


class Input:
    """SendInput, window lookup and cursor placement (Windows only)."""

    def __init__(self):
        from ctypes import wintypes as W
        self.W, self.user32, self.kernel32 = W, ctypes.windll.user32, ctypes.windll.kernel32
        self.user32.SetProcessDPIAware()  # client pixels are real pixels on a scaled display

        class KEYBDINPUT(ctypes.Structure):
            _fields_ = [('wVk', W.WORD), ('wScan', W.WORD), ('dwFlags', W.DWORD), ('time', W.DWORD),
                        ('dwExtraInfo', ctypes.c_size_t)]

        class MOUSEINPUT(ctypes.Structure):
            _fields_ = [('dx', W.LONG), ('dy', W.LONG), ('mouseData', W.DWORD), ('dwFlags', W.DWORD),
                        ('time', W.DWORD), ('dwExtraInfo', ctypes.c_size_t)]

        class UNION(ctypes.Union):
            _fields_ = [('ki', KEYBDINPUT), ('mi', MOUSEINPUT), ('pad', ctypes.c_byte * 32)]

        class INPUT(ctypes.Structure):
            _anonymous_ = ('u',)
            _fields_ = [('type', W.DWORD), ('u', UNION)]

        self.KEYBDINPUT, self.MOUSEINPUT, self.INPUT = KEYBDINPUT, MOUSEINPUT, INPUT

    def send(self, item):
        self.user32.SendInput(1, ctypes.byref(item), ctypes.sizeof(self.INPUT))

    def key(self, name, up):
        code, ext = (EXTENDED[name], 1) if name in EXTENDED else (SCAN[name], 0)
        item = self.INPUT(type=1)
        item.ki = self.KEYBDINPUT(0, code, 0x0008 | ext | (0x0002 if up else 0), 0, 0)  # SCANCODE, EXTENDED, KEYUP
        self.send(item)

    def mouse(self, flags):  # 1 move (a zero move, so a DirectInput cursor notices), 2 left down, 4 left up
        item = self.INPUT(type=0)
        item.mi = self.MOUSEINPUT(0, 0, 0, flags, 0, 0)
        self.send(item)

    def window(self, exe):
        W, found = self.W, []

        @ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
        def each(hwnd, _):
            pid = W.DWORD()
            self.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            process = self.kernel32.OpenProcess(0x1000, False, pid.value)  # QUERY_LIMITED_INFORMATION
            if process:
                buf, size = ctypes.create_unicode_buffer(32768), W.DWORD(32768)
                if self.kernel32.QueryFullProcessImageNameW(process, 0, buf, ctypes.byref(size)) \
                        and os.path.basename(buf.value).lower() == exe.lower() and self.user32.IsWindowVisible(hwnd):
                    found.append(hwnd)
                self.kernel32.CloseHandle(process)
            return True
        self.user32.EnumWindows(each, 0)
        return found[0] if found else None

    def in_front(self, hwnd):
        return self.user32.GetForegroundWindow() == hwnd

    def bring_front(self, hwnd, seconds):
        end = time.time() + seconds
        while not self.in_front(hwnd) and time.time() < end:
            self.user32.SetForegroundWindow(hwnd)
            time.sleep(0.5)
        return self.in_front(hwnd)

    def cursor_to(self, hwnd, x, y):
        point = self.W.POINT(x, y)
        self.user32.ClientToScreen(hwnd, ctypes.byref(point))
        self.user32.SetCursorPos(point.x, point.y)


def act(inp, hwnd, kind, values):
    if kind == 'keys':
        for k in values:
            inp.key(k, False)
            time.sleep(0.03)
        time.sleep(0.08)
        for k in reversed(values):
            inp.key(k, True)
            time.sleep(0.03)
    elif kind == 'click':
        inp.cursor_to(hwnd, *values)
        for flags, pause in ((1, 0.15), (2, 0.1), (4, 0.08)):
            time.sleep(pause)
            inp.mouse(flags)
    else:
        x1, y, x2 = values
        inp.cursor_to(hwnd, x1, y)
        time.sleep(0.15)
        inp.mouse(2)
        for k in range(1, 11):
            time.sleep(0.04)
            inp.cursor_to(hwnd, x1 + (x2 - x1) * k // 10, y)
            inp.mouse(1)
        time.sleep(0.1)
        inp.mouse(4)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0], formatter_class=argparse.RawDescriptionHelpFormatter,
                                     epilog='\n'.join(__doc__.splitlines()[2:]))
    parser.add_argument('steps', nargs='*', help='"SECONDS ACTION"')
    parser.add_argument('--exe', required=True, help='program file name, such as Tribes.exe')
    parser.add_argument('--file', help='steps, one per line')
    parser.add_argument('--wait', type=float, default=60, help='seconds to wait for the window (default 60)')
    parser.add_argument('--start-file', help='wait until this file exists before starting (a program can write it when ready)')
    parser.add_argument('--dry-run', action='store_true', help='check and print the steps, send nothing')
    args = parser.parse_args()

    lines = list(args.steps)
    if args.file:
        try:
            with open(args.file, encoding='utf-8') as f:
                lines += [ln.split('#')[0] for ln in f]
        except OSError as error:
            sys.exit(f'error: {error}')
    try:
        steps = sorted((parse_step(ln) for ln in lines if ln.strip()), key=lambda s: s[0])
    except ValueError as error:
        sys.exit(f'error: {error}')
    if not steps:
        sys.exit('error: no steps')
    if args.dry_run:
        for at, kind, values in steps:
            print(f'{at:7.2f}  {kind} {"+".join(values) if kind == "keys" else ",".join(map(str, values))}')
        return 0
    if sys.platform != 'win32':
        sys.exit('error: sending input needs Windows')

    inp, end = Input(), time.time() + args.wait
    while args.start_file and not os.path.exists(args.start_file):
        if time.time() > end:
            sys.exit(f'error: {args.start_file} did not appear within {args.wait:g} s')
        time.sleep(0.2)
    hwnd = inp.window(args.exe)
    while not hwnd and time.time() < end:
        time.sleep(0.5)
        hwnd = inp.window(args.exe)
    if not hwnd:
        sys.exit(f'error: no visible window of {args.exe} within {args.wait:g} s')
    if not inp.bring_front(hwnd, 20):
        sys.exit(f'error: the {args.exe} window did not come to the front')
    start, skipped = time.time(), 0
    for at, kind, values in steps:
        time.sleep(max(0.0, start + at - time.time()))
        label = '+'.join(values) if kind == 'keys' else f'{kind} ' + ','.join(map(str, values))
        if not inp.in_front(hwnd) and not inp.bring_front(hwnd, 0.6):
            print(f'{time.time() - start:7.2f}  SKIPPED {label}: window not in front')
            skipped += 1
            continue
        act(inp, hwnd, kind, values)
        print(f'{time.time() - start:7.2f}  {label}')
    return 1 if skipped else 0


if __name__ == '__main__':
    sys.exit(main())
