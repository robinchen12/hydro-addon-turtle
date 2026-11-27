#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Turtle 判题引擎（Hydro addon: turtle-judge）

两种运行模式：
  run   执行用户 python 源码，把画布图形序列化为 JSON（写 stdout）
  check 从 stdin 读入选手图形 JSON，执行 answer.py 得到标准图形，做几何比对

设计要点：
  * 纯标准库，不依赖 tkinter / X11 / Pillow，可在 go-judge 沙箱内运行
  * 用 sys.modules 注入伪 turtle 模块，用户代码 `import turtle` / `from turtle import *` 均可
  * 比对基于“绘图图元”而非像素：线段合并同类共线后做双向最近邻匹配
"""
import sys
import os
import json
import math
import types
import traceback

EPS = 1e-9
NAMED_COLORS = {
    'white': '#ffffff', 'black': '#000000', 'red': '#ff0000', 'green': '#00ff00',
    'blue': '#0000ff', 'yellow': '#ffff00', 'orange': '#ffa500', 'purple': '#800080',
    'pink': '#ffc0cb', 'brown': '#a52a2a', 'gray': '#808080', 'grey': '#808080',
    'cyan': '#00ffff', 'magenta': '#ff00ff', 'gold': '#ffd700', 'silver': '#c0c0c0',
    'navy': '#000080', 'violet': '#ee82ee', 'lime': '#00ff00', 'maroon': '#800000',
    'olive': '#808000', 'teal': '#008080', 'aqua': '#00ffff', 'fuchsia': '#ff00ff',
}


def norm_color(c, mode=1.0):
    if c is None:
        return '#000000'
    if isinstance(c, str):
        s = c.strip().lower()
        if s in NAMED_COLORS:
            return NAMED_COLORS[s]
        if s.startswith('#'):
            if len(s) == 4:  # #rgb
                return '#' + ''.join(ch * 2 for ch in s[1:])
            return s[:7]
        return s
    if isinstance(c, (tuple, list)) and len(c) >= 3:
        v = [x / 255.0 for x in c] if mode >= 255 else list(c)
        return '#%02x%02x%02x' % tuple(max(0, min(255, int(round(x * 255)))) for x in v[:3])
    return str(c)


class Figure:
    def __init__(self):
        self.lines = []   # [x1, y1, x2, y2, color, width]
        self.polys = []   # [[(x,y)...], color]
        self.dots = []    # [x, y, r, color]
        self.texts = []   # [x, y, text, color]
        self.stamps = []  # [x, y, heading, shape]
        self.visible = True
        self.x = 0.0
        self.y = 0.0
        self.heading = 0.0
        self.bg = '#ffffff'
        self.colormode = 1.0

    def dump(self):
        return {
            'lines': self.lines, 'polys': self.polys, 'dots': self.dots,
            'texts': self.texts, 'stamps': self.stamps,
            'visible': self.visible, 'pos': [self.x, self.y],
            'heading': self.heading, 'bg': self.bg,
        }


class NullCanvas:
    def postscript(self, *a, **k):
        return ''

    def get_width(self):
        return 800

    def get_height(self):
        return 600


class Turtle:
    def __init__(self, fig):
        self._fig = fig
        self._pendown = True
        self._pencolor = '#000000'
        self._fillcolor = '#000000'
        self._width = 1
        self._fill_start = None
        self._fill_path = None
        self._visible = True
        self._shape = 'classic'

    # ---------- 基础状态 ----------
    def _pos(self):
        return (self._fig.x, self._fig.y)

    def _setpos(self, x, y, draw=True):
        if draw and self._pendown:
            self._fig.lines.append([self._fig.x, self._fig.y, float(x), float(y),
                                    self._pencolor, self._width])
            if self._fill_path is not None:
                self._fill_path.append((float(x), float(y)))
        self._fig.x, self._fig.y = float(x), float(y)

    def forward(self, d):
        r = math.radians(self._fig.heading)
        self._setpos(self._fig.x + d * math.cos(r), self._fig.y + d * math.sin(r))

    fd = forward

    def backward(self, d):
        self.forward(-d)

    bk = back = backward

    def right(self, a):
        self._fig.heading = (self._fig.heading - a) % 360

    rt = right

    def left(self, a):
        self._fig.heading = (self._fig.heading + a) % 360

    lt = left

    def goto(self, x, y=None):
        if y is None:
            x, y = x
        self._setpos(x, y)

    setpos = setposition = goto

    def setx(self, x):
        self._setpos(x, self._fig.y)

    def sety(self, y):
        self._setpos(self._fig.x, y)

    def setheading(self, a):
        self._fig.heading = a % 360

    seth = setheading

    def home(self):
        self._setpos(0, 0)
        self._fig.heading = 0

    def position(self):
        return self._pos()

    pos = position

    def xcor(self):
        return self._fig.x

    xpos = xcor

    def ycor(self):
        return self._fig.y

    ypos = ycor

    def heading_(self):
        return self._fig.heading

    def towards(self, x, y=None):
        if y is None:
            x, y = x
        return math.degrees(math.atan2(y - self._fig.y, x - self._fig.x)) % 360

    def distance(self, x, y=None):
        if y is None:
            x, y = x
        return math.hypot(x - self._fig.x, y - self._fig.y)

    # ---------- 画笔 ----------
    def penup(self):
        self._pendown = False

    pu = up = penup

    def pendown(self):
        self._pendown = True

    pd = down = pendown

    def isdown(self):
        return self._pendown

    def pensize(self, w=None):
        if w is None:
            return self._width
        self._width = max(1, int(round(w)))

    width = pensize

    def pencolor(self, *args):
        if not args:
            return self._pencolor
        self._pencolor = norm_color(args[0] if len(args) == 1 else args, self._fig.colormode)
        return self._pencolor

    def fillcolor(self, *args):
        if not args:
            return self._fillcolor
        self._fillcolor = norm_color(args[0] if len(args) == 1 else args, self._fig.colormode)
        return self._fillcolor

    def color(self, *args):
        if not args:
            return (self._pencolor, self._fillcolor)
        if len(args) >= 2:
            self.pencolor(args[0])
            self.fillcolor(args[1])
        else:
            c = args[0]
            self.pencolor(c)
            self.fillcolor(c)

    def begin_fill(self):
        self._fill_path = [(self._fig.x, self._fig.y)]

    def end_fill(self):
        if self._fill_path:
            self._fig.polys.append([self._fill_path, self._fillcolor])
        self._fill_path = None

    def filling(self):
        return self._fill_path is not None

    def circle(self, radius, extent=None, steps=None):
        if radius == 0:
            return
        if extent is None:
            extent = 360.0
        sign = 1.0 if radius > 0 else -1.0
        r = abs(float(radius))
        # 圆心在朝向的左侧（radius>0）或右侧（radius<0）
        cx = self._fig.x + r * math.cos(math.radians(self._fig.heading + sign * 90))
        cy = self._fig.y + r * math.sin(math.radians(self._fig.heading + sign * 90))
        a0 = math.atan2(self._fig.y - cy, self._fig.x - cx)
        sweep = math.radians(abs(extent))
        n = int(steps) if steps else max(3, int(math.ceil(abs(extent) / 10.0)) * 2)
        for i in range(1, n + 1):
            a = a0 + sign * sweep * i / n
            nx, ny = cx + r * math.cos(a), cy + r * math.sin(a)
            self._setpos(nx, ny)
        self._fig.heading = (self._fig.heading + sign * abs(extent)) % 360

    def dot(self, size=None, *color):
        r = (size if size is not None else max(self._width + 4, 5)) / 2.0
        c = norm_color(color[0] if color else self._pencolor, self._fig.colormode)
        self._fig.dots.append([self._fig.x, self._fig.y, r, c])

    # ---------- 海龟外观 ----------
    def hideturtle(self):
        self._visible = False
        self._fig.visible = False

    ht = hideturtle

    def showturtle(self):
        self._visible = True
        self._fig.visible = True

    st = showturtle

    def isvisible(self):
        return self._visible

    def shape(self, s=None):
        if s is None:
            return self._shape
        self._shape = s

    def shapesize(self, *a, **k):
        return None

    turtlesize = shapesize

    def stamp(self):
        self._fig.stamps.append([self._fig.x, self._fig.y, self._fig.heading, self._shape])
        return len(self._fig.stamps)

    def clearstamp(self, *a):
        return None

    def write(self, arg, move=False, align='left', font=('Arial', 8, 'normal')):
        self._fig.texts.append([self._fig.x, self._fig.y, str(arg), self._pencolor])

    # ---------- 其他（不影响图形，全部空操作）----------
    def speed(self, *a):
        return 0

    def tracer(self, *a):
        return None

    def update(self):
        return None

    def delay(self, *a):
        return None

    def done(self):
        return None

    mainloop = done

    def exitonclick(self):
        return None

    def bye(self):
        return None

    def clear(self):
        return None

    def reset(self):
        return None

    def getscreen(self):
        return Screen(self._fig)

    def getcanvas(self):
        return NullCanvas()

    def begin_poly(self, *a):
        return None

    def end_poly(self, *a):
        return None

    def get_poly(self):
        return ()

    def onscreenclick(self, *a):
        return None


class Screen:
    def __init__(self, fig):
        self._fig = fig

    def bgcolor(self, *args):
        if args:
            self._fig.bg = norm_color(args[0] if len(args) == 1 else args, self._fig.colormode)
        return self._fig.bg

    def title(self, *a):
        return None

    def setup(self, *a, **k):
        return None

    def screensize(self, *a, **k):
        return None

    def colormode(self, m=None):
        if m is not None:
            self._fig.colormode = float(m)
        return self._fig.colormode

    def tracer(self, *a):
        return None

    def update(self):
        return None

    def delay(self, *a):
        return None

    def ontimer(self, *a):
        return None

    def listen(self, *a):
        return None

    def onkey(self, *a):
        return None

    def onclick(self, *a):
        return None

    onscreenclick = onclick

    def bye(self):
        return None

    def exitonclick(self):
        return None

    def mainloop(self):
        return None

    def done(self):
        return None

    def getcanvas(self):
        return NullCanvas()


def build_module(fig):
    """构造伪 turtle 模块并注册到 sys.modules"""
    t = Turtle(fig)
    scr = Screen(fig)

    def _bind(fn):
        return getattr(t, fn)

    pairs = {
        'forward': t.forward, 'fd': t.fd,
        'backward': t.backward, 'bk': t.bk, 'back': t.back,
        'right': t.right, 'rt': t.rt, 'left': t.left, 'lt': t.lt,
        'goto': t.goto, 'setpos': t.setpos, 'setposition': t.setposition,
        'setx': t.setx, 'sety': t.sety,
        'setheading': t.setheading, 'seth': t.seth, 'home': t.home,
        'position': t.position, 'pos': t.pos,
        'xcor': t.xcor, 'xpos': t.xpos, 'ycor': t.ycor, 'ypos': t.ypos,
        'heading': t.heading_, 'towards': t.towards, 'distance': t.distance,
        'penup': t.penup, 'pu': t.pu, 'up': t.up,
        'pendown': t.pendown, 'pd': t.pd, 'down': t.down,
        'isdown': t.isdown, 'pensize': t.pensize, 'width': t.width,
        'pencolor': t.pencolor, 'fillcolor': t.fillcolor, 'color': t.color,
        'begin_fill': t.begin_fill, 'end_fill': t.end_fill, 'filling': t.filling,
        'circle': t.circle, 'dot': t.dot,
        'hideturtle': t.hideturtle, 'ht': t.ht,
        'showturtle': t.showturtle, 'st': t.st,
        'isvisible': t.isvisible, 'shape': t.shape,
        'shapesize': t.shapesize, 'turtlesize': t.turtlesize,
        'stamp': t.stamp, 'clearstamp': t.clearstamp, 'write': t.write,
        'speed': t.speed, 'tracer': t.tracer, 'update': t.update,
        'delay': t.delay, 'done': t.done, 'mainloop': t.mainloop,
        'exitonclick': t.exitonclick, 'bye': t.bye,
        'clear': t.clear, 'reset': t.reset,
        'getscreen': t.getscreen, 'getcanvas': t.getcanvas,
        'ontimer': scr.ontimer, 'listen': scr.listen,
        'onkey': scr.onkey, 'onclick': scr.onclick,
        'onscreenclick': scr.onscreenclick,
        'bgcolor': scr.bgcolor, 'title': scr.title,
        'setup': scr.setup, 'screensize': scr.screensize,
        'colormode': scr.colormode,
        'Turtle': lambda: Turtle(fig), 'Screen': lambda: Screen(fig),
    }
    mod = types.ModuleType('turtle')
    for k, v in pairs.items():
        setattr(mod, k, v)
    mod.Turtle = type('TurtleFactory', (), {'__new__': lambda cls: Turtle(fig)})
    mod.Screen = type('ScreenFactory', (), {'__new__': lambda cls: Screen(fig)})
    mod.__all__ = [k for k in pairs if not k.startswith('_')]
    sys.modules['turtle'] = mod
    sys.modules['turtle.Screen'] = mod.Screen
    return mod


# ==================== 图形比对 ====================

def _dist(p, q):
    return math.hypot(p[0] - q[0], p[1] - q[1])


def _try_join(a, b, tol):
    p = [(a[0], a[1]), (a[2], a[3])]
    q = [(b[0], b[1]), (b[2], b[3])]
    for i in range(2):
        for j in range(2):
            if _dist(p[i], q[j]) > tol:
                continue
            pa, qb = p[1 - i], q[1 - j]
            v1 = (pa[0] - p[i][0], pa[1] - p[i][1])
            v2 = (qb[0] - p[i][0], qb[1] - p[i][1])
            l1, l2 = math.hypot(*v1), math.hypot(*v2)
            if l1 < EPS or l2 < EPS:
                continue
            cross = v1[0] * v2[1] - v1[1] * v2[0]
            if abs(cross) / (l1 * l2) > 1e-6:
                continue
            if v1[0] * v2[0] + v1[1] * v2[1] < 0:
                continue
            return [p[i][0], p[i][1], qb[0], qb[1], a[4], a[5]]
    return None


def merge_segs(segs, tol):
    out = [[float(s[0]), float(s[1]), float(s[2]), float(s[3]), s[4], float(s[5])] for s in segs]
    changed = True
    while changed:
        changed = False
        for i in range(len(out)):
            for j in range(i + 1, len(out)):
                if out[i][4] != out[j][4] or abs(out[i][5] - out[j][5]) > 1e-9:
                    continue
                m = _try_join(out[i], out[j], tol)
                if m:
                    out[i] = m
                    out.pop(j)
                    changed = True
                    break
            if changed:
                break
    return out


def _seg_dist(a, b):
    a0, a1 = (a[0], a[1]), (a[2], a[3])
    b0, b1 = (b[0], b[1]), (b[2], b[3])
    d1 = max(_dist(a0, b0), _dist(a1, b1))
    d2 = max(_dist(a0, b1), _dist(a1, b0))
    return min(d1, d2)


def match_segs(user, ans, tol):
    """双向匹配，返回 (多余的用户线段, 缺失的标准线段)"""
    used = [False] * len(ans)
    extra = []
    for s in user:
        best, bd = -1, tol
        for k, t in enumerate(ans):
            if used[k] or s[4] != t[4] or abs(s[5] - t[5]) > 1e-9:
                continue
            d = _seg_dist(s, t)
            if d <= bd:
                bd, best = d, k
        if best < 0:
            extra.append(s)
        else:
            used[best] = True
    missing = [t for k, t in enumerate(ans) if not used[k]]
    return extra, missing


def fmt_seg(s):
    return '线段(%.1f,%.1f)->(%.1f,%.1f) 颜色 %s 粗细 %g' % (s[0], s[1], s[2], s[3], s[4], s[5])


def _bbox(segs):
    xs, ys = [], []
    for s in segs:
        xs.extend([s[0], s[2]])
        ys.extend([s[1], s[3]])
    if not xs:
        return 0.0, 0.0
    return min(xs), max(ys)


def shift_figure(fig, dx, dy):
    for s in fig.get('lines', []):
        s[0] += dx; s[2] += dx
        s[1] += dy; s[3] += dy
    for p in fig.get('polys', []):
        p[0] = [[x + dx, y + dy] for x, y in p[0]]
    for d in fig.get('dots', []):
        d[0] += dx; d[1] += dy
    for t in fig.get('texts', []):
        t[0] += dx; t[1] += dy
    for st in fig.get('stamps', []):
        st[0] += dx; st[1] += dy
    fig['pos'] = [fig['pos'][0] + dx, fig['pos'][1] + dy]


def compare(user, ans, tol=0.5):
    errs = []
    # 平移归一化：图形包围盒左上角对齐（turtle 题关注形状，不要求绝对落笔位置）
    ux, uy = _bbox(user.get('lines', []))
    ax, ay = _bbox(ans.get('lines', []))
    if user.get('lines'):
        shift_figure(user, ax - ux, ay - uy)

    if ans.get('bg', '#ffffff') != user.get('bg', '#ffffff'):
        errs.append('背景色不一致：标准为 %s，你的为 %s' % (ans.get('bg'), user.get('bg')))
    # 仅当标准答案结束时隐藏了画笔，才要求学生也隐藏（题面明确要求的才强制）
    if not ans.get('visible', True) and user.get('visible', True):
        errs.append('题目要求最后隐藏画笔，请调用 hideturtle()')

    u = merge_segs(user.get('lines', []), tol)
    a = merge_segs(ans.get('lines', []), tol)
    extra, missing = match_segs(u, a, tol)
    if extra:
        errs.append('多画了 %d 条线段，例如 %s' % (len(extra), fmt_seg(extra[0])))
    if missing:
        errs.append('少画了 %d 条线段，例如 %s' % (len(missing), fmt_seg(missing[0])))

    # 填充区域
    up, ap = user.get('polys', []), ans.get('polys', [])
    if len(up) != len(ap):
        errs.append('填充图形数量不一致：标准 %d 个，你的 %d 个' % (len(ap), len(up)))
    else:
        for k in range(len(ap)):
            if up[k][1] != ap[k][1]:
                errs.append('第 %d 个填充区域颜色不一致：标准 %s，你的 %s' % (k + 1, ap[k][1], up[k][1]))
            if len(up[k][0]) != len(ap[k][0]):
                errs.append('第 %d 个填充区域轮廓点数不一致' % (k + 1))

    # 圆点
    if len(user.get('dots', [])) != len(ans.get('dots', [])):
        errs.append('圆点数量不一致：标准 %d 个，你的 %d 个' % (len(ans.get('dots', [])), len(user.get('dots', []))))
    else:
        for d in ans.get('dots', []):
            hit = any(abs(d[2] - e[2]) <= tol and _dist((d[0], d[1]), (e[0], e[1])) <= tol and d[3] == e[3]
                      for e in user['dots'])
            if not hit:
                errs.append('缺少圆点 (%.1f,%.1f) 半径 %g 颜色 %s' % (d[0], d[1], d[2], d[3]))

    # 文字
    if len(user.get('texts', [])) != len(ans.get('texts', [])):
        errs.append('文字数量不一致：标准 %d 个，你的 %d 个' % (len(ans.get('texts', [])), len(user.get('texts', []))))
    else:
        for t in ans.get('texts', []):
            hit = any(t[2] == e[2] and _dist((t[0], t[1]), (e[0], e[1])) <= tol for e in user['texts'])
            if not hit:
                errs.append('文字“%s”缺失或位置不正确' % t[2])

    # 印章
    if len(user.get('stamps', [])) != len(ans.get('stamps', [])):
        errs.append('印章数量不一致')
    return errs


def run_mode(src_path):
    fig = Figure()
    build_module(fig)
    out = sys.stdout
    sys.stdout = sys.stderr  # 用户 print 走 stderr，不污染结果
    err = None
    try:
        with open(src_path, 'r', encoding='utf-8', errors='replace') as f:
            src = f.read()
        g = {'__name__': '__main__', '__file__': src_path, '__builtins__': __builtins__}
        exec(compile(src, src_path, 'exec'), g)
    except SystemExit:
        pass
    except BaseException:
        err = traceback.format_exc()
    finally:
        sys.stdout = out
    data = fig.dump()
    if err:
        data['error'] = err
    sys.stdout.write(json.dumps(data, ensure_ascii=False))
    sys.stdout.flush()
    if err:
        sys.stderr.write(err)
        return 3
    return 0


def check_mode(answer_file, user_file=None, tol=None):
    try:
        raw = open(user_file, 'r', encoding='utf-8', errors='replace').read() if user_file else sys.stdin.read()
        user = json.loads(raw or '{}')
    except Exception as e:
        print('无法读取选手输出：%s' % e)
        return 1
    if user.get('error'):
        print('你的程序运行时出错：\n%s' % user['error'].strip().splitlines()[-1])
        return 1
    if not os.path.exists(answer_file):
        print('题目缺少标准答案 answer.py（请联系管理员）')
        return 1
    fig = Figure()
    build_module(fig)
    try:
        with open(answer_file, 'r', encoding='utf-8') as f:
            src = f.read()
        exec(compile(src, answer_file, 'exec'), {'__name__': '__main__'})
    except BaseException:
        print('标准答案 answer.py 执行失败：\n%s' % traceback.format_exc(limit=2))
        return 1
    errs = compare(user, fig.dump(), tol or 0.5)
    if errs:
        print('图形与标准答案不一致：\n- ' + '\n- '.join(errs))
        return 1
    print('ok')
    return 0


def main():
    args = sys.argv[1:]
    if not args:
        print('usage: turtle_engine.py run <src.py> | check <answer.py> [tol]')
        return 2
    mode = args[0]
    if mode == 'run':
        return run_mode(args[1])
    if mode == 'check':
        tol = float(args[3]) if len(args) > 3 else None
        return check_mode(args[1] if len(args) > 1 else 'answer.py',
                          args[2] if len(args) > 2 else None, tol)
    print('unknown mode: %s' % mode)
    return 2


if __name__ == '__main__':
    sys.exit(main())
