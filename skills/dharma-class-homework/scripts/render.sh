#!/bin/bash
# 用法: render.sh <功课.html>
# 生成同名 PDF，打印页数，并输出 PNG 预览路径供目检。macOS 与 Linux（云端）通用。
set -e
HTML="$1"; [ -f "$HTML" ] || { echo "找不到 $HTML"; exit 1; }
DIR="$(cd "$(dirname "$HTML")" && pwd)"; BASE="$(basename "$HTML" .html)"
PDF="$DIR/$BASE.pdf"; PNG="${TMPDIR:-/tmp}/${BASE}-preview.png"

# 找浏览器
CHROME=""
for c in "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
         "/Applications/Chromium.app/Contents/MacOS/Chromium" \
         google-chrome google-chrome-stable chromium chromium-browser; do
  if [ -x "$c" ] || command -v "$c" >/dev/null 2>&1; then CHROME="$c"; break; fi
done

if [ -n "$CHROME" ]; then
  "$CHROME" --headless=new --disable-gpu --no-sandbox --no-pdf-header-footer \
    --print-to-pdf="$PDF" "file://$DIR/$BASE.html" 2>/dev/null
elif python3 -c "import weasyprint" 2>/dev/null; then
  python3 -c "import weasyprint,sys; weasyprint.HTML(sys.argv[1]).write_pdf(sys.argv[2])" "$DIR/$BASE.html" "$PDF"
elif python3 -c "import playwright" 2>/dev/null; then
  python3 - "$DIR/$BASE.html" "$PDF" <<'PY'
import sys
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page()
    pg.goto("file://" + sys.argv[1]); pg.pdf(path=sys.argv[2], prefer_css_page_size=True, print_background=True)
    b.close()
PY
else
  echo "没有找到 Chrome/Chromium、weasyprint 或 playwright，无法渲染"; exit 1
fi

# 页数
PAGES=""
if command -v osascript >/dev/null 2>&1; then
  PAGES=$(osascript -l JavaScript -e 'ObjC.import("PDFKit"); function run(a){return $.PDFDocument.alloc.initWithURL($.NSURL.fileURLWithPath(a[0])).pageCount}' "$PDF" 2>/dev/null || true)
fi
[ -z "$PAGES" ] && PAGES=$(python3 -c "from pypdf import PdfReader;import sys;print(len(PdfReader(sys.argv[1]).pages))" "$PDF" 2>/dev/null || true)
[ -z "$PAGES" ] && command -v pdfinfo >/dev/null && PAGES=$(pdfinfo "$PDF" | awk '/^Pages:/{print $2}')

# 预览图
if command -v sips >/dev/null 2>&1; then
  sips -s format png --resampleWidth 1200 "$PDF" --out "$PNG" >/dev/null
elif command -v pdftoppm >/dev/null 2>&1; then
  pdftoppm -png -r 110 -singlefile "$PDF" "${PNG%.png}"
else
  PNG="(无预览工具，可用 pypdfium2 自行转图)"
fi
echo "PDF: $PDF"; echo "页数: ${PAGES:-未知}"; echo "预览: $PNG"
