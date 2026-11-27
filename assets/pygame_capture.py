#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""无显示器环境下运行 pygame 程序，并把画面保存为 PNG。

用法：pygame_capture.py <src.py> <out.png>

思路：强制 SDL dummy 视频/音频驱动，拦截 display.flip / update / quit，
在每次刷新前把当前 Surface 存成 PNG；程序结束时再兜底存一次。
这样即使选手代码是 `while True: ...` 的死循环，也能留下最后一帧。
"""
import os
import sys
import traceback

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

SRC = sys.argv[1] if len(sys.argv) > 1 else 'user.py'
OUT = sys.argv[2] if len(sys.argv) > 2 else 'out.png'

import pygame  # noqa: E402


def _save():
    try:
        surf = pygame.display.get_surface()
        if surf is not None:
            pygame.image.save(surf, OUT)
    except Exception:
        pass


_orig_flip = pygame.display.flip
pygame.display.flip = lambda *a, **k: (_save(), _orig_flip(*a, **k))[1]

_orig_update = pygame.display.update
pygame.display.update = lambda *a, **k: (_save(), _orig_update(*a, **k))[1]

_orig_quit = pygame.quit
pygame.quit = lambda *a, **k: (_save(), _orig_quit(*a, **k))[1]


def main():
    try:
        with open(SRC, 'r', encoding='utf-8', errors='replace') as f:
            src = f.read()
    except OSError as e:
        print('无法读取源码：%s' % e, file=sys.stderr)
        return 2
    g = {'__name__': '__main__', '__file__': SRC, '__builtins__': __builtins__}
    try:
        exec(compile(src, SRC, 'exec'), g)
    except SystemExit:
        pass
    except BaseException:
        traceback.print_exc()
    _save()
    return 0


if __name__ == '__main__':
    sys.exit(main())
