"""A small VT screen model for the T31/T32 tests: what zle and the goblin frames need, nothing more.

Handles printable text with autowrap, CR/LF/BS/TAB, CUP/CUU/CUD/CUF/CUB/CHA, EL, ED, ICH/DCH/ECH, IL/DL,
DECSC/DECRC (ESC 7 / ESC 8), scrolling, and cursor show/hide (`?25`). SGR, modes and OSC are ignored.
`scroll` records every line that scrolled off the top (the terminal's scrollback), oldest first.
"""
from __future__ import annotations

import re

_CSI = re.compile(r"\x1b\[([?>=<]?)([0-9;]*)([ -/]*)([@-~])")


class Screen:
    def __init__(self, rows: int = 24, cols: int = 80):
        self.R, self.C = rows, cols
        self.g = [[" "] * cols for _ in range(rows)]
        self.y = self.x = 0
        self.saved = (0, 0)
        self.hidden = False
        self.wrap = False
        self.scrolled = 0
        self.scroll = []
        self.buf = ""

    def _blank(self):
        return [" "] * self.C

    def _lf(self):
        if self.y == self.R - 1:
            self.scroll.append("".join(self.g[0]).rstrip())
            self.g.pop(0)
            self.g.append(self._blank())
            self.scrolled += 1
        else:
            self.y += 1

    def _put(self, ch):
        if self.wrap:
            self.x, self.wrap = 0, False
            self._lf()
        self.g[self.y][self.x] = ch
        if self.x == self.C - 1:
            self.wrap = True
        else:
            self.x += 1

    def feed(self, data: str) -> None:
        d = self.buf + data
        i, n = 0, len(d)
        while i < n:
            c = d[i]
            if c == "\x1b":
                if i + 1 >= n:
                    break
                nx = d[i + 1]
                if nx == "[":
                    m = _CSI.match(d, i)
                    if not m:
                        if n - i < 24:
                            break
                        i += 2
                        continue
                    self._csi(m.group(1), m.group(2), m.group(4))
                    i = m.end()
                    continue
                if nx == "7":
                    self.saved = (self.y, self.x)
                elif nx == "8":
                    self.y, self.x = self.saved
                    self.wrap = False
                elif nx == "]":
                    j = d.find("\x07", i)
                    if j < 0:
                        break
                    i = j + 1
                    continue
                elif nx in "()":
                    if i + 2 >= n:
                        break
                    i += 3
                    continue
                i += 2
                continue
            if c == "\r":
                self.x, self.wrap = 0, False
            elif c == "\n":
                self._lf()
                self.wrap = False
            elif c == "\b":
                self.x, self.wrap = max(0, self.x - 1), False
            elif c == "\t":
                self.x = min(self.C - 1, (self.x // 8 + 1) * 8)
            elif ord(c) >= 32 and c != "\x7f":
                self._put(c)
            i += 1
        self.buf = d[i:]

    def _csi(self, prefix, args, final):
        nums = [int(x) if x else 0 for x in args.split(";")] if args else []
        n = nums[0] if nums and nums[0] else 1
        if prefix == "?":
            if args == "25":
                self.hidden = final == "l"
            return
        if prefix or final == "m":
            return
        self.wrap = False
        row = self.g[self.y]
        if final == "A":
            self.y = max(0, self.y - n)
        elif final == "B":
            self.y = min(self.R - 1, self.y + n)
        elif final == "C":
            self.x = min(self.C - 1, self.x + n)
        elif final == "D":
            self.x = max(0, self.x - n)
        elif final == "G":
            self.x = min(self.C - 1, n - 1)
        elif final in "Hf":
            r = nums[0] if nums and nums[0] else 1
            c = nums[1] if len(nums) > 1 and nums[1] else 1
            self.y, self.x = min(self.R - 1, r - 1), min(self.C - 1, c - 1)
        elif final == "K":
            m = nums[0] if nums else 0
            if m == 0:
                row[self.x:] = [" "] * (self.C - self.x)
            elif m == 1:
                row[:self.x + 1] = [" "] * (self.x + 1)
            else:
                self.g[self.y] = self._blank()
        elif final == "J":
            m = nums[0] if nums else 0
            if m == 0:
                row[self.x:] = [" "] * (self.C - self.x)
                for r in range(self.y + 1, self.R):
                    self.g[r] = self._blank()
            elif m == 1:
                row[:self.x + 1] = [" "] * (self.x + 1)
                for r in range(self.y):
                    self.g[r] = self._blank()
            else:
                self.g = [self._blank() for _ in range(self.R)]
        elif final == "P":
            del row[self.x:self.x + n]
            row.extend([" "] * (self.C - len(row)))
        elif final == "@":
            row[self.x:self.x] = [" "] * n
            del row[self.C:]
        elif final == "X":
            row[self.x:self.x + n] = [" "] * min(n, self.C - self.x)
        elif final == "L":
            for _ in range(min(n, self.R - self.y)):
                self.g.insert(self.y, self._blank())
                self.g.pop()
        elif final == "M":
            for _ in range(min(n, self.R - self.y)):
                del self.g[self.y]
                self.g.append(self._blank())

    def lines(self) -> list:
        return ["".join(r).rstrip() for r in self.g]

    def everything(self) -> str:
        """Scrollback and screen together."""
        return "\n".join(self.scroll + self.lines())

    def text(self) -> str:
        return "\n".join(self.lines())

    def cursor_line(self) -> str:
        return "".join(self.g[self.y]).rstrip()
