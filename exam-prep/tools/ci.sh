#!/usr/bin/env bash
# exam-prep の自動検査（GitHub Actions の exam-prep.yml から呼ぶ。手元でも同じものを実行できる）
#   1) 問題データの再生成結果が、コミットされた CSV と一致すること（生成元と出力のずれ防止）
#   2) 全サイトがビルドでき、エンジンの検証（validate_site_integration）が通ること
#   3) ビルド結果に複製元（メンタルヘルスマスター）の固有語・ID が残っていないこと
#   4) published=true のサイトは公開前検査（build.py --as-published）にも通ること
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
PY="${PYTHON:-python3}"

echo "== 1) 問題データの再生成"
snap="$(mktemp -d)"
cp -a exam-prep/sites "$snap/sites"
for gen in exam-prep/sources/*/make_*.py; do
  [ -f "$gen" ] || continue
  "$PY" "$gen"
done
if ! diff -r "$snap/sites" exam-prep/sites >/dev/null; then
  diff -r "$snap/sites" exam-prep/sites | head -20 >&2 || true
  echo "NG: 生成元（exam-prep/sources）から作り直した問題データが、置かれているものと違います。" >&2
  echo "    python3 exam-prep/sources/<id>/make_*.py を実行して結果をコミットしてください。" >&2
  rm -rf "$snap"
  exit 1
fi
rm -rf "$snap"

echo "== 2) 全サイトのビルド"
"$PY" exam-prep/tools/build.py --all

echo "== 3) 固有語の検査"
status=0
for d in exam-prep/dist/*/; do
  "$PY" exam-prep/tools/check_leaks.py "$d" || status=1
done
[ "$status" -eq 0 ] || { echo "NG: 複製元の固有語が残っています" >&2; exit 1; }

echo "== 4) 公開中サイトの公開前検査"
for cfg in exam-prep/sites/*/site-config.json; do
  id="$(basename "$(dirname "$cfg")")"
  case "$id" in _*) continue ;; esac
  if "$PY" -c "import json,sys; sys.exit(0 if (json.load(open('$cfg',encoding='utf-8')).get('prepSite') or {}).get('published') else 1)"; then
    "$PY" exam-prep/tools/build.py "$id" --as-published
  else
    echo "$id: 未公開（公開前検査は省略。確認するには build.py $id --as-published）"
  fi
done
echo "OK"
