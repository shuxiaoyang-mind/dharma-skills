#!/usr/bin/env python3
"""
dharma-companion helper script:
  - scan <dir>                   : Find dharma text files (.pdf/.docx/.epub/.md/.txt)
  - toc <file>                   : Inspect TOC / chapters / page spans
  - extract <file> [options]     : Extract text by --section, --pages, or --from-text/--to-text
  - xmind <outline_file> <out>   : Convert indented outline text into a valid .xmind file

Zero external dependencies for TXT/MD/DOCX/EPUB/XMind; uses pypdf / fitz / pdfplumber / pdftotext for PDF.
"""

import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
import uuid
import zipfile
from html.parser import HTMLParser
from xml.etree import ElementTree as ET

SUPPORTED_EXTS = {".pdf", ".docx", ".epub", ".md", ".txt"}


# ---------------------------------------------------------------------------
# Text Cleaning Helpers (especially for Chinese PDFs)
# ---------------------------------------------------------------------------

def clean_cjk_pdf_text(text: str) -> str:
    """Lightly clean PDF extraction artifacts without altering dharma content."""
    if not text:
        return ""
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    lines = text.split("\n")
    cleaned_lines = []
    i = 0
    while i < len(lines):
        stripped = lines[i].strip()
        # Drop pure page-counter lines like "27 / 374" or "12/374"
        if re.match(r"^\d+\s*/\s*\d+$", stripped):
            i += 1
            continue
        # Drop runs of >=4 consecutive single-character vertical running-header lines
        if len(stripped) == 1 and re.match(r"[\u4e00-\u9fff·•\-—《》]", stripped):
            j = i
            while j < len(lines):
                s2 = lines[j].strip()
                if len(s2) <= 2 and re.match(r"^[\u4e00-\u9fff·•\-—《》一二三四五六七八九十]+$", s2):
                    j += 1
                else:
                    break
            if j - i >= 4:
                i = j
                continue
        cleaned_lines.append(lines[i])
        i += 1

    text = "\n".join(cleaned_lines)
    # Remove stray horizontal spaces inserted between CJK characters by PDF layout engines
    text = re.sub(r"([\u4e00-\u9fff，。、；：！？「」『』（）“”《》])[ \t]+([\u4e00-\u9fff，。、；：！？「」『』（）“”《》])", r"\1\2", text)
    # Second pass for alternating spaced characters like "无 暇 修 法"
    text = re.sub(r"([\u4e00-\u9fff，。、；：！？「」『』（）“”《》])[ \t]+([\u4e00-\u9fff，。、；：！？「」『』（）“”《》])", r"\1\2", text)
    # Collapse excessive blank lines
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def normalize_for_search(s: str) -> str:
    return re.sub(r"\s+", "", s).lower()


# ---------------------------------------------------------------------------
# Format Readers (Lazy PDF extraction for speed on 300+ page dharma books)
# ---------------------------------------------------------------------------

def open_pdf_backend(path: str):
    """Returns (backend_name, handle, num_pages, outline)."""
    try:
        from pypdf import PdfReader
        reader = PdfReader(path)
        num_pages = len(reader.pages)
        outline = []

        def walk_outline(items, depth=0):
            for item in items:
                if isinstance(item, list):
                    walk_outline(item, depth + 1)
                else:
                    try:
                        p = reader.get_destination_page_number(item) + 1
                    except Exception:
                        continue
                    title = re.sub(r"\s+", " ", str(item.title or "")).strip()
                    if title:
                        outline.append({"title": title, "depth": depth, "start_page": p})

        if getattr(reader, "outline", None):
            walk_outline(reader.outline)
        return ("pypdf", reader, num_pages, outline)
    except ImportError:
        pass

    try:
        import fitz
        doc = fitz.open(path)
        outline = [
            {"title": re.sub(r"\s+", " ", t).strip(), "depth": max(0, lvl - 1), "start_page": p}
            for lvl, t, p in doc.get_toc()
            if t and p >= 1
        ]
        return ("fitz", doc, len(doc), outline)
    except ImportError:
        pass

    try:
        import pdfplumber
        pdf = pdfplumber.open(path)
        return ("pdfplumber", pdf, len(pdf.pages), [])
    except ImportError:
        pass

    if shutil.which("pdftotext"):
        res = subprocess.run(["pdftotext", path, "-"], capture_output=True, text=True)
        if res.returncode == 0:
            raw_pages = res.stdout.split("\x0c")
            pages = [clean_cjk_pdf_text(p) for p in raw_pages if p.strip() or len(raw_pages) == 1]
            return ("pdftotext", pages, len(pages), [])

    print(
        "ERROR: 无法读取 PDF（当前环境未安装 pypdf / PyMuPDF / pdfplumber / pdftotext）。\n"
        "请运行: pip3 install pypdf",
        file=sys.stderr,
    )
    sys.exit(1)


def extract_pdf_page(backend_name: str, handle, page_num_1based: int) -> str:
    idx = page_num_1based - 1
    if backend_name == "pypdf":
        return clean_cjk_pdf_text(handle.pages[idx].extract_text() or "")
    elif backend_name == "fitz":
        return clean_cjk_pdf_text(handle[idx].get_text() or "")
    elif backend_name == "pdfplumber":
        return clean_cjk_pdf_text(handle.pages[idx].extract_text() or "")
    elif backend_name == "pdftotext":
        return handle[idx]
    return ""


def extract_pdf_range(backend_name: str, handle, p_start: int, p_end: int) -> str:
    parts = []
    for p in range(p_start, p_end + 1):
        txt = extract_pdf_page(backend_name, handle, p)
        parts.append(f"=== 第 {p} 页 ===\n{txt}")
    return "\n\n".join(parts)


def read_pdf_pages_and_outline(path: str):
    backend_name, handle, num_pages, outline = open_pdf_backend(path)
    pages = [extract_pdf_page(backend_name, handle, p) for p in range(1, num_pages + 1)]
    return pages, outline


def read_docx_text(path: str) -> str:
    with zipfile.ZipFile(path) as z:
        xml_bytes = z.read("word/document.xml")
    root = ET.fromstring(xml_bytes)
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    paras = []
    for p in root.findall(".//w:p", ns):
        texts = [t.text for t in p.findall(".//w:t", ns) if t.text]
        line = "".join(texts).strip()
        if line:
            paras.append(line)
    return "\n\n".join(paras)


class _HTMLTextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self._skip = False

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip = True
        elif tag in ("p", "div", "br", "h1", "h2", "h3", "h4", "h5", "li"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self._skip = False
        elif tag in ("p", "div", "h1", "h2", "h3", "h4", "h5"):
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)

    def get_text(self):
        t = html.unescape("".join(self.parts))
        t = re.sub(r"\n{3,}", "\n\n", t)
        return t.strip()


def read_epub_chapters(path: str):
    """Returns list of (title, text) for an EPUB file."""
    chapters = []
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n.lower().endswith((".xhtml", ".html", ".htm"))]
        # Try spine order from OPF if available
        opf_files = [n for n in z.namelist() if n.lower().endswith(".opf")]
        ordered = []
        if opf_files:
            try:
                opf_path = opf_files[0]
                opf_dir = os.path.dirname(opf_path)
                root = ET.fromstring(z.read(opf_path))
                id_to_href = {}
                for elem in root.iter():
                    if elem.tag.endswith("item"):
                        iid = elem.attrib.get("id")
                        href = elem.attrib.get("href")
                        if iid and href:
                            id_to_href[iid] = os.path.normpath(os.path.join(opf_dir, href))
                for elem in root.iter():
                    if elem.tag.endswith("itemref"):
                        idref = elem.attrib.get("idref")
                        if idref in id_to_href and id_to_href[idref] in z.namelist():
                            ordered.append(id_to_href[idref])
            except Exception:
                ordered = []
        if not ordered:
            ordered = sorted(names)

        for idx, name in enumerate(ordered, 1):
            raw = z.read(name).decode("utf-8", errors="replace")
            parser = _HTMLTextExtractor()
            parser.feed(raw)
            txt = parser.get_text()
            if not txt:
                continue
            first_line = txt.split("\n", 1)[0].strip()[:40]
            chapters.append((first_line or f"第 {idx} 节", txt))
    return chapters


def read_plain_text(path: str) -> str:
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            with open(path, "r", encoding=enc) as f:
                return f.read()
        except UnicodeDecodeError:
            continue
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.read()


# ---------------------------------------------------------------------------
# Heading Detection Fallback (for PDFs / TXT / DOCX without TOC)
# ---------------------------------------------------------------------------

HEADING_RE = re.compile(
    r"^(?:"
    r"#{1,4}\s+.+|"
    r"第[一二三四五六七八九十百零\d]+[章课讲节篇品卷回][\s：:、\.].*|"
    r"[甲乙丙丁戊己庚辛壬癸][一二三四五六七八九十]+[\s、：:].{1,35}|"
    r"[一二三四五六七八九十]+、.{1,35}"
    r")$"
)


def compute_pdf_section_spans(outline, num_pages):
    """Compute end_page for each outline item."""
    sections = []
    for i, item in enumerate(outline):
        start = item["start_page"]
        depth = item["depth"]
        end = num_pages
        for j in range(i + 1, len(outline)):
            if outline[j]["depth"] <= depth and outline[j]["start_page"] > start:
                end = outline[j]["start_page"] - 1
                break
            elif outline[j]["depth"] <= depth and outline[j]["start_page"] == start:
                end = start
                break
        if end < start:
            end = start
        sections.append({
            "index": i + 1,
            "title": item["title"],
            "depth": depth,
            "start_page": start,
            "end_page": end,
        })
    return sections


def detect_pdf_headings_fallback(pages):
    outline = []
    for p_idx, txt in enumerate(pages, 1):
        for line in txt.split("\n"):
            s = line.strip()
            if 2 <= len(s) <= 40 and HEADING_RE.match(s):
                outline.append({"title": s, "depth": 0, "start_page": p_idx})
    return outline


def detect_text_sections(text: str):
    lines = text.split("\n")
    headings = []
    for idx, line in enumerate(lines):
        s = line.strip()
        if 2 <= len(s) <= 45 and HEADING_RE.match(s):
            depth = 0
            if s.startswith("###"):
                depth = 2
            elif s.startswith("##"):
                depth = 1
            headings.append({"title": s.lstrip("#").strip(), "depth": depth, "start_line": idx})
    sections = []
    for i, h in enumerate(headings):
        end_line = headings[i + 1]["start_line"] if i + 1 < len(headings) else len(lines)
        chunk = "\n".join(lines[h["start_line"]:end_line])
        sections.append({
            "index": i + 1,
            "title": h["title"],
            "depth": h["depth"],
            "start_line": h["start_line"] + 1,
            "end_line": end_line,
            "chars": len(chunk),
        })
    return sections, lines


# ---------------------------------------------------------------------------
# Subcommands
# ---------------------------------------------------------------------------

def cmd_scan(args):
    root = os.path.abspath(args.dir)
    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        # Skip hidden dirs
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        for fn in sorted(filenames):
            if fn.startswith("."):
                continue
            ext = os.path.splitext(fn)[1].lower()
            if ext in SUPPORTED_EXTS:
                full = os.path.join(dirpath, fn)
                sz_kb = os.path.getsize(full) / 1024.0
                found.append((os.path.relpath(full, root), full, sz_kb))
    if not found:
        print(f"未在 {root} 下找到法本文件（支持 PDF / DOCX / EPUB / MD / TXT）。")
        return
    print(f"在 {root} 找到 {len(found)} 个法本文件：")
    for idx, (rel, full, sz_kb) in enumerate(found, 1):
        size_str = f"{sz_kb/1024:.1f} MB" if sz_kb >= 1024 else f"{sz_kb:.0f} KB"
        print(f"  {idx}. {rel} ({size_str}) -> {full}")


def cmd_toc(args):
    path = os.path.abspath(args.file)
    ext = os.path.splitext(path)[1].lower()

    if ext == ".pdf":
        backend_name, handle, num_pages, outline = open_pdf_backend(path)
        source = "PDF内置目录"
        if not outline:
            pages = [extract_pdf_page(backend_name, handle, p) for p in range(1, num_pages + 1)]
            outline = detect_pdf_headings_fallback(pages)
            source = "自动识别标题"
        print(f"文件: {os.path.basename(path)} | 格式: PDF | 总页数: {num_pages}")
        if not outline:
            print("未检测到明显目录结构，可直接使用 --pages 或 --from-text/--to-text 指定范围。")
            return
        sections = compute_pdf_section_spans(outline, num_pages)
        print(f"目录来源: {source}（共 {len(sections)} 项）：")
        for s in sections:
            page_cnt = s["end_page"] - s["start_page"] + 1
            indent = "  " * s["depth"]
            span = f"p.{s['start_page']}-{s['end_page']}" if s["end_page"] > s["start_page"] else f"p.{s['start_page']}"
            print(f"  [{s['index']:>2}] {indent}{s['title']} ({span}, 共 {page_cnt} 页)")

    elif ext == ".epub":
        chapters = read_epub_chapters(path)
        total_chars = sum(len(c[1]) for c in chapters)
        print(f"文件: {os.path.basename(path)} | 格式: EPUB | 章节数: {len(chapters)} | 总字数: {total_chars}")
        for idx, (title, txt) in enumerate(chapters, 1):
            print(f"  [{idx:>2}] {title} (约 {len(txt)} 字)")

    elif ext in (".docx", ".txt", ".md"):
        text = read_docx_text(path) if ext == ".docx" else read_plain_text(path)
        sections, lines = detect_text_sections(text)
        print(f"文件: {os.path.basename(path)} | 格式: {ext.upper().lstrip('.')} | 总行数: {len(lines)} | 总字数: {len(text)}")
        if not sections:
            print("未检测到章节标题，可直接阅读全文或用 --from-text/--to-text 截取。")
            return
        for s in sections:
            indent = "  " * s["depth"]
            print(f"  [{s['index']:>2}] {indent}{s['title']} (L{s['start_line']}-{s['end_line']}, 约 {s['chars']} 字)")
    else:
        print(f"暂不支持的文件格式: {ext}", file=sys.stderr)
        sys.exit(1)


def extract_by_markers(full_text: str, from_text: str = None, to_text: str = None) -> str:
    """Locate substring range tolerating whitespace differences in Chinese text."""
    # Build mapping from normalized index back to original string index
    norm_chars = []
    orig_indices = []
    for idx, ch in enumerate(full_text):
        if not ch.isspace():
            norm_chars.append(ch.lower())
            orig_indices.append(idx)
    norm_full = "".join(norm_chars)

    start_orig = 0
    end_orig = len(full_text)

    if from_text:
        q = normalize_for_search(from_text)
        pos = norm_full.find(q)
        if pos == -1:
            raise ValueError(f"未在正文中找到起始位置：{from_text}")
        start_orig = orig_indices[pos]

    if to_text:
        q = normalize_for_search(to_text)
        search_from = 0
        if from_text:
            q_start = normalize_for_search(from_text)
            p_start = norm_full.find(q_start)
            search_from = p_start + len(q_start)
        pos = norm_full.find(q, search_from)
        if pos == -1:
            raise ValueError(f"未在起始位置之后找到结束位置：{to_text}")
        end_orig = orig_indices[pos]

    return full_text[start_orig:end_orig].strip()


def cmd_extract(args):
    path = os.path.abspath(args.file)
    ext = os.path.splitext(path)[1].lower()
    header_info = ""
    result_text = ""

    if ext == ".pdf":
        backend_name, handle, num_pages, outline = open_pdf_backend(path)

        if args.section is not None:
            if not outline:
                pages_all = [extract_pdf_page(backend_name, handle, p) for p in range(1, num_pages + 1)]
                outline = detect_pdf_headings_fallback(pages_all)
            sections = compute_pdf_section_spans(outline, num_pages) if outline else []
            matches = [s for s in sections if s["index"] == args.section]
            if not matches:
                print(f"ERROR: 目录中不存在编号 {args.section}", file=sys.stderr)
                sys.exit(1)
            sec = matches[0]
            p_start, p_end = sec["start_page"], sec["end_page"]
            header_info = f"章节: {sec['title']} (PDF 第 {p_start}-{p_end} 页)"
            result_text = extract_pdf_range(backend_name, handle, p_start, p_end)
        elif args.pages:
            m = re.match(r"^(\d+)(?:-(\d+))?$", args.pages.strip())
            if not m:
                print(f"ERROR: 页码格式应为 N 或 N-M，收到: {args.pages}", file=sys.stderr)
                sys.exit(1)
            p_start = max(1, int(m.group(1)))
            p_end = min(num_pages, int(m.group(2)) if m.group(2) else p_start)
            header_info = f"页码范围: PDF 第 {p_start}-{p_end} 页"
            result_text = extract_pdf_range(backend_name, handle, p_start, p_end)
        elif args.from_text or args.to_text:
            # Stream page by page and stop early once both from_text and to_text are found
            q_from = normalize_for_search(args.from_text) if args.from_text else None
            q_to = normalize_for_search(args.to_text) if args.to_text else None
            seen_from = 0
            found_from = q_from is None
            collected_parts = []
            for p in range(1, num_pages + 1):
                txt = extract_pdf_page(backend_name, handle, p)
                block = f"=== 第 {p} 页 ===\n{txt}"
                norm_block = normalize_for_search(txt)
                if not found_from:
                    cnt = norm_block.count(q_from)
                    if cnt > 0:
                        seen_from += cnt
                        if seen_from >= args.occurrence:
                            found_from = True
                            collected_parts.append(block)
                else:
                    collected_parts.append(block)
                if found_from and q_to:
                    # Check if q_to appears after q_from in collected text
                    joined_so_far = "\n\n".join(collected_parts)
                    try:
                        extract_by_markers(joined_so_far, args.from_text, args.to_text)
                        break
                    except ValueError:
                        pass
            if not collected_parts:
                print(f"ERROR: 未在 PDF 中找到起始文字「{args.from_text}」(第 {args.occurrence} 次)", file=sys.stderr)
                sys.exit(1)
            joined = "\n\n".join(collected_parts)
            result_text = extract_by_markers(joined, args.from_text, args.to_text)
            header_info = f"范围截取: 从「{args.from_text or '开头'}」到「{args.to_text or '结尾'}」"
        else:
            header_info = f"全文 (PDF 共 {num_pages} 页)"
            result_text = extract_pdf_range(backend_name, handle, 1, num_pages)

    elif ext == ".epub":
        chapters = read_epub_chapters(path)
        if args.section is not None:
            if not (1 <= args.section <= len(chapters)):
                print(f"ERROR: 章节编号越界: {args.section}", file=sys.stderr)
                sys.exit(1)
            title, result_text = chapters[args.section - 1]
            header_info = f"章节: {title}"
        else:
            joined = "\n\n".join(f"=== {t} ===\n{c}" for t, c in chapters)
            if args.from_text or args.to_text:
                result_text = extract_by_markers(joined, args.from_text, args.to_text)
                header_info = f"范围截取: 从「{args.from_text or '开头'}」到「{args.to_text or '结尾'}」"
            else:
                result_text = joined
                header_info = f"全文 (EPUB 共 {len(chapters)} 章)"

    elif ext in (".docx", ".txt", ".md"):
        full_text = read_docx_text(path) if ext == ".docx" else read_plain_text(path)
        sections, lines = detect_text_sections(full_text)
        if args.section is not None:
            matches = [s for s in sections if s["index"] == args.section]
            if not matches:
                print(f"ERROR: 目录中不存在编号 {args.section}", file=sys.stderr)
                sys.exit(1)
            sec = matches[0]
            result_text = "\n".join(lines[sec["start_line"] - 1:sec["end_line"]]).strip()
            header_info = f"章节: {sec['title']} (第 {sec['start_line']}-{sec['end_line']} 行)"
        elif args.from_text or args.to_text:
            result_text = extract_by_markers(full_text, args.from_text, args.to_text)
            header_info = f"范围截取: 从「{args.from_text or '开头'}」到「{args.to_text or '结尾'}」"
        else:
            result_text = full_text
            header_info = "全文"
    else:
        print(f"ERROR: 不支持的格式: {ext}", file=sys.stderr)
        sys.exit(1)

    char_count = len(result_text)
    if args.out:
        out_path = os.path.abspath(args.out)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(result_text)
        print(f"已提取 | {header_info} | 共 {char_count} 字 | 保存至: {out_path}")
    else:
        print(f"--- {header_info} | 共 {char_count} 字 ---")
        print(result_text)


# ---------------------------------------------------------------------------
# XMind Exporter (Stdlib Only)
# ---------------------------------------------------------------------------

def parse_indented_outline(text: str, default_root: str = "法本导图"):
    """Parse indented outline (full-width spaces, spaces, tabs, or markdown bullets) into a tree."""
    raw_lines = [l for l in text.splitlines() if l.strip()]
    items = []
    for line in raw_lines:
        s = line.strip()
        if s.startswith("主轴：") or s.startswith("主轴:"):
            continue
        # Calculate indent weight: 1 full-width space = 2 half-width spaces; 1 tab = 2 spaces
        lead = 0
        for ch in line:
            if ch == "\u3000":
                lead += 2
            elif ch == " ":
                lead += 1
            elif ch == "\t":
                lead += 2
            else:
                break
        # Strip bullet markers like "- ", "* "
        title = re.sub(r"^[-*•]\s+", "", s).strip()
        items.append((lead, title))

    if not items:
        return {"title": default_root, "children": []}

    # If first line is a single top-level root (indent 0) and everything else is deeper, use it as root
    if len(items) > 1 and items[0][0] < min(it[0] for it in items[1:]):
        root = {"title": items[0][1], "children": []}
        body = items[1:]
    else:
        root = {"title": default_root, "children": []}
        body = items

    stack = [(-1, root)]
    for lead, title in body:
        node = {"title": title, "children": []}
        while len(stack) > 1 and stack[-1][0] >= lead:
            stack.pop()
        stack[-1][1]["children"].append(node)
        stack.append((lead, node))
    return root


def to_xmind_topic(node, is_root=False):
    topic = {
        "id": uuid.uuid4().hex[:24],
        "class": "topic",
        "title": node["title"],
    }
    if is_root:
        topic["structureClass"] = "org.xmind.ui.logic.right"
    if node["children"]:
        topic["children"] = {
            "attached": [to_xmind_topic(c, is_root=False) for c in node["children"]]
        }
    return topic


def cmd_xmind(args):
    with open(args.outline_file, "r", encoding="utf-8") as f:
        text = f.read()
    root_title = args.title or os.path.splitext(os.path.basename(args.out))[0]
    tree = parse_indented_outline(text, default_root=root_title)
    sheet_id = uuid.uuid4().hex[:24]
    content = [{
        "id": sheet_id,
        "class": "sheet",
        "title": root_title,
        "rootTopic": to_xmind_topic(tree, is_root=True),
        "topicOverlapping": "overlap",
    }]
    metadata = {
        "dataStructureVersion": "2",
        "layoutEngineVersion": "3",
        "activeSheetId": sheet_id,
        "creator": {"name": "dharma-companion", "version": "0.5"},
    }
    manifest = {
        "file-entries": {
            "content.json": {},
            "metadata.json": {},
        }
    }
    out_path = os.path.abspath(args.out)
    if not out_path.lower().endswith(".xmind"):
        out_path += ".xmind"
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("content.json", json.dumps(content, ensure_ascii=False))
        z.writestr("metadata.json", json.dumps(metadata, ensure_ascii=False))
        z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False))
    print(f"已生成 XMind 文件: {out_path}")


def main():
    parser = argparse.ArgumentParser(description="dharma-companion 法本提取与导图导出工具")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_scan = sub.add_parser("scan", help="扫描目录下的法本文件")
    p_scan.add_argument("dir", nargs="?", default=".", help="目录路径")
    p_scan.set_defaults(func=cmd_scan)

    p_toc = sub.add_parser("toc", help="读取法本目录与各节字数")
    p_toc.add_argument("file", help="法本文件路径")
    p_toc.set_defaults(func=cmd_toc)

    p_ext = sub.add_parser("extract", help="按章节、页码或起止文字提取法本片段")
    p_ext.add_argument("file", help="法本文件路径")
    p_ext.add_argument("--section", type=int, help="toc 返回的章节编号")
    p_ext.add_argument("--pages", help="PDF 页码范围，如 29-78")
    p_ext.add_argument("--from-text", help="起始关键词/句段")
    p_ext.add_argument("--to-text", help="结束关键词/句段（不含该词本身）")
    p_ext.add_argument("--occurrence", type=int, default=1, help="from-text 第几次出现（默认 1）")
    p_ext.add_argument("--out", help="输出文件路径（长文本建议保存后分段读取）")
    p_ext.set_defaults(func=cmd_extract)

    p_xm = sub.add_parser("xmind", help="将纯文本大纲转为 .xmind 文件")
    p_xm.add_argument("outline_file", help="大纲文本路径")
    p_xm.add_argument("out", help="输出 .xmind 路径")
    p_xm.add_argument("--title", help="中心主题名称")
    p_xm.set_defaults(func=cmd_xmind)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
