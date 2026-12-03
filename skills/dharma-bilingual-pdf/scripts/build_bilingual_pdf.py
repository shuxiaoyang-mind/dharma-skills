#!/usr/bin/env python3
"""
藏汉上下对照 PDF 排版与体检脚本（dharma-bilingual-pdf v0.1.1）

用法示例：
  python3 build_bilingual_pdf.py \
    --input 三主要道空性正见开示_藏汉对照.md \
    --output 三主要道空性正见开示_藏汉对照.pdf \
    --title "《三主要道》空性正见开示" \
    --subtitle "藏汉对照"
"""

import argparse
import html
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parent.parent
TEMPLATE_HTML = SKILL_DIR / "assets" / "template.html"
FN_OVERLAY_HTML = SKILL_DIR / "assets" / "fn_overlay.html"


def find_chrome() -> str:
    candidates = [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        "google-chrome",
        "google-chrome-stable",
        "chromium",
        "chromium-browser",
    ]
    for c in candidates:
        p = Path(c)
        if p.is_file() and p.stat().st_mode & 0o111:
            return str(p)
        found = shutil.which(c)
        if found:
            return found
    raise RuntimeError(
        "未找到 Google Chrome 或 Chromium。本 Skill 必须使用 Chrome Headless 渲染，"
        "禁止回退到 WeasyPrint（会导致思源宋体引号与字重异常）。"
    )


def find_font_file(names: list[str]) -> Path | None:
    search_dirs = [
        Path.home() / "Library" / "Fonts",
        Path("/Library/Fonts"),
        Path("/System/Library/Fonts"),
        Path.home() / ".local" / "share" / "fonts",
        Path("/usr/share/fonts"),
    ]
    all_files: dict[str, Path] = {}
    for d in search_dirs:
        if not d.exists():
            continue
        for f in d.rglob("*"):
            if f.is_file():
                all_files.setdefault(f.name.lower(), f)
    for name in names:
        hit = all_files.get(name.lower())
        if hit:
            return hit
    return None


def build_font_faces() -> str:
    rules = []
    shs_specs = [
        (400, ["SOURCEHANSERIFCN-REGULAR.OTF", "SourceHanSerifCN-Regular.otf", "NotoSerifCJKsc-Regular.otf"]),
        (500, ["SOURCEHANSERIFCN-MEDIUM.OTF", "SourceHanSerifCN-Medium.otf", "NotoSerifCJKsc-Medium.otf"]),
        (700, ["SOURCEHANSERIFCN-BOLD.OTF", "SourceHanSerifCN-Bold.otf", "NotoSerifCJKsc-Bold.otf"]),
    ]
    for weight, names in shs_specs:
        fp = find_font_file(names)
        if fp:
            fmt = "opentype" if fp.suffix.lower() == ".otf" else "truetype"
            rules.append(
                f'  @font-face {{\n'
                f'    font-family: "SHS-CN";\n'
                f'    src: url("file://{fp}") format("{fmt}");\n'
                f'    font-weight: {weight};\n'
                f'    font-style: normal;\n'
                f'  }}'
            )

    qomo = find_font_file([
        "Qomolangma-UchenSarchung.ttf",
        "Qomolangma-UchenSarchen.ttf",
        "NotoSerifTibetan-Regular.ttf",
    ])
    if qomo:
        fmt = "opentype" if qomo.suffix.lower() == ".otf" else "truetype"
        rules.append(
            f'  @font-face {{\n'
            f'    font-family: "Qomo-Uchen";\n'
            f'    src: url("file://{qomo}") format("{fmt}");\n'
            f'    font-weight: 400;\n'
            f'    font-style: normal;\n'
            f'  }}'
        )
    else:
        print("⚠️ 警告：未找到珠穆朗玛体（Qomolangma-UchenSarchung.ttf），将回退至系统藏文字体。", file=sys.stderr)

    return "\n".join(rules)


def parse_bilingual_md(md_text: str) -> tuple[str | None, list[tuple[str, str]], dict[str, str]]:
    """
    解析藏汉对照 Markdown：
    - 提取一级标题（如有）
    - 提取脚注定义 [^1]: ...
    - 忽略分隔线 --- 及二级/三级小标题（如需去小标题保持语义连贯）
    - 交替配对：(藏文段, 汉文段)，兼容藏文段以 > 开头或不带 > 两种格式
    """
    title = None
    footnotes: dict[str, str] = {}
    body_blocks: list[str] = []

    for raw in md_text.splitlines():
        line = raw.strip()
        if not line or re.fullmatch(r"-{3,}", line):
            continue
        if line.startswith("# "):
            if title is None:
                title = line[2:].strip()
            continue
        if line.startswith("#"):
            # 忽略二级以下小标题
            continue
        m_fn = re.match(r"^\[\^(\d+)\]:\s*(.+)$", line)
        if m_fn:
            footnotes[m_fn.group(1)] = m_fn.group(2).strip()
            continue
        if line.startswith(">"):
            line = line[1:].strip()
        body_blocks.append(line)

    if len(body_blocks) % 2 != 0:
        raise ValueError(
            f"解析到 {len(body_blocks)} 个正文段落（非偶数），无法按「一段藏文 + 一段汉文」成对匹配。"
        )

    pairs = [(body_blocks[i], body_blocks[i + 1]) for i in range(0, len(body_blocks), 2)]
    return title, pairs, footnotes


def format_tibetan_html(text: str) -> str:
    escaped = html.escape(text)
    # 将藏文中夹杂的汉字短语包上 .zh-inline，避免与藏文基线错位
    return re.sub(r"([\u4e00-\u9fff]+)", r'<span class="zh-inline">\1</span>', escaped)


def format_chinese_html(text: str) -> str:
    escaped = html.escape(text)
    return re.sub(r"\[\^(\d+)\]", r'<sup class="fn-call">[\1]</sup>', escaped)


def render_chrome_pdf(chrome: str, html_path: Path, pdf_path: Path) -> None:
    cmd = [
        chrome,
        "--headless=new",
        "--disable-gpu",
        "--no-pdf-header-footer",
        f"--print-to-pdf={pdf_path}",
        f"file://{html_path.resolve()}",
    ]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)


def parse_mm(value: str) -> float:
    m = re.match(r"^\s*([0-9.]+)\s*mm\s*$", value)
    if m:
        return float(m.group(1))
    m_pt = re.match(r"^\s*([0-9.]+)\s*pt\s*$", value)
    if m_pt:
        return float(m_pt.group(1)) * 25.4 / 72.0
    return 19.0


def audit_pdf(
    pdf_path: Path,
    pairs: list[tuple[str, str]],
    footnotes: dict[str, str],
    margin_y: str = "19.0mm",
    max_gap_mm: float = 13.0,
) -> None:
    try:
        from pypdf import PdfReader
    except ImportError:
        print("ℹ️ 未安装 pypdf，跳过自动排版体检（建议运行 pip install pypdf）。", file=sys.stderr)
        return

    reader = PdfReader(str(pdf_path))
    total_pages = len(reader.pages)
    page_h = float(reader.pages[0].mediabox.height) if total_pages else 841.89
    pt_to_mm = 25.4 / 72.0
    margin_y_mm = parse_mm(margin_y)

    print(f"\n=== PDF 排版体检：{pdf_path.name}（共 {total_pages} 页）===")
    warnings = []
    fn_pages: dict[str, list[int]] = {k: [] for k in footnotes}

    for i, page in enumerate(reader.pages, 1):
        lines = [l.strip() for l in (page.extract_text() or "").splitlines() if l.strip()]
        # 过滤页眉页码
        content_lines = [
            l for l in lines
            if not re.fullmatch(r"—\s*\d+\s*—", l)
            and "藏 汉 对 照" not in l
        ]
        if i == 1 and content_lines:
            # 去掉首页标题行便于检查正文
            body_check = content_lines[1:]
        else:
            body_check = content_lines

        top_line = body_check[0] if body_check else ""
        bot_line = body_check[-1] if body_check else ""

        if top_line == "·":
            warnings.append(f"第 {i} 页顶端出现落单分隔符 `·`（建议用 --hide-sep 隐藏）")
        if bot_line == "·":
            warnings.append(f"第 {i} 页底端出现落单分隔符 `·`（建议用 --hide-sep 隐藏）")

        shorts = []
        for l in body_check:
            if l == "·" or re.match(r"^\[\d+\]\s*译注", l):
                continue
            if len(l) <= 6:
                shorts.append(l)
                if len(l) <= 3:
                    warnings.append(f"第 {i} 页疑似孤字/单音节成行：「{l}」")

        full_text = "\n".join(lines)
        for k in footnotes:
            if f"[{k}]" in full_text:
                fn_pages[k].append(i)

        # 精确测量版心底留白（高于下页边距 margin_y 的空白毫米数）
        ys = []
        def visitor(text, cm, tm, font_dict, font_size):
            t = text.strip()
            if not t:
                return
            y = cm[1] * tm[4] + cm[3] * tm[5] + cm[5]
            if (margin_y_mm - 1.5) / pt_to_mm < y < page_h - 54:
                ys.append(y)

        page.extract_text(visitor_text=visitor)
        gap_mm = round(min(ys) * pt_to_mm - margin_y_mm, 1) if ys else 99.9
        if i < total_pages and gap_mm > max_gap_mm:
            warnings.append(
                f"第 {i} 页底留白偏大（+{gap_mm:.1f}mm > {max_gap_mm:.1f}mm），"
                "建议锁死横向字距后微调 --chinese-lh / --tibetan-lh / --margin-y"
            )

        print(
            f"  P{i:2d} ({len(lines):2d}行 | 底空+{gap_mm:4.1f}mm) | "
            f"首: {top_line[:20]} | 末: {bot_line[:20]} | 短行: {shorts}"
        )

    if footnotes:
        print("  脚注页码分布:", fn_pages)
    if warnings:
        print("\n⚠️ 发现以下排版告警（请调整参数或切分点后重排）：")
        for w in warnings:
            print("  -", w)
    else:
        print("\n✅ 自动体检通过：无孤字成行、无落单分隔符、非末页底留白均衡。请继续逐页目检视觉效果。")


def main() -> None:
    parser = argparse.ArgumentParser(description="藏汉上下对照 PDF 排版工具（v0.1.1）")
    parser.add_argument("--input", required=True, help="输入的藏汉对照 Markdown 文件路径")
    parser.add_argument("--output", required=True, help="输出 PDF 路径")
    parser.add_argument("--title", default=None, help="主标题（默认读取 MD 一级标题）")
    parser.add_argument("--subtitle", default="藏汉对照", help="副标题与页眉右侧文字（默认：藏汉对照）")
    parser.add_argument("--chinese-size", default="15pt", help="汉文字号（默认：15pt）")
    parser.add_argument("--chinese-lh", default="1.80", help="汉文行高（默认：1.80）")
    parser.add_argument("--chinese-ls", default="0.058em", help="汉文字距（默认：0.058em）")
    parser.add_argument("--tibetan-size", default="13.6pt", help="藏文字号（默认：13.6pt）")
    parser.add_argument("--tibetan-lh", default="2.06", help="藏文行高（默认：2.06）")
    parser.add_argument("--margin-x", default="18.5mm", help="左右页边距（默认：18.5mm）")
    parser.add_argument("--margin-y", default="19.0mm", help="上下页边距（默认：19.0mm）")
    parser.add_argument("--sep-margin", default="10pt", help="段间分隔符上下间距（默认：10pt）")
    parser.add_argument("--max-gap-mm", type=float, default=13.0, help="非末页底留白告警阈值 mm（默认：13.0）")
    parser.add_argument(
        "--fn-split",
        action="append",
        default=[],
        help="同页译注切分锚点，格式 '脚注号:锚点末尾词'（可多次传入），用于在角标页末留出译注空间",
    )
    parser.add_argument(
        "--hide-sep",
        action="append",
        type=int,
        default=[],
        help="隐藏第 N 段之后的段间分隔符（1-based，可多次传入）",
    )
    parser.add_argument("--save-html", default=None, help="可选：另存生成的中间 HTML 文件路径")
    args = parser.parse_args()

    md_path = Path(args.input).expanduser().resolve()
    out_pdf = Path(args.output).expanduser().resolve()
    out_pdf.parent.mkdir(parents=True, exist_ok=True)

    md_title, pairs, footnotes = parse_bilingual_md(md_path.read_text(encoding="utf-8"))
    title = args.title or md_title or md_path.stem
    # 去掉标题中多余的括号副标题做页眉（如含“（藏汉对照）”）
    running_title = re.sub(r"[（(]藏汉对照[）)]$", "", title).strip()

    # 解析脚注切分规则
    fn_splits: dict[str, str] = {}
    for item in args.fn_split:
        if ":" not in item:
            raise ValueError(f"--fn-split 格式应为 '脚注号:锚点文字'，收到：{item}")
        k, anchor = item.split(":", 1)
        fn_splits[k.strip()] = anchor

    hide_seps = set(args.hide_sep)
    pairs_html_parts = []
    verified_tib = []
    verified_zh = []

    for idx, (tib, zh) in enumerate(pairs, 1):
        tib_html = format_tibetan_html(tib)

        # 检查该段是否需要按脚注切分锚点拆成 p-fn-head + p-fn-cont
        zh_block = None
        for fn_num, anchor in fn_splits.items():
            if f"[^{fn_num}]" in zh:
                pos = zh.find(anchor)
                if pos == -1:
                    raise ValueError(f"第 {idx} 段（含 [^{fn_num}]）中找不到切分锚点：{anchor}")
                cut = pos + len(anchor)
                head_txt = zh[:cut]
                cont_txt = zh[cut:]
                zh_block = (
                    f'      <p class="chinese p-fn-head">{format_chinese_html(head_txt)}</p>'
                    f'<p class="chinese p-fn-cont">{format_chinese_html(cont_txt)}</p>'
                )
                break
        if zh_block is None:
            zh_block = f'      <p class="chinese">{format_chinese_html(zh)}</p>'

        pairs_html_parts.append(
            f'    <section class="pair">\n'
            f'      <div class="tibetan-wrap">\n'
            f'        <p class="tibetan">{tib_html}</p>\n'
            f'      </div>\n'
            f'{zh_block}\n'
            f'    </section>'
        )
        if idx < len(pairs) and idx not in hide_seps:
            pairs_html_parts.append(
                '    <div class="pair-sep" aria-hidden="true">\n'
                '      <span class="sep-line"></span>\n'
                '      <span class="sep-dot">·</span>\n'
                '      <span class="sep-line"></span>\n'
                '    </div>'
            )

        verified_tib.append(tib)
        verified_zh.append(re.sub(r"\[\^\d+\]", "", zh))

    font_faces = build_font_faces()
    tpl = TEMPLATE_HTML.read_text(encoding="utf-8")
    final_html = (
        tpl.replace("{{DOC_TITLE}}", html.escape(f"{title}（{args.subtitle}）"))
        .replace("{{FONT_FACES}}", font_faces)
        .replace("{{MARGIN_X}}", args.margin_x)
        .replace("{{MARGIN_Y}}", args.margin_y)
        .replace("{{RUNNING_TITLE}}", html.escape(running_title))
        .replace("{{SUBTITLE}}", html.escape(args.subtitle))
        .replace("{{TIBETAN_SIZE}}", args.tibetan_size)
        .replace("{{TIBETAN_LH}}", args.tibetan_lh)
        .replace("{{CHINESE_SIZE}}", args.chinese_size)
        .replace("{{CHINESE_LH}}", args.chinese_lh)
        .replace("{{CHINESE_LS}}", args.chinese_ls)
        .replace("{{SEP_MARGIN}}", args.sep_margin)
        .replace("{{TITLE}}", html.escape(title))
        .replace("{{PAIRS_HTML}}", "\n".join(pairs_html_parts))
    )

    # 逐字还原校验（确保拼装 HTML 未丢失或改动任何字符）
    h_tib = [html.unescape(re.sub(r"<[^>]+>", "", m)) for m in re.findall(r'<p class="tibetan">(.*?)</p>', final_html, re.S)]
    assert h_tib == verified_tib, "藏文还原校验失败！"

    h_zh_blocks = []
    for sec in re.findall(r'<section class="pair">(.*?)</section>', final_html, re.S):
        zh_ps = re.findall(r'<p class="chinese[^"]*">(.*?)</p>', sec, re.S)
        merged = "".join(re.sub(r'<sup[^>]*>\[\d+\]</sup>', "", p) for p in zh_ps)
        h_zh_blocks.append(html.unescape(re.sub(r"<[^>]+>", "", merged)))
    assert h_zh_blocks == verified_zh, "汉文还原校验失败！"

    chrome = find_chrome()
    with tempfile.TemporaryDirectory(prefix="dharma_bilingual_") as tmpdir:
        tmp = Path(tmpdir)
        main_html = Path(args.save_html).expanduser().resolve() if args.save_html else (tmp / "main.html")
        main_html.write_text(final_html, encoding="utf-8")
        main_pdf = tmp / "main.pdf"
        render_chrome_pdf(chrome, main_html, main_pdf)

        if footnotes:
            try:
                from pypdf import PdfReader, PdfWriter
            except ImportError as exc:
                raise RuntimeError("文稿包含译注，必须安装 pypdf 才能将译注叠合至同页底部（pip install pypdf）。") from exc

            reader = PdfReader(str(main_pdf))
            # 按页聚合角标
            page_fns: dict[int, list[tuple[str, str]]] = {}
            for fn_num, fn_text in footnotes.items():
                target_idx = None
                for i, page in enumerate(reader.pages):
                    if f"[{fn_num}]" in (page.extract_text() or ""):
                        target_idx = i
                        break
                if target_idx is None:
                    raise RuntimeError(f"在已渲染 PDF 中未找到角标 [{fn_num}]！")
                page_fns.setdefault(target_idx, []).append((fn_num, fn_text))

            writer = PdfWriter(clone_from=str(main_pdf))
            fn_tpl = FN_OVERLAY_HTML.read_text(encoding="utf-8")
            for page_idx, items in page_fns.items():
                items_html = "\n".join(
                    f'    <p class="fn-item"><span class="fn-num">[{html.escape(num)}]</span>{html.escape(txt)}</p>'
                    for num, txt in items
                )
                ov_html_str = (
                    fn_tpl.replace("{{FONT_FACES}}", font_faces)
                    .replace("{{MARGIN_X}}", args.margin_x)
                    .replace("{{MARGIN_Y}}", args.margin_y)
                    .replace("{{FOOTNOTE_ITEMS}}", items_html)
                )
                ov_html = tmp / f"fn_p{page_idx + 1}.html"
                ov_pdf = tmp / f"fn_p{page_idx + 1}.pdf"
                ov_html.write_text(ov_html_str, encoding="utf-8")
                render_chrome_pdf(chrome, ov_html, ov_pdf)
                ov_reader = PdfReader(str(ov_pdf))
                writer.pages[page_idx].merge_page(ov_reader.pages[0])

            with open(out_pdf, "wb") as f:
                writer.write(f)
        else:
            shutil.copy2(main_pdf, out_pdf)

    print(f"✅ 已生成 PDF：{out_pdf}（藏汉共 {len(pairs)} 段，原文逐字校验通过）")
    audit_pdf(out_pdf, pairs, footnotes, margin_y=args.margin_y, max_gap_mm=args.max_gap_mm)


if __name__ == "__main__":
    main()
