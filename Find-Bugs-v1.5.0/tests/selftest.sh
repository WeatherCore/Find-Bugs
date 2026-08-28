#!/usr/bin/env bash
# selftest.sh — Find-Bugs 技能真实使用路径自检入口
#
# 用途：技能加载/部署后一键验证解析器与回归测试是否全绿。
#       输出末尾的 "Ran N tests ... OK" 汇总行作为可视信号。
#
# 运行：bash tests/selftest.sh   （或 ./tests/selftest.sh）
# 退出码：0 = 全绿；非 0 = 有失败或环境异常。
#
# 设计原则：
# - 零依赖，仅依赖 PATH 中有可用的 python3 / python / py 之一
# - 不修改任何代码，只跑测试并提取汇总
# - 兼容 Windows Git Bash / macOS / Linux

set -u

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUN_TESTS="${SCRIPT_DIR}/run_tests.py"

if [ ! -f "${RUN_TESTS}" ]; then
  echo "[selftest] FAIL: 未找到 ${RUN_TESTS}" >&2
  exit 3
fi

# Git Bash 调用 Windows 原生 python.exe 时，路径需转 Windows 格式（D:\...），
# 否则 python 会把 /d/1/... 误读成 d:\d\1\...
if command -v cygpath >/dev/null 2>&1; then
  RUN_TESTS_WIN="$(cygpath -w "${RUN_TESTS}")"
else
  RUN_TESTS_WIN="${RUN_TESTS}"
fi

# 探活选择解释器：Windows 下 python3 常是 Microsoft Store 的别名 stub
# （什么也不执行、退出码 49），必须实际能跑 import 才算可用
PY_BIN=""
for cand in python3 python py; do
  p="$(command -v "${cand}" 2>/dev/null)" || continue
  [ -n "${p}" ] || continue
  if "${p}" -c "import sys" >/dev/null 2>&1; then
    PY_BIN="${p}"
    break
  fi
done
if [ -z "${PY_BIN}" ]; then
  echo "[selftest] FAIL: PATH 中找不到可用的 python3 / python / py（Store stub 不算）" >&2
  exit 3
fi

echo "[selftest] using: ${PY_BIN}"
echo "[selftest] running: ${RUN_TESTS}"
echo "----------------------------------------"

# 只跑一遍：完整输出给用户看，汇总行从同一次输出里提取
OUTPUT="$("${PY_BIN}" "${RUN_TESTS_WIN}" -v 2>&1)"
RC=$?
echo "${OUTPUT}"
echo "----------------------------------------"

SUMMARY="$(echo "${OUTPUT}" | grep -E '^Ran [0-9]+ tests' | tail -1)"
STATUS_LINE="$(echo "${OUTPUT}" | grep -E '^(OK|FAILED)' | tail -1)"

if [ "${RC}" -eq 0 ] && echo "${STATUS_LINE}" | grep -q '^OK'; then
  echo "[selftest] PASS: ${SUMMARY} ${STATUS_LINE}"
  exit 0
else
  echo "[selftest] FAIL: rc=${RC} summary=${SUMMARY} status=${STATUS_LINE}" >&2
  exit 1
fi
