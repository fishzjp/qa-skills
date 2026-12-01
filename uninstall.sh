#!/usr/bin/env bash
# uninstall.sh — 卸载 install.sh 安装的 qa-skills
#
# 用法：
#   ./uninstall.sh --target <目录>    卸载指定目录下的 qa-skills
#   ./uninstall.sh                    交互选择（同 install 的检测逻辑）
#   ./uninstall.sh --auto             自动选择第一个检测到的安装目录（归属校验与确认逻辑不变）
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
# 安装单元清单与 install.sh 同一真相源：skills/ 下凡含 SKILL.md 的目录（含 core/）
SKILL_DIRS=()
for d in "$REPO_ROOT"/skills/*/; do
  [ -f "${d}SKILL.md" ] && SKILL_DIRS+=("$(basename "$d")")
done
# skills/ 缺失/为空时宁可报错也不静默只删 VERSION 就报成功
[ "${#SKILL_DIRS[@]}" -ge 1 ] || {
  echo "❌ 未在 $(basename "$REPO_ROOT")/skills/ 下识别到任何安装单元（目录缺失或为空），无法确定卸载清单。" >&2
  exit 1
}
SRC_ROOT="$REPO_ROOT/skills"

# 归属指纹只认 frontmatter（文件首对 --- 之间），与 install.sh / verify_install.py 同口径：
#   新形态（0.10.1 起）：name 与目录名一致 + metadata 下两空格缩进的 publisher: fishzjp/qa-skills
#   老形态（≤0.10.0 的安装）：顶层 `slug: <目录名>`
# 不能只认 name：第三方同名 skill（name 恰好也叫 qa）没有 publisher 行，不能被当成本框架单元整体替换
# （此前对整个 SKILL.md 做 grep 的版本就这样吞掉过正文含 `slug: qa` 的第三方目录，2026-11-30 实测）
frontmatter_owns() {  # $1=单元目录名  $2=SKILL.md 路径
  awk -v name="name: $1" -v publisher="  publisher: fishzjp/qa-skills" -v legacy="slug: $1" '
    NR == 1 { if ($0 != "---") exit 1; fm = 1; next }
    fm && $0 == "---" { exit 1 }
    fm && $0 == legacy { ok = 1; exit }
    fm && $0 == name { named = 1 }
    fm && $0 == "metadata:" { meta = 1; next }
    fm && meta && $0 == publisher { published = 1 }
    fm && meta && !/^ / { meta = 0 }
    fm && named && published { ok = 1; exit }
    END { exit !ok }' "$2" 2>/dev/null
}

usage() { sed -n '2,7p' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-1}"; }

TARGET="" AUTO=false
while [ $# -gt 0 ]; do
  case "$1" in
    --target) TARGET="${2:?--target 需要一个目录参数}"; shift 2 ;;
    --auto) AUTO=true; shift ;;
    -h|--help) usage 0 ;;
    *) echo "未知参数: $1" >&2; usage ;;
  esac
done

if [ -z "$TARGET" ]; then
  # 与 install 检测口径对称：qa / core / 版本标记任一存在即视为装过（防"删了 qa 留下其余"后无法卸载）
  installed_in() { [ -d "$1/qa" ] || [ -d "$1/core" ] || [ -f "$1/qa-skills.VERSION" ]; }
  cands=()
  installed_in "$HOME/.agents/skills" && cands+=("$HOME/.agents/skills")
  installed_in "$HOME/.claude/skills" && cands+=("$HOME/.claude/skills")
  installed_in "$HOME/.codex/skills" && cands+=("$HOME/.codex/skills")
  installed_in "$HOME/.dsh/skills" && cands+=("$HOME/.dsh/skills")
  installed_in "$REPO_ROOT/.claude/skills" && cands+=("$REPO_ROOT/.claude/skills")
  if [ "${#cands[@]}" -eq 0 ]; then echo "未发现已安装的 qa-skills。"; exit 0; fi
  if [ "${#cands[@]}" -eq 1 ]; then TARGET="${cands[0]}"; elif $AUTO; then
    TARGET="${cands[0]}"
    echo "--auto：选择第一个检测到的安装目录 $TARGET"
  else
    echo "检测到多处安装，选择要卸载的："
    i=1; for c in "${cands[@]}"; do echo "  $i) $c"; i=$((i + 1)); done
    read -r -p "序号 [1]: " idx || idx=""; idx="${idx:-1}"
    case "$idx" in ''|*[!0-9]*) echo "无效序号: $idx" >&2; exit 1 ;; esac
    if [ "$idx" -lt 1 ] || [ "$idx" -gt "${#cands[@]}" ]; then
      echo "序号超出范围: ${idx}（可选 1-${#cands[@]}）" >&2; exit 1
    fi
    TARGET="${cands[$((idx - 1))]}"
  fi
fi

[ -d "$TARGET" ] || { echo "❌ 目录不存在: $TARGET" >&2; exit 1; }

# 防自毁：目标是本仓库 skills/ 源目录（或其内）时直接拒绝（pwd -P 解析 symlink 物理路径，与 install.sh 同口径）
TARGET_ABS="$(cd "$TARGET" && pwd -P)"
case "$TARGET_ABS" in
  "$SRC_ROOT"|"$SRC_ROOT"/*)
    echo "❌ 拒绝：目标目录是本仓库的 skills/ 源目录。" >&2; exit 1 ;;
esac

# 防误删：显式 --target 且目录内无版本标识时要求确认（交互检测路径已由 installed_in 把关）
if [ ! -f "$TARGET/qa-skills.VERSION" ]; then
  echo "注意：${TARGET} 下未发现 qa-skills.VERSION 版本标识（手动 cp 安装，或该目录本就不含 qa-skills）。"
  echo "将移除以下同名目录（存在且通过归属校验时）：${SKILL_DIRS[*]}"
  read -r -p "继续卸载? [y/N] " ans || ans=""
  case "${ans:-N}" in [yY]) ;; *) echo "已取消。"; exit 0 ;; esac
fi

# Share the installer's lock so an uninstall cannot race an upgrade.
LOCK_DIR="$TARGET/.qa-skills.lock"
mkdir "$LOCK_DIR" 2>/dev/null || {
  echo "❌ Another install/uninstall is running, or recovery is required: $LOCK_DIR" >&2
  exit 1
}
cleanup_lock() { rm -f "$LOCK_DIR/pid"; rmdir "$LOCK_DIR"; }
trap cleanup_lock EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM
printf '%s\n' "$$" > "$LOCK_DIR/pid"

echo "将从 $TARGET 卸载："
removed=0 skipped=0
for d in "${SKILL_DIRS[@]}"; do
  [ -e "$TARGET/$d" ] || [ -L "$TARGET/$d" ] || continue
  # 防误删：确认是我们装的（软链指向本仓库，或目录里有 SKILL.md/为 core）
  if [ -L "$TARGET/$d" ]; then
    [ "$(readlink "$TARGET/$d")" = "$SRC_ROOT/$d" ] || { echo "  跳过 ${d}（软链不指向本仓库）"; skipped=$((skipped + 1)); continue; }
  elif [ "$d" = "core" ]; then
    # 用本框架特有文件指纹识别，防误删同名无关目录：通用名两件缺一不可，
    # 且需含框架独创命名（test-type-matrix / clarify-pattern）至少其一
    if [ ! -f "$TARGET/$d/evidence.md" ] || [ ! -f "$TARGET/$d/report-template.md" ] \
       || { [ ! -f "$TARGET/$d/test-type-matrix.md" ] && [ ! -f "$TARGET/$d/clarify-pattern.md" ]; }; then
      echo "  跳过 ${d}（非本框架 core 目录）"; skipped=$((skipped + 1)); continue
    fi
  elif [ -f "$TARGET/$d/SKILL.md" ] && frontmatter_owns "$d" "$TARGET/$d/SKILL.md"; then
    : # 本框架 skill（归属指纹与 install.sh / verify_install.py 的判定一致）
  else
    echo "  跳过 ${d}（非本框架 skill 目录）"; skipped=$((skipped + 1)); continue
  fi
  rm -rf "$TARGET/$d"; echo "  移除 $d"; removed=$((removed + 1))
done
[ -f "$TARGET/qa-skills.VERSION" ] && rm -f "$TARGET/qa-skills.VERSION"
# 跳过的目录不是"卸载成功"的一部分：全跳过时报失败（--link 安装后仓库被移动 / 改名时，
# 14 个软链全部"不指向本仓库"，此前仍打印「卸载完成」exit 0，VERSION 却已删除）
if [ "$removed" -eq 0 ]; then
  echo "❌ 没有移除任何单元（跳过 ${skipped} 个未通过归属校验的同名目录，均未改动）。" >&2
  echo "   软链安装后仓库被移动或改名时会出现这种情况：请从原仓库路径运行，或手动核对后删除。" >&2
  exit 1
fi
if [ "$skipped" -gt 0 ]; then
  echo "⚠️  跳过 ${skipped} 个未通过归属校验的同名目录（未改动），请核对是否为其他来源的安装。"
fi
echo "✅ 卸载完成（移除 ${removed} 个单元；其余 skill 未动）"