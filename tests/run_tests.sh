#!/usr/bin/env bash
# tests/run_tests.sh — tests/ 的统一入口。
#
# 三类测试各自独立成进程，谁也不影响谁：
#   py   204 个 test_*.py   （unittest 或脚本式 assert，逐文件跑）
#   cpp   85 个 test_*.cpp  （编译后执行，含 legacy Mode H oracle）
#   js    30 个 test_*.js   （浏览器 harness，需要 node + playwright）
#
# 用法：
#   ./tests/run_tests.sh                 # 只跑 py（默认，真正的回归面）
#   ./tests/run_tests.sh --py --cpp      # py + cpp
#   ./tests/run_tests.sh --cpp -k mode_h # 只跑 cpp 里名字含 mode_h 的
#   ./tests/run_tests.sh -j 8 -q         # 8 路并行、少打印
#   ./tests/run_tests.sh --py --cpp -k r79 -q    # 只跑名字含 r79 的，安静模式

# 退出码：0 全过；1 有失败；2 参数错误。
set -uo pipefail
cd "$(dirname "$0")/.." || exit 2

JOBS=1
RUN_PY=0
RUN_CPP=0
RUN_JS=0
FILTER=""
QUIET=0

usage() {
  sed -n '2,16p' "$0" | sed 's/^# \{0,1\}//'
}

while [ $# -gt 0 ]; do
  case "$1" in
    --py) RUN_PY=1 ;;
    --cpp) RUN_CPP=1 ;;
    --js) RUN_JS=1 ;;
    -j|--jobs) JOBS="${2:-1}"; shift ;;
    -k|--filter) FILTER="${2:-}"; shift ;;
    -q|--quiet) QUIET=1 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "未知参数：$1（-h 看用法）" >&2; exit 2 ;;
  esac
  shift
done
[ $((RUN_PY + RUN_CPP + RUN_JS)) -eq 0 ] && RUN_PY=1

# 有 venv 就用它：dashboard 相关测试要 zopfli
PY=python3
[ -x venv/bin/python3 ] && PY=venv/bin/python3
CC="${CXX:-c++}"
LOGDIR="${TMPDIR:-/tmp}"; LOGDIR="${LOGDIR%/}/t2can-tests.$$"
RESULTS="$LOGDIR/results.txt"
mkdir -p "$LOGDIR" || exit 2
: > "$RESULTS"

should_run() {
  [ -z "$FILTER" ] && return 0
  case "$(basename "$1")" in *"$FILTER"*) return 0 ;; esac
  return 1
}

run_one() {
  kind="$1"; f="$2"; base="$(basename "$f")"
  log="$LOGDIR/$kind-$base.log"
  status=1
  case "$kind" in
    py)
      "$PY" "$f" >"$log" 2>&1; status=$?
      ;;
    cpp)
      bin="$LOGDIR/${base%.cpp}.bin"
      "$CC" -std=c++17 -O0 -Itests -I. -Itests/fixtures/mode_h_legacy "$f" -o "$bin" >"$log" 2>&1
      status=$?
      if [ $status -eq 0 ]; then "$bin" >>"$log" 2>&1; status=$?; fi
      ;;
    js)
      node "$f" >"$log" 2>&1; status=$?
      ;;
  esac
  if [ $status -eq 0 ]; then
    printf 'PASS\t%s\t%s\n' "$kind" "$f" >>"$RESULTS"
  else
    printf 'FAIL\t%s\t%s\n' "$kind" "$f" >>"$RESULTS"
  fi
}
export -f run_one should_run
export PY CC LOGDIR RESULTS FILTER

run_group() {
  kind="$1"; pattern="$2"
  list=$(ls tests/$pattern 2>/dev/null | grep -v '^$')
  [ -z "$list" ] && return 0
  printf '%s\n' "$list" | xargs -P "$JOBS" -I{} bash -c 'should_run "$1" && run_one "$2" "$1"' _ {} "$kind"
}

start=$(date +%s)
if [ "$RUN_PY" = 1 ]; then
  [ "$QUIET" = 1 ] || echo "== py =="
  run_group py 'test_*.py'
fi
if [ "$RUN_CPP" = 1 ]; then
  [ "$QUIET" = 1 ] || echo "== cpp =="
  run_group cpp 'test_*.cpp'
fi
if [ "$RUN_JS" = 1 ]; then
  if node -e 'require("playwright")' >/dev/null 2>&1; then
    [ "$QUIET" = 1 ] || echo "== js =="
    run_group js 'test_*.js'
  else
    echo "跳过 js：缺 playwright（cd tests && npm i playwright 后可用）" >&2
  fi
fi
elapsed=$(( $(date +%s) - start ))

total=$(wc -l <"$RESULTS" | tr -d ' ')
failed=$(grep -c '^FAIL' "$RESULTS" 2>/dev/null || true)
[ -z "${failed:-}" ] && failed=0
passed=$((total - failed))

if [ "${failed}" -gt 0 ]; then
  echo
  echo "-- 失败 --"
  grep '^FAIL' "$RESULTS" | cut -f3 | sort | sed 's|^tests/|  |'
fi

echo
echo "通过 ${passed} / 共 ${total}，用时 ${elapsed}s；日志：${LOGDIR}"
[ "${failed}" -eq 0 ] || exit 1
