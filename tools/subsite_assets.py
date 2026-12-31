"""分野サイト（subsites/*）のトップページ index.html を軽くする（表示速度の改善）。

学習アプリのトップ index.html には、画面の CSS（約105KB）と学習アプリの JavaScript（約260KB）が
直接書き込まれていて、1ページが約460KBある。これを外部ファイルに出し、

- 出力先は各サイトの出力先（--out）の中の assets/app-<中身の要約値>.css / .js
  （中身が変わればファイル名も変わるので、端末や Service Worker の古い控えは使われない。
  出力先はビルドのたびに作り直されるので、使われなくなったファイルは残らない）
- JavaScript は defer で読み込み、HTML の解析と描画を止めない

各サイトの tools/build.py が、検査（check_leftovers など）をすべて終えたあとに externalize_index(DIST) を呼ぶ。
検査は従来どおり、書き込まれた状態の index.html に対して行われる。

defer にしたときの注意:
  もとの書き込みスクリプトは HTML の解析中に実行され、`document.readyState==='loading'` を見て
  DOMContentLoaded まで起動を待っていた。defer の外部ファイルは解析の後（readyState が interactive）に
  実行されるため、そのままだと起動がその場で走り、後に続くスクリプト（本番形式テストなど）より先に動いてしまう。
  そこで外部に出したスクリプトの中の判定を「DOMContentLoaded がまだ来ていない」に置き換え、
  起動の順番をもとと同じにする（window.__smDomReady は index.html に残す小さなスクリプトが立てる）。
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

# これより小さい <style> は書き込みのまま残す（ファイルを分けると通信が1回増えるだけで得がない）
MIN_STYLE_BYTES = 8000
# これより小さい <script> も残す。ただし defer にしたスクリプトより後ろにあるものは、実行の順番を保つため外に出す
MIN_SCRIPT_BYTES = 8000
# 外に出すスクリプトより後ろにあっても、値を入れるだけの小さなスクリプトは残す（先に実行されても困らない）
_ASSIGN_ONLY = re.compile(r"^\s*(?:window\.[\w$]+\s*=\s*(?:\"[^\"\\]*\"|'[^'\\]*'|\d+|true|false|null)\s*;\s*)+$")
_READY_CHECK = re.compile(r"document\.readyState\s*===\s*(['\"])loading\1")
_READY_REPLACED = "(document.readyState==='loading'||!window.__smDomReady)"
DOM_READY_FLAG = ("<script>document.addEventListener('DOMContentLoaded',function(){window.__smDomReady=1},{once:true});</script>")


def _write_asset(out_dir: Path, body: str, ext: str) -> str:
    data = body.encode("utf-8")
    name = f"app-{hashlib.sha256(data).hexdigest()[:12]}.{ext}"
    out_dir.mkdir(parents=True, exist_ok=True)
    f = out_dir / name
    if not f.exists() or f.read_bytes() != data:
        f.write_bytes(data)
    return name


# ===== 演習中の窓（応援レター・バッジ獲得・ミッション達成）を出す時機 =====
# もとは、応援レターを訪問して起動した0.52秒後に画面全体を覆う窓で出し、バッジ獲得・ミッション達成の窓も
# 問題に答えた直後に出していた。検索から来た人が最初の数問を解く間に全面の窓が続くと、離脱につながり、
# 応援レターは Google の「煩わしいインタースティシャル」に当たるおそれもある。そこで次のようにする。
# - 問題を解いている間（body に is-solving が付いている間）は、バッジ獲得とミッション達成の窓を出さずに取っておく。
#   バッジやミッションの記録そのものは、これまでどおり答えた時点で付く。
# - 解き終えて結果の画面などに移ったら、取っておいた窓を順に出す（ミッション達成 → バッジ）。
# - 応援レターは、解き終えて画面を移ったときに、ほかに出す窓がなければ出す。ほかの窓があるときは次の機会に回す。
#   手紙そのもの（受け取り・一覧への追加・1日の表示回数の上限）は変えない。
_LETTER_OLD = "  forceShowDailyFirstVisitLetter(u, letterId);\n}"
_LETTER_NEW = "  window.__smPendingLetter = letterId; // 表示は解き終えて画面を移ったとき（tools/subsite_assets.py）\n}"
_LETTER_HOOK = """
// ===== 演習中の窓を後ろにずらす（tools/subsite_assets.py が追加） =====
(function(){
  var missionPending = false;
  function solving(){ return document.body.classList.contains('is-solving'); }
  function wrap(name, make){
    var orig = window[name];
    if(typeof orig !== 'function') return;
    window[name] = make(orig);
  }
  // 解いている間はバッジ獲得の窓を出さない（取っておいた分は _badgeEarnQueue に残る）
  wrap('tryOpenNextBadgeEarnPopup', function(orig){
    return function(){ if(solving()) return; return orig.apply(this, arguments); };
  });
  // 解いている間はミッション達成の窓を出さない
  wrap('showMissionPopup', function(orig){
    return function(){ if(solving()){ missionPending = true; return; } return orig.apply(this, arguments); };
  });
  function release(){
    if(solving()) return;
    if(missionPending){
      missionPending = false;
      if(!anyBadgeBlockingOverlayOpen()){ showMissionPopup(); return; }
    }
    if(_badgeEarnQueue.length){ tryOpenNextBadgeEarnPopup(); return; }
    var id = window.__smPendingLetter;
    if(!id) return;
    var badgeOv = document.getElementById('badge-share-overlay');
    if(anyBadgeBlockingOverlayOpen() || (badgeOv && badgeOv.classList.contains('open'))) return;
    window.__smPendingLetter = null;
    try{ var u = getUserData(); if(u) forceShowDailyFirstVisitLetter(u, id); }catch(e){}
  }
  var wasSolving = false;
  wrap('gotoPage', function(orig){
    return function(){
      var r = orig.apply(this, arguments);
      var now = solving();
      if(wasSolving && !now) setTimeout(release, 650);
      wasSolving = now;
      return r;
    };
  });
  // 一問一答は gotoPage を通らずに解き始めることがあるので、答えたときにも状態を拾う
  ['pickOpt','answerIchi'].forEach(function(n){
    wrap(n, function(orig){ return function(){ var r = orig.apply(this, arguments); wasSolving = wasSolving || solving(); return r; }; });
  });
})();
"""


# 全分野サイト共通の使いやすさの修正（subsites/_shared/fixes.js）。学習アプリの JavaScript の末尾に足す
_SHARED_FIXES_JS = (Path(__file__).resolve().parent.parent / "subsites" / "_shared" / "fixes.js").read_text(encoding="utf-8")


def patch_support_letter(js: str) -> str:
    if js.count(_LETTER_OLD) != 1:
        raise SystemExit("応援レターの自動表示の差し替え対象が1か所ではありません")
    return js.replace(_LETTER_OLD, _LETTER_NEW) + _LETTER_HOOK


def externalize_index(dist: Path, page: str = "index.html") -> list[str]:
    """dist/index.html の大きな <style>・<script> を外部ファイルに出す。出したファイルの住所の一覧を返す。"""
    # 出力先は必ず --out の中（dist/assets/）。--out をどこにしても同じ結果になり、
    # dist ごと作り直されるので古いファイルも溜まらない
    out_dir, href_prefix = dist / "assets", "assets/"
    idx = dist / page
    s = idx.read_text(encoding="utf-8")
    comments = [(m.start(), m.end()) for m in re.finditer(r"<!--.*?-->", s, flags=re.S)]

    def in_comment(pos: int) -> bool:
        return any(a <= pos < b for a, b in comments)

    out: list[str] = []
    pieces: list[str] = []
    last = 0
    deferred = False
    patched_letter = False
    for m in re.finditer(r"<(script|style)>(.*?)</\1>", s, flags=re.S):
        if in_comment(m.start()):
            continue
        kind, body = m.group(1), m.group(2)
        size = len(body.encode("utf-8"))
        if kind == "style":
            if size < MIN_STYLE_BYTES:
                continue
            name = _write_asset(out_dir, body, "css")
            tag = f'<link rel="stylesheet" href="{href_prefix}{name}">'
        else:
            if size < MIN_SCRIPT_BYTES and not (deferred and not _ASSIGN_ONLY.match(body)):
                continue
            body = _READY_CHECK.sub(_READY_REPLACED, body)
            if _LETTER_OLD in body:
                body = patch_support_letter(body) + _SHARED_FIXES_JS
                patched_letter = True
            name = _write_asset(out_dir, body, "js")
            tag = f'<script defer src="{href_prefix}{name}"></script>'
            if not deferred:
                deferred = True
                tag = DOM_READY_FLAG + "\n" + tag
        pieces.append(s[last:m.start()])
        pieces.append(tag)
        last = m.end()
        out.append(href_prefix + name)
    if not out:
        return out
    pieces.append(s[last:])
    t = "".join(pieces)
    t = _keep_defer_order(t, href_prefix)

    # defer にしたスクリプトより後ろに、すぐ実行される外部スクリプト（defer・async なし）があると順番が変わるので止める
    first_defer_at = t.find(DOM_READY_FLAG)
    if first_defer_at >= 0:
        for sm in re.finditer(r"<script\b[^>]*\bsrc=[^>]*>", t[first_defer_at:]):
            attrs = sm.group(0)
            if not re.search(r"\b(?:defer|async)\b", attrs) and 'type="application/ld+json"' not in attrs:
                raise SystemExit(f"{idx}: defer にしたスクリプトの後ろに同期読み込みのスクリプトがあります: {attrs}")
    idx.write_text(t, encoding="utf-8")

    if not patched_letter:
        raise SystemExit(f"{idx}: 応援レターの自動表示の差し替え対象が見つかりません")
    _add_to_service_worker(dist, out)
    return out


def _keep_defer_order(t: str, href_prefix: str) -> str:
    """もとから defer だったスクリプト（問題データ exam-site-data-*.js など）は、書き込みのスクリプトがすべて
    実行された後に実行されていた。外に出したスクリプトも defer になるので、もとの defer のスクリプトのうち
    外に出したものより前にあるものを、外に出した最後のスクリプトの直後へ移し、実行の順番をもとと同じにする。"""
    ours = [m for m in re.finditer(r'<script defer src="([^"]+)"></script>', t) if m.group(1).startswith(href_prefix + "app-")]
    if not ours:
        return t
    last_end = ours[-1].end()
    moved = []
    for m in re.finditer(r'<script defer src="([^"]+)"></script>\n?', t[:last_end]):
        if not m.group(1).startswith(href_prefix + "app-"):
            moved.append(m)
    if not moved:
        return t
    head = t[:last_end]
    for m in reversed(moved):
        head = head[: m.start()] + head[m.end():]
    return head + "\n" + "\n".join(m.group(0).rstrip("\n") for m in moved) + t[last_end:]


def _add_to_service_worker(dist: Path, urls: list[str]) -> None:
    """PWA の Service Worker（sw.js）の事前キャッシュ一覧に足し、キャッシュ名を中身から決め直す。"""
    sw = dist / "sw.js"
    if not sw.exists():
        return
    t = sw.read_text(encoding="utf-8")
    m = re.search(r"const CORE = \[(.*?)\];", t, flags=re.S)
    if not m:
        raise SystemExit(f"{sw}: 事前キャッシュの一覧（const CORE）が見つかりません")
    # dist/ に出したとき（確認用）は basePath なしの相対住所になるので、sw.js の住所に合わせる
    base = ""
    first = re.search(r"[\"'](/[^\"']*?/)[\"']", m.group(1))
    if first and not urls[0].startswith("/"):
        base = first.group(1)
    add = [u if u.startswith("/") else base + u for u in urls]
    items = m.group(1).rstrip()
    new_items = items + "".join(f', "{u}"' for u in add if f'"{u}"' not in items)
    t = t[: m.start(1)] + new_items + t[m.end(1):]
    cm = re.search(r"const CACHE = '([^']*-)[^'-]*';", t)
    if not cm:
        raise SystemExit(f"{sw}: キャッシュ名（const CACHE）が見つかりません")
    key = hashlib.md5(t.encode("utf-8")).hexdigest()[:10]
    t = t[: cm.start()] + f"const CACHE = '{cm.group(1)}{key}';" + t[cm.end():]
    sw.write_text(t, encoding="utf-8")
