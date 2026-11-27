#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""运行 tkinter 程序并在外部截图期间保持窗口存活。

用法：tk_capture.py <src.py>

- 用户代码若调用 mainloop()，会正常阻塞，外部 sleep 2 秒后截图即可；
- 用户代码若只是创建窗口就结束，这里会继续 update 窗口最多 4 秒，
  保证外部截图时窗口还在。
"""
import sys
import time
import traceback

SRC = sys.argv[1] if len(sys.argv) > 1 else 'user.py'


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
        return 0
    except BaseException:
        traceback.print_exc()
        return 0

    # 走到这里说明用户代码没有进入 mainloop，尽量把窗口多留一会儿
    try:
        import tkinter as tk
        root = getattr(tk, '_default_root', None)
        if root is not None:
            for _ in range(40):
                root.update()
                time.sleep(0.1)
    except Exception:
        pass
    return 0


if __name__ == '__main__':
    sys.exit(main())
