#!/usr/bin/env python3
"""Bug 条目校验器（bug-analysis 产出）——把 Bug 条目的字段与定级纪律变成可判定的门。

背景：`core/report-template.md` §3 规定 Bug 条目 13 个字段（8 基础 + 5 扩展=bug-analysis
的填写范围），`bug-analysis/SKILL.md` 另有硬纪律：根因必须标 status（Inference / Verified，
不得把推断当事实）、严重程度用 S0/S1/S2（P 系是用例优先级，不得混用）、证据标 E0–E4。
此前**没有任何脚本校验**这些——人读时"看起来专业"，机器侧无从判定。

用法：
    python3 bug_entry_check.py Bug条目_2026-11-09.md [--json]

检查项（E = 错误，阻断定稿；W = 告警，需人工确认）：
    E1  缺必填字段（8 基础 + 5 扩展，见 REPORT_FIELDS）——按条目逐条判：文件里有多个 Bug 条目
        （`### BUG-{序号}: …`）时各条自检，诊断句尾标注条目编号
    E2  严重程度为空、未用 S0/S1/S2、或定级位不唯一（`S2/P0` 这类把用例优先级写进定级）
    E3  根因分析未标 status: Inference / Verified（推断当事实是本 skill 头号红线）
    E4  状态证据收据（report-template §3 状态行口径）：状态值须在封闭词表内；已修复待验证须填
        非负整数的「复验轮次」；已验证关闭 / 不予修复须在状态值后附依据——关掉的 Bug 必须说得出
        凭什么关的，"缺证据不得输出完整通过结论"
    W1  证据或根因分析里没有 E0–E4 证据等级
    W2  根因分析没有 `文件:行` 定位（只给现象不给分叉点）
    W3  修复建议写成完整补丁（≥3 行代码围栏 or 出现 def/class/函数体块）——越界替开发写代码
    W4  回归建议既无 TC 编号也无场景描述
    W5  严重程度的解释性文字里出现 P 系字样（两套体系混写易被误读）

退出码：0 = 无错误（告警不算失败）；1 = 有错误。
"""
import argparse
import json
import re
import sys
from pathlib import Path

# 8 基础 + 5 扩展（report-template §3）
BASE_FIELDS = ["严重程度", "状态", "发现方式", "复现步骤", "预期行为", "实际行为", "证据", "环境"]
BUG_STATUSES = {"新建", "已修复待验证", "已验证关闭", "不予修复"}   # report-template §3 状态行的封闭词表
EXT_FIELDS = ["根因分析", "影响范围", "Severity 依据", "修复建议", "回归建议"]
REPORT_FIELDS = BASE_FIELDS + EXT_FIELDS

# 字段名后可能带括注（真实产物：`- **修复建议**（方向，不写补丁）：`）——
# 第一版要求 name 后直接冒号，对真实产物误报 E1（新闸门必须先用真实产物自测）
FIELD_RE = re.compile(r"^[ \t]*[-*][ \t]*\*\*([^*\n]+?)\*\*[ \t]*(?:[（(][^）)\n]*[）)])?[ \t]*[:：]", re.M)
S_LEVEL_RE = re.compile(r"\bS[0-2]\b")
P_LEVEL_RE = re.compile(r"\bP[0-2]\b")
STATUS_RE = re.compile(r"status\s*[:：]\s*(Inference|Verified)", re.I)
EVID_RE = re.compile(r"\bE[0-4]\b")
FILE_LINE_RE = re.compile(r"[\w./-]+\.(?:py|js|ts|tsx|jsx|go|java|rb|php|sql|yaml|yml|json):\d+")
CODE_FENCE_RE = re.compile(r"```[a-zA-Z]*\n(.*?)```", re.S)
CODE_DEF_RE = re.compile(r"(?m)^\s*(?:def|class|function|public|private|impl|func)\s+\w+")


def _field_text(text, name):
    """取某字段的值：到**同级或更浅缩进**的下一个字段行为止。

    真实产物的扩展字段是嵌套列表（`- **根因分析**：\n  - **Root Cause**（status: …）…`），
    第一版"遇到任何加粗字段就截断"会把子条目当新字段，导致根因内容为空 → E3/W1/W2 全误报
    （新闸门必须用真实产物自测——本轮实测教训）。
    """
    lines = text.split("\n")
    for i, line in enumerate(lines):
        m = re.match(rf"^([ \t]*)[-*][ \t]*\*\*{re.escape(name)}\*\*[ \t]*(?:[（(][^）)]*[）)])?[ \t]*[:：][ \t]*(.*)$", line)
        if not m:
            continue
        indent = len(m.group(1).expandtabs(4))
        body = [m.group(2)]
        for nxt in lines[i + 1:]:
            if not nxt.strip():
                body.append("")
                continue
            cur_indent = len(nxt) - len(nxt.lstrip())
            is_field = re.match(r"^[ \t]*[-*][ \t]*\*\*[^*\n]+\*\*[ \t]*(?:[（(][^）)]*[）)])?[ \t]*[:：]", nxt)
            if is_field and cur_indent <= indent:
                break
            if re.match(r"^#{1,6}\s", nxt) and cur_indent <= indent:
                break
            body.append(nxt)
        return "\n".join(body)
    return None


def check(text):
    """逐条校验。文件里有多个 Bug 条目时各条自检——此前把全文字段汇总成一张表、字段值只取
    首次出现，第二条起的条目缺字段或定级非法都能借第一条的字段蒙混过关（Devin 评审 PR #14）。"""
    all_errors, all_warnings = [], []
    for rid, segment in split_records(text):
        errors, warnings = _check_record(segment)
        tag = f"（条目 BUG-{rid}）" if rid else ""
        all_errors.extend(e + tag for e in errors)
        all_warnings.extend(w + tag for w in warnings)
    return all_errors, all_warnings


# Bug 条目标题：report-template §3 的 `### BUG-{序号}: {简要描述}`；真实产物的层级与标点不统一
# （`# BUG-2077 根因分析报告`、`### BUG-2077：…`），故只要求标题文本以 BUG-数字 开头
BUG_HEAD_RE = re.compile(r"^#{1,6}\s*BUG[-‐‑]?\s*(\d+)\b")


def split_records(text):
    """按 Bug 条目标题把文件拆成 [(条目序号, 该条文本)]。

    没有条目标题 → 整份文本算一条（单条目文件，或未按模板写的自由报告——由 E1 报缺字段）。
    首个条目标题之前已有字段标签的内容算一条无编号条目；一级标题的纯前言段（自身没有任何
    字段、其后另有条目）不是条目。
    """
    lines = text.split("\n")
    heads = [(i, m.group(1)) for i, ln in enumerate(lines) if (m := BUG_HEAD_RE.match(ln))]
    if not heads:
        return [(None, text)]
    records = []
    preamble = "\n".join(lines[:heads[0][0]])
    if FIELD_RE.search(preamble):
        records.append((None, preamble))
    bounds = [i for i, _ in heads] + [len(lines)]
    records += [(rid, "\n".join(lines[start:end])) for (start, rid), end in zip(heads, bounds[1:])]
    entries = [r for r in records
               if not (r[1].lstrip().startswith("# ") and not FIELD_RE.search(r[1]))]
    return entries or records


def _check_record(text):
    errors, warnings = [], []
    present = set(FIELD_RE.findall(text))
    missing = [f for f in REPORT_FIELDS if f not in present]
    if missing:
        errors.append("E1 Bug 条目缺字段：" + "、".join(missing) +
                      f"（共 {len(REPORT_FIELDS)} 项：8 基础 + 5 扩展，见 core/report-template.md §3）")

    sev = (_field_text(text, "严重程度") or "").strip()
    if "严重程度" not in present:
        pass  # 连字段标签都没有：已由 E1 报缺字段，不重复报
    elif not sev:
        # 标签在、值为空：此前被 `if sev.strip()` 整体跳过而放行（Devin 评审 PR #14）
        errors.append("E2 严重程度为空——须填 S0 / S1 / S2 之一（缺陷影响等级，定级规则见 bug-analysis 第 4 步）")
    elif not S_LEVEL_RE.search(sev):
        errors.append(f"E2 严重程度未用 S0/S1/S2：{sev[:50]}")
    else:
        # 定级位（括号 / 破折号之前的头部）必须恰好是一个 S 系值：`S2/P0` 这类把用例优先级写进
        # 定级的混写是错误；定级位是文字时（如「高（S1）」）看整个值是否恰好一个 S 系、无 P 系
        head = re.split(r"[（(—\n]", sev, 1)[0]
        head_s, head_p = S_LEVEL_RE.findall(head), P_LEVEL_RE.findall(head)
        unambiguous = ((len(head_s) == 1 and not head_p) if (head_s or head_p) else
                       (len(S_LEVEL_RE.findall(sev)) == 1 and not P_LEVEL_RE.search(sev)))
        if not unambiguous:
            errors.append(f"E2 严重程度定级不唯一：{sev[:50]}——只能取 S0 / S1 / S2 之一；"
                          "P 系是用例优先级，不得混入缺陷定级")
        elif P_LEVEL_RE.search(sev) and not re.search(r"P[0-2]\s*是.*用例优先级|口径消歧|不混用", sev):
            warnings.append("W5 严重程度里同时出现 P 系字样——注意 S 系（缺陷）与 P 系（用例优先级）"
                            "是两套体系，混写易被误读")

    # E4 状态证据收据：只看状态行的同一行值；依据 = 状态词之后的非标点文字（括注 / 破折号 / 冒号后）
    status_field = _field_text(text, "状态")
    if status_field is not None:
        status = status_field.split("\n")[0].strip()
        head = re.split(r"[（(—\n：:]", status, 1)[0].strip()
        rest = status[len(head):] if status.startswith(head) else ""
        has_note = bool(re.sub(r"[（）()—\-\s:：,，。/]", "", rest))
        rounds = _field_text(text, "复验轮次")
        rounds_value = rounds.split("\n")[0].strip() if rounds else ""
        if head not in BUG_STATUSES:
            errors.append(f"E4 状态值 '{head[:20]}' 不在 新建 / 已修复待验证 / 已验证关闭 / 不予修复——"
                          "状态词是回归同步与聚合的键，自造写法会让 Bug 在流水线里失联")
        elif head == "已修复待验证" and not re.fullmatch(r"\d+", rounds_value):
            errors.append("E4 状态为已修复待验证但「复验轮次」缺失或不是非负整数（回归每失败一次 +1）——"
                          "没有轮次分不清首次待验证与复验失败")
        elif head == "不予修复" and not has_note:
            errors.append("E4 状态为不予修复但未附依据（模板写法：不予修复（附依据））——裁决不修是重大裁量，须留痕")
        elif head == "已验证关闭" and not has_note:
            errors.append("E4 状态为已验证关闭但未附验证依据（回归清单 / 用例编号）——没有依据的关闭等于口头闭环")

    root = _field_text(text, "根因分析")
    if root is not None:
        # 只在 Root Cause 行本身认 status 标注：字段内别处出现"可升级为 Verified"这类
        # 散文提及不算标注（实测漏洞：删掉标注后仍因散文里的 Verified 判通过）
        # 优先找 Root Cause 行（status 标注应挂在那里）；没有该行时才回退到"根因："
        root_cause_line = ""
        for ln in root.split("\n"):
            if re.search(r"Root\s*Cause", ln, re.I):
                root_cause_line = ln
                break
        if not root_cause_line:
            for ln in root.split("\n"):
                if re.search(r"根因\s*[:：]", ln):
                    root_cause_line = ln
                    break
        if not STATUS_RE.search(root_cause_line):
            errors.append("E3 根因分析未标 status: Inference / Verified——"
                          "读代码推断与已复现验证必须区分，不得把推断当事实")
        if not EVID_RE.search(root):
            warnings.append("W1 根因分析里没有 E0–E4 证据等级（证据分级见 core/evidence.md）")
        ev = _field_text(text, "证据") or ""
        if not EVID_RE.search(ev):
            warnings.append("W1 「证据」字段没有 E0–E4 证据等级")
        if not FILE_LINE_RE.search(root):
            warnings.append("W2 根因分析没有 `文件:行` 定位——追到行为与预期的分叉点是本 skill 的交付判据")

    fix = _field_text(text, "修复建议")
    if fix is not None and fix.strip():
        heavy = [b for b in CODE_FENCE_RE.findall(fix) if len(b.strip().splitlines()) >= 3]
        if heavy or CODE_DEF_RE.search(fix):
            warnings.append("W3 修复建议出现成段代码/函数定义——本 skill 只给修复方向，"
                            "不越界替开发写补丁")

    reg = _field_text(text, "回归建议")
    if reg is not None and reg.strip():
        if not (re.search(r"TC-\d+-\d+", reg) or re.search(r"场景|路径|用例", reg)):
            warnings.append("W4 回归建议既无 TC 编号也无场景描述——修复后无法落地验证")
    return errors, warnings


def main(argv=None):
    ap = argparse.ArgumentParser(description="Bug 条目校验（bug-analysis 产出）")
    ap.add_argument("entry", help="Bug 条目 markdown")
    ap.add_argument("--json", action="store_true", help="机读输出")
    args = ap.parse_args(argv)
    p = Path(args.entry)
    if not p.is_file():
        print(f"错误: 文件不存在 {p}", file=sys.stderr)
        return 1
    try:
        text = p.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        print(f"错误: 非 UTF-8 编码（{p}）", file=sys.stderr)
        return 1
    errors, warnings = check(text)
    if args.json:
        print(json.dumps({"ok": not errors, "errors": errors, "warnings": warnings},
                         ensure_ascii=False, indent=1))
    else:
        print(f"Bug 条目检查 — {p}")
        for w in warnings:
            print(f"  W  {w}")
        for e in errors:
            print(f"  E  {e}")
        print(("✅ Bug 条目字段与纪律通过" if not errors else
               f"✗ {len(errors)} 个错误（补字段/改定级后才能定稿）") + f": {p.name}")
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
