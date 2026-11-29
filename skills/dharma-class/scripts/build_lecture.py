#!/usr/bin/env python3
"""把一节课的讲稿数据生成为：HTML 讲稿 + 写入 Keynote 备注的脚本。

用法：
  python3 build_lecture.py data.json 输出目录            # 生成文件
  python3 build_lecture.py data.json 输出目录 --write    # 生成后直接写入当前打开的 Keynote（先备份，不弹窗）

data.json 结构见 references/lecture-notes.md 的「数据格式」。
"""
import html, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, '..', 'assets')
CHIP = {'aha': 'AHA', 'lol': '笑点', 'ask': '提问', 'stop': '停', 'hook': '钩子', 'note': '注意'}
NOTE_CLASS = {'★': 'n-aha', '😄': 'n-lol', '❓': 'n-ask', '⏸': 'n-stop', '🪝': 'n-hook', '⚠': 'n-note'}


def mark(s):
    return re.sub(r'\{(aha|lol|ask|stop|hook|note)\|(.*?)\}',
                  lambda m: f'<span class="mk {m[1]}"><span class="chip {m[1]}">{CHIP[m[1]]}</span>{m[2]}</span>', s)


def note_class(line):
    return next((v for k, v in NOTE_CLASS.items() if line.startswith(k)), 'n-plain')


def build_html(d):
    m, pages = d['meta'], d['pages']
    style = open(os.path.join(ASSETS, 'lecture.css'), encoding='utf8').read()
    fonts, css = style.split('<!--CSS-->')
    total = sum(p['dur'] for p in pages)
    kind = lambda p: {'peak': 'peak', 'story': 'story'}.get(p.get('cls'), 'base')
    tl = ''.join(f'<a class="tl-seg k-{kind(p)}" href="#p{p["n"]}" style="flex:{p["dur"]}" '
                 f'title="PPT{p["n"]} {html.escape(p["title"])}"><span>{p["n"]}</span></a>' for p in pages)
    secs = []
    for p in pages:
        sl = ''.join(f'<li>{html.escape(x)}</li>' for x in p['screen'])
        tk = ''.join(f'<p>{mark(x)}</p>' for x in p['talk'])
        nt = ''.join(f'<li class="{note_class(x)}">{html.escape(x)}</li>' for x in p['notes'])
        secs.append(f'''<section class="page{' is-peak' if p.get('cls') == 'peak' else ''}" id="p{p["n"]}">
  <header class="ph"><div class="pnum">PPT<b>{p["n"]}</b></div>
    <div class="ptitle"><h2>{html.escape(p["title"])}</h2>
      <div class="pmeta"><span class="kind">{p["kind"]}</span><span>{p["t"]}</span><span>约 {p["dur"]} 分钟</span></div></div></header>
  <div class="slide"><div class="slabel">屏上文字</div><ul>{sl}</ul></div>
  <div class="cols"><div class="talk"><div class="clabel">讲法</div>{tk}</div>
    <aside class="notes"><div class="clabel">备注 · 课上瞄这里</div><ul>{nt}</ul></aside></div>
</section>''')
    brief = ''.join(f'<dt>{a}</dt><dd>{html.escape(b)}</dd>' for a, b in m['brief'])
    return f'''<title>{m["course"]} 讲稿</title>
{fonts.strip()}
<style>
{css.strip()}
</style>
<div class="wrap">
  <div class="top"><div class="eyebrow">{m["eyebrow"]}</div><h1>{m["h1"]}</h1><div class="sub">{m["sub"]}</div></div>
  <div class="brief"><h3>总提醒</h3><dl>{brief}</dl>
    <div class="legend"><span class="chip aha">AHA</span>讲慢 <span class="chip lol">笑点</span> <span class="chip ask">提问</span> <span class="chip stop">停</span> <span class="chip hook">钩子</span> <span class="chip note">注意</span></div></div>
  <div><nav class="timeline" aria-label="全课时间线">{tl}</nav>
    <div class="tl-cap"><span>00′</span><span>橙色＝峰值与结尾　黄色＝故事页</span><span>{total}′</span></div></div>
{chr(10).join(secs)}
<div class="end">讲稿中的公案、引文均注明出处；「你的原话」「你自己讲」处由老师现场展开。</div>
</div>
'''


def build_js(d, out_dir, silent=False):
    js = open(os.path.join(ASSETS, 'keynote_notes_template.js'), encoding='utf8').read()
    data = [{'n': p['n'], 'title': p['title'], 'lines': p['notes']} for p in d['pages']]
    js = js.replace('__DATA__', json.dumps(data, ensure_ascii=False, indent=1)).replace('__COURSE__', d['meta']['course'])
    if silent:  # 不弹窗，直接写入
        js = js.replace('__RUNTIME_DIR__', out_dir)
        js = js.replace('function say(msg, buttons) {', "var LOG=[];function say(msg, buttons) { LOG.push(msg); return '开始写入';", 1)
        js += "\nLOG.join('\\n----\\n');"
    return js


def main():
    data_path, out_dir = sys.argv[1], os.path.expanduser(sys.argv[2])
    d = json.load(open(data_path, encoding='utf8'))
    os.makedirs(out_dir, exist_ok=True)
    course = d['meta']['course']
    open(os.path.join(out_dir, f'{course}_讲稿.html'), 'w', encoding='utf8').write(build_html(d))
    open(os.path.join(out_dir, '写入Keynote备注.js'), 'w', encoding='utf8').write(build_js(d, out_dir))
    cmd = os.path.join(out_dir, '写入Keynote备注.command')
    open(cmd, 'w', encoding='utf8').write(f'''#!/bin/bash
# 双击运行：把《{course}》讲课备注写入当前打开的 Keynote 文稿
cd "$(dirname "$0")"
DIR="$(pwd)"
TMP="$(mktemp -t notes).js"
sed "s|__RUNTIME_DIR__|$DIR|" "写入Keynote备注.js" > "$TMP"
osascript -l JavaScript "$TMP"
STATUS=$?
rm -f "$TMP"
if [ $STATUS -ne 0 ]; then
  echo ""
  echo "没有完成。若提示「不允许发送 Apple 事件」，请到 系统设置 → 隐私与安全性 → 自动化，允许「终端」控制 Keynote，然后再双击一次。"
fi
echo ""
read -n 1 -s -r -p "按任意键关闭此窗口"
''')
    os.chmod(cmd, 0o755)
    print('已生成：', out_dir)
    if '--write' in sys.argv:
        tmp = os.path.join(out_dir, '.run_notes.js')
        open(tmp, 'w', encoding='utf8').write(build_js(d, out_dir, silent=True))
        r = subprocess.run(['osascript', '-l', 'JavaScript', tmp], capture_output=True, text=True)
        os.remove(tmp)
        print(r.stdout or r.stderr)


if __name__ == '__main__':
    main()
