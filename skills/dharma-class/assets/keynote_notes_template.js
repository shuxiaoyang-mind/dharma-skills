// 把讲课备注写进当前打开的 Keynote 文稿（由 build_lecture.py 生成）
// 用法：双击同目录下的「写入Keynote备注.command」
ObjC.import('Foundation');
var DATA = __DATA__;
var MARK = '【讲法提示】';
var COLORS = {
  '★': [55000, 25000, 2800],   // AHA 橙
  '😄': [12000, 35000, 19000], // 笑点 绿
  '❓': [28000, 19000, 47000], // 提问 紫
  '⏸': [9500, 25000, 43000],  // 停 蓝
  '🪝': [43000, 31000, 2800],  // 钩子 金
  '⚠': [35000, 23000, 21000]   // 注意 褐
};
var app = Application('Keynote');
app.includeStandardAdditions = true;
function say(msg, buttons) {
  return app.displayDialog(msg, {buttons: buttons || ['好'], defaultButton: (buttons || ['好']).slice(-1)[0], withTitle: '__COURSE__ · 写入备注'}).buttonReturned;
}
if (app.documents.length === 0) { say('没有找到打开的 Keynote 文稿。请先打开《__COURSE__》的 Keynote，再运行一次。'); throw new Error('no doc'); }
var doc = app.documents[0];
var docName = doc.name();
var slides = doc.slides;
var n = slides.length;
var want = DATA.length;
var go = say('即将写入：' + docName + '\n文稿共 ' + n + ' 页，备注共 ' + want + ' 页。' +
  (n === want ? '\n页数一致。' : '\n⚠ 页数不一致：将只写入前 ' + Math.min(n, want) + ' 页，请确认页序对得上。') +
  '\n\n你自己写过的备注会原样保留在最前面，新备注接在后面；写入前会先备份。', ['取消', '开始写入']);
if (go !== '开始写入') { throw new Error('cancel'); }

// 1. 备份
var backup = '备份时间：' + new Date().toString() + '\n文稿：' + docName + '\n\n';
for (var i = 0; i < n; i++) {
  var t = '';
  try { t = slides[i].presenterNotes(); } catch (e) { t = ''; }
  backup += '==== 第 ' + (i + 1) + ' 页 ====\n' + t + '\n\n';
}
var dir = $.NSString.alloc.initWithUTF8String("__RUNTIME_DIR__").stringByExpandingTildeInPath.js;
var stamp = new Date().toISOString().replace(/[:.]/g, '-');
var bpath = dir + '/备注备份_' + stamp + '.txt';
$.NSString.alloc.initWithUTF8String(backup).writeToFileAtomicallyEncodingError(bpath, true, $.NSUTF8StringEncoding, null);

// 2. 写入（重复运行时，先去掉上一次写入的部分）
var count = Math.min(n, want), colored = 0, colorFail = 0;
for (var i = 0; i < count; i++) {
  var s = slides[i];
  var old = '';
  try { old = s.presenterNotes() || ''; } catch (e) { old = ''; }
  var k = old.indexOf(MARK);
  if (k >= 0) old = old.slice(0, k);
  old = old.replace(/\s+$/, '');
  var add = MARK + ' PPT' + DATA[i].n + '｜' + DATA[i].title + '\n' + DATA[i].lines.join('\n');
  s.presenterNotes = (old ? old + '\n\n' : '') + add;
  // 3. 着色
  try {
    var paras = s.presenterNotes.paragraphs;
    var pn = paras.length, after = false;
    for (var j = 0; j < pn; j++) {
      var tx = '';
      try { tx = paras[j](); } catch (e) { tx = ''; }
      tx = String(tx);
      if (tx.indexOf(MARK) === 0) { after = true; try { paras[j].color = [32000, 30000, 29000]; } catch (e) {} continue; }
      if (!after) continue;
      for (var key in COLORS) {
        if (tx.indexOf(key) === 0) { paras[j].color = COLORS[key]; colored++; break; }
      }
    }
  } catch (e) { colorFail++; }
}
say('写好了：' + count + ' 页备注已写入。\n' + (colorFail ? '其中 ' + colorFail + ' 页没能着色，文字已写入。\n' : '已按类型着色。\n') +
  '原备注备份在：\n' + bpath + '\n\n请抽查几页，确认你原来的备注还在最前面。');
