import { readFileSync, writeFileSync, mkdtempSync, existsSync, rmSync } from 'fs';
import { tmpdir } from 'os';
import path from 'path';
import { spawnSync } from 'child_process';
import {
    Context, Handler, PERM, ProblemModel, Types, ValidationError, post,
} from 'hydrooj';
import { langs } from 'hydrooj/src/model/setting';

export const name = 'turtle';

/**
 * 一体化 Turtle addon：判题语言 + 题目快速创建 + 运行预览
 *
 * 1) 注册判题语言 py.py3turtle（伪 turtle，图元 JSON 比对）
 * 2) /turtle/create 建题页，自动写入 4 个测试数据
 * 3) /turtle/play 运行预览页：turtle 渲染 SVG；pygame / tkinter 截图显示
 */

const COMPILE = '/usr/bin/python3 -c "import py_compile; py_compile.compile(\'/w/foo.py\', \'/w/foo\', doraise=True)"';

const TURTLE_LANG = {
    key: 'py.py3turtle',
    display: 'Python 3 · Turtle',
    highlight: 'python',
    monaco: 'python',
    compile: COMPILE,
    execute: '/usr/bin/python3 turtle_engine.py run foo.py',
    code_file: 'foo.py',
    target: 'foo.py',
    time_limit_rate: 1,
    memory_limit_rate: 1,
    process_limit: 32,
    hidden: false,
    disabled: false,
    isBinary: false,
    remote: false,
    validAs: {},
} as any;

const ENGINE = readFileSync(path.resolve(__dirname, 'assets', 'turtle_engine.py'), 'utf8');

const DEFAULT_CONTENT = `## 题目描述

用 turtle 画出题目要求的图形。

## 输入

无

## 输出

无（判题程序直接比较你画出的图形）

## 提示

- 语言请选择「Python 3 · Turtle」
- 代码开头请写 \`from turtle import *\`
`;

const PYCODE_LIMIT = 20000;

function buildChecker(tol: number) {
    return [
        'import runpy',
        'import sys',
        '',
        '# Hydro hustoj checker 约定：argv[1]=input, argv[2]=answer, argv[3]=选手输出',
        '# 这里改成转交给 turtle_engine 的 check 模式（第 4 个参数是坐标容差）',
        `sys.argv = ['turtle_engine.py', 'check', 'answer.py', 'usrout', '${tol}']`,
        "runpy.run_path('turtle_engine.py', run_name='__main__')",
        '',
    ].join('\n');
}

function buildConfig(time: number, memory: number) {
    return [
        'type: default',
        `time: ${time}ms`,
        `memory: ${memory}m`,
        'checker_type: hustoj',
        'detail: full',
        'checker: checker_turtle.py.py3',
        'user_extra_files:',
        '  - turtle_engine.py',
        'judge_extra_files:',
        '  - answer.py',
        '  - turtle_engine.py',
        'subtasks:',
        '  - score: 100',
        '    id: 1',
        '    type: sum',
        '    cases:',
        '      - input: /dev/null',
        '        output: /dev/null',
        'langs:',
        '  - py.py3turtle',
        '',
    ].join('\n');
}

// ==================== 运行预览 ====================

const HTML_ESC: Record<string, string> = {
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
};

function esc(s: any): string {
    return String(s).replace(/[&<>"']/g, (c) => HTML_ESC[c] || c);
}

/** 把 turtle 引擎输出的图元 JSON 渲染为 SVG（turtle 的 y 轴向上，需要翻转） */
function buildSvg(fig: any): string {
    const lines: any[] = fig.lines || [];
    const polys: any[] = fig.polys || [];
    const dots: any[] = fig.dots || [];
    const texts: any[] = fig.texts || [];
    const xs: number[] = [0];
    const ys: number[] = [0];
    for (const s of lines) { xs.push(s[0], s[2]); ys.push(s[1], s[3]); }
    for (const p of polys) for (const pt of (p[0] || [])) { xs.push(pt[0]); ys.push(pt[1]); }
    for (const d of dots) { xs.push(d[0] - d[2], d[0] + d[2]); ys.push(d[1] - d[2], d[1] + d[2]); }
    for (const t of texts) { xs.push(t[0]); ys.push(t[1]); }
    const pad = 30;
    const minX = Math.min(...xs) - pad;
    const maxX = Math.max(...xs) + pad;
    const minY = Math.min(...ys) - pad;
    const maxY = Math.max(...ys) + pad;
    const w = Math.max(1, maxX - minX);
    const h = Math.max(1, maxY - minY);
    const bg = fig.bg || '#ffffff';
    const out: string[] = [];
    out.push(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="${minX} ${-maxY} ${w} ${h}" preserveAspectRatio="xMidYMid meet" style="width:100%;height:auto;display:block">`);
    out.push(`<rect x="${minX}" y="${-maxY}" width="${w}" height="${h}" fill="${esc(bg)}"/>`);
    for (const p of polys) {
        const pts = (p[0] || []).map((pt: any) => `${pt[0]},${-pt[1]}`).join(' ');
        if (pts) out.push(`<polygon points="${pts}" fill="${esc(p[1])}" stroke="${esc(p[1])}" stroke-width="1"/>`);
    }
    for (const s of lines) {
        out.push(`<line x1="${s[0]}" y1="${-s[1]}" x2="${s[2]}" y2="${-s[3]}" stroke="${esc(s[4])}" stroke-width="${s[5]}" stroke-linecap="round"/>`);
    }
    for (const d of dots) {
        out.push(`<circle cx="${d[0]}" cy="${-d[1]}" r="${d[2]}" fill="${esc(d[3])}"/>`);
    }
    for (const t of texts) {
        out.push(`<text x="${t[0]}" y="${-t[1]}" fill="${esc(t[3])}" font-size="14" font-family="sans-serif">${esc(t[2])}</text>`);
    }
    out.push('</svg>');
    return out.join('');
}

function dataUrlPng(file: string) {
    return `data:image/png;base64,${readFileSync(file).toString('base64')}`;
}

function runProcess(cmd: string, args: string[], cwd: string, timeout: number, extraEnv: NodeJS.ProcessEnv = {}) {
    const r = spawnSync(cmd, args, {
        cwd,
        timeout,
        encoding: 'utf8',
        maxBuffer: 16 * 1024 * 1024,
        env: { ...process.env, ...extraEnv },
    });
    let stderr = r.stderr || '';
    if (r.error) stderr += `${stderr ? '\n' : ''}${r.error.message}`;
    return { stderr, stdout: r.stdout || '' };
}

type PlayResult = { resultHtml: string; stderr: string; ok: boolean };

function playTurtle(code: string, dir: string): PlayResult {
    writeFileSync(path.join(dir, 'foo.py'), code);
    const engine = path.resolve(__dirname, 'assets', 'turtle_engine.py');
    const r = runProcess('/usr/bin/python3', [engine, 'run', 'foo.py'], dir, 5000);
    if (!r.stdout.trim()) {
        return { resultHtml: '', stderr: r.stderr || '程序没有产生图形输出', ok: false };
    }
    try {
        const fig = JSON.parse(r.stdout.trim());
        const html = `<div class="tp-canvas">${buildSvg(fig)}</div>`;
        return { resultHtml: html, stderr: (fig.error || r.stderr || '').toString(), ok: !fig.error };
    } catch (e) {
        return { resultHtml: '', stderr: `${r.stderr}\n输出解析失败：${(e as Error).message}`, ok: false };
    }
}

function playPygame(code: string, dir: string): PlayResult {
    const name = `pygame_${Date.now()}_${Math.random().toString(36).slice(2, 8)}.py`;
    writeFileSync(path.join(dir, name), code);
    const out = path.join(dir, 'out.png');
    const wrapper = path.resolve(__dirname, 'assets', 'pygame_capture.py');
    const r = runProcess('/usr/bin/python3', [wrapper, name, 'out.png'], dir, 6000, {
        SDL_VIDEODRIVER: 'dummy', SDL_AUDIODRIVER: 'dummy',
    });
    spawnSync('pkill', ['-f', name]);
    if (existsSync(out)) {
        return { resultHtml: `<img class="tp-img" src="${dataUrlPng(out)}" alt="pygame 运行结果">`, stderr: r.stderr, ok: true };
    }
    return { resultHtml: '', stderr: r.stderr || '未捕获到画面（程序可能未创建窗口或运行出错）', ok: false };
}

function playTkinter(code: string, dir: string): PlayResult {
    const name = `tk_${Date.now()}_${Math.random().toString(36).slice(2, 8)}.py`;
    writeFileSync(path.join(dir, name), code);
    const out = path.join(dir, 'out.png');
    const wrapper = path.resolve(__dirname, 'assets', 'tk_capture.py');
    // 在虚拟屏里跑程序，等 2 秒后截图；包装器会让窗口在两种情况下都保持可见
    const inner = `/usr/bin/python3 "${wrapper}" ${name} & P=$!; sleep 2; /usr/bin/scrot -o out.png >/dev/null 2>&1; kill $P 2>/dev/null; wait $P 2>/dev/null; true`;
    const r = runProcess('xvfb-run', ['-a', '-s', '-screen 0 900x700x24', 'bash', '-c', inner], dir, 9000);
    spawnSync('pkill', ['-f', name]);
    if (existsSync(out)) {
        spawnSync('/usr/bin/python3', [path.resolve(__dirname, 'assets', 'crop_shot.py'), 'out.png'], { cwd: dir, timeout: 3000 });
        return { resultHtml: `<img class="tp-img" src="${dataUrlPng(out)}" alt="tkinter 运行结果">`, stderr: r.stderr, ok: true };
    }
    return { resultHtml: '', stderr: r.stderr || '未捕获到窗口（请确认程序创建了 Tk 窗口）', ok: false };
}

function playCode(lang: string, code: string): PlayResult {
    const dir = mkdtempSync(path.join(tmpdir(), 'hydro-play-'));
    try {
        if (lang === 'pygame') return playPygame(code, dir);
        if (lang === 'tkinter') return playTkinter(code, dir);
        return playTurtle(code, dir);
    } finally {
        try { rmSync(dir, { recursive: true, force: true }); } catch (e) { /* ignore */ }
    }
}

class TurtlePlayHandler extends Handler {
    async get() {
        this.response.template = 'turtle_play.html';
        this.response.body = {
            page_name: 'turtle_play',
            lang: 'turtle', code: '',
            resultHtml: '', stderr: '', error: '', ok: false,
        };
    }

    @post('lang', Types.String)
    @post('code', Types.String)
    async post(domainId: string, lang: string, code: string) {
        const form: any = {
            page_name: 'turtle_play',
            lang: ['turtle', 'pygame', 'tkinter'].includes(lang) ? lang : 'turtle',
            code,
            resultHtml: '', stderr: '', error: '', ok: false,
        };
        try {
            if (!String(code).trim()) throw new ValidationError('code', null, '请先写点代码');
            if (String(code).length > PYCODE_LIMIT) throw new ValidationError('code', null, `代码太长了（上限 ${PYCODE_LIMIT} 字符）`);
            const r = playCode(form.lang, String(code));
            form.resultHtml = r.resultHtml;
            form.stderr = r.stderr;
            form.ok = r.ok;
        } catch (e) {
            form.error = e.message || String(e);
        }
        this.response.template = 'turtle_play.html';
        this.response.body = form;
    }
}

class TurtleCreateHandler extends Handler {
    async get() {
        this.response.template = 'turtle_create.html';
        this.response.body = {
            page_name: 'turtle_create',
            title: '',
            pid: '',
            content: '',
            answer: '',
            time: 5000,
            memory: 512,
            hidden: false,
            error: '',
        };
    }

    @post('title', Types.Title)
    @post('content', Types.Content, true)
    @post('answer', Types.Content)
    @post('pid', Types.ProblemId, true)
    @post('time', Types.PositiveInt, true)
    @post('memory', Types.PositiveInt, true)
    @post('hidden', Types.Boolean)
    async post(
        domainId: string, title: string, content: string, answer: string,
        pid: string | number = '', time = 5000, memory = 512, hidden = false,
    ) {
        const form = { page_name: 'turtle_create', title, content, answer, pid: String(pid || ''), time, memory, hidden, error: '' };
        try {
            if (!String(answer).trim()) throw new ValidationError('answer', null, '标准答案不能为空');
            if (!/turtle/i.test(String(answer))) {
                throw new ValidationError('answer', null, '标准答案里没有用到 turtle，请确认代码开头有 from turtle import *');
            }
            const t = Math.min(60000, Math.max(1000, Number(time) || 5000));
            const m = Math.min(2048, Math.max(64, Number(memory) || 512));
            const p = String(pid || '').trim();
            if (p && await ProblemModel.get(this.domain._id, p)) throw new ValidationError('pid', null, `pid ${p} 已被占用`);

            const docId = await ProblemModel.add(
                this.domain._id, p, title, String(content || '').trim() || DEFAULT_CONTENT,
                this.user._id, ['turtle'], { hidden },
            );
            const operator = this.user._id;
            // 注意：addTestdata 的字符串参数会被当成「本地文件路径」，必须传 Buffer 才是内容
            await ProblemModel.addTestdata(this.domain._id, docId, 'turtle_engine.py', Buffer.from(ENGINE, 'utf8'), operator);
            await ProblemModel.addTestdata(this.domain._id, docId, 'answer.py', Buffer.from(String(answer), 'utf8'), operator);
            await ProblemModel.addTestdata(this.domain._id, docId, 'checker_turtle.py.py3', Buffer.from(buildChecker(0.5), 'utf8'), operator);
            await ProblemModel.addTestdata(this.domain._id, docId, 'config.yaml', Buffer.from(buildConfig(t, m), 'utf8'), operator);

            this.response.redirect = this.url('problem_detail', { pid: p || docId });
            return;
        } catch (e) {
            form.error = e.message || String(e);
            this.response.template = 'turtle_create.html';
            this.response.body = form;
        }
    }
}

export function apply(ctx: Context) {
    langs['py.py3turtle'] = TURTLE_LANG;
    ctx.Route('turtle_create', '/turtle/create', TurtleCreateHandler, PERM.PERM_CREATE_PROBLEM);
    ctx.Route('turtle_play', '/turtle/play', TurtlePlayHandler, PERM.PERM_CREATE_PROBLEM);
    ctx.injectUI('ControlPanel', 'turtle_create', { icon: 'plus' });
    ctx.injectUI('ControlPanel', 'turtle_play', { icon: 'code' });
    ctx.logger('turtle').info('py.py3turtle registered, /turtle/create & /turtle/play ready');
}
