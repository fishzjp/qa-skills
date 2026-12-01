#!/usr/bin/env python3
"""探索笔记校验器（exploratory-testing 产出）——把探索笔记的结构与证据纪律变成可判定的门。

背景：`exploratory-testing/SKILL.md` 定义了六节结构与风险条目的五要素
（level / evidence / verification / confidence / status），但此前**没有任何脚本校验**。
实测代价（2026-11-09，两份同一任务的真实产物）：
- Round 17 之前：10 条风险里 **0 条**带 `verification`（该字段只写在散文里）
- Round 17 之后：10/10 —— 说明字段确实会被写，但**只靠指令、没有机器门**，
  换模型/旧产物就会漏（与 core 其它"结构化才写"的实测规律一致）

用法：
    python3 explore_note_check.py 探索笔记_主题.md [--json]

检查项（E = 错误，阻断定稿；W = 告警，需人工确认）：
    E1  六节齐备：Charter / 系统理解 / 风险清单 / 测试想法 / 发现的 Bug / 未解之谜
    E2  Charter 三要素：目标 / 范围 / 停点（或时长、时间盒）
    E3  风险清单里**没有任何**带 level 的条目（等于整份笔记没评级）
    W1  单条风险缺 verification（验证强度）——计数合并输出，避免逐条刷屏
    W2  单条风险缺 confidence 或 status
    W3  单条风险的 evidence 里没有 E0–E4 等级
    W4  测试想法为空，或条目未标归属（可直接转用例 / 需先澄清 / 需专项环境）
    W5  「发现的 Bug」节有条目但全无 Hypothesis / 未定性 / 待定性标注

退出码：0 = 无错误（告警不算失败）；1 = 有错误。
"""
import argparse
import json
import re
import sys
from pathlib import Path

SECTIONS = [
    # (节名, 标题别名)：标题键（去编号 / 空格、不分大小写）以任一别名为前缀即命中
    ("Charter", ("Charter", "本轮探索的使命")),
    ("系统理解", ("系统理解",)),
    ("风险清单", ("风险清单", "风险列表")),
    ("测试想法", ("测试想法", "测试点子")),
    ("发现的 Bug", ("发现的Bug", "发现的缺陷")),
    ("未解之谜", ("未解之谜", "待澄清")),
]
_ALIASES = dict(SECTIONS)
# 标签在粗体内可组合（实测真实产物写的是 `**时长 / 停点**：`、`**时长/停点**：`），
# 故按"该行是列表项 + 标签含关键词 + 后随冒号"判定，而不是要求标签以关键词开头——
# 第一版按开头匹配，对两份真实产物全部误报（新闸门必须先用真实产物自测）。
def _label(*keywords):
    kw = "|".join(keywords)
    return (r"[-*]\s+(?:\*\*)?[^\n:：]{0,24}?(?:" + kw + r")[^\n:：]{0,24}?(?:\*\*)?\s*[:：]")


CHARTER_PARTS = [("目标", _label("目标")),
                 ("范围", _label("范围")),
                 ("停点", _label("停点", "时长", "时间盒", "停止条件", "停点条件"))]
EVIDENCE_LEVEL_RE = re.compile(r"\bE[0-4]\b")
INSIGHT_OWNER_RE = re.compile(r"转用例|可直接转|需先澄清|需专项|归属|建议归属")
UNSETTLED_MARK_RE = re.compile(r"Hypothesis|未定性|待定性|hypothesis|待裁决", re.I)
FENCE_RE = re.compile(r"^\s*(```+|~~~+)")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
LIST_ITEM_RE = re.compile(r"^\s*(?:[-*•]|\d+[.、)])\s+\S")
# 风险条目的真实形态（归档 23 份笔记实测）：列表 / 编号行、表格行、小标题（`### R1：…`）、
# 以及无列表符号的加粗段落（`**R1**：…`）。字段与评级写在条目自己的子项里，写法也不统一——
# `level: High`、`**R1 (High)**`、`= 25 → **Critical**`、`**confidence**：high`、表格的等级列。
# 此前只认列表行、只认 `level:`，其余形态的风险既不触发 E3 也不触发 W1–W3（Devin 评审 PR #14）。
_RID = r"R\d+"
RISK_TABLE_ROW_RE = re.compile(r"^\s*\|\s*\*{0,2}\s*" + _RID + r"\b")
RISK_HEADING_RE = re.compile(r"^\s*#{3,6}\s*\*{0,2}\s*" + _RID + r"\b")
RISK_LIST_RE = re.compile(r"^\s*(?:[-*•]|\d+[.、)])\s+\*{0,2}\s*" + _RID + r"(?=[\s：:｜|）)**])")
RISK_PARA_RE = re.compile(r"^\*{1,2}\s*" + _RID + r"\s*\**\s*(?:[：:｜|（(]|\s)")
TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{2,}[\s:|-]*\|?\s*$")
LV_WORDS = r"Critical|High|Medium|Low|高|中|低|严重|致命"
# 评级写法：level 字段 / 编号后括注 / Impact×Likelihood 推导出的等级词 / 中文「等级」字段
RATING_RE = re.compile(
    r"level\**\s*[:：]|(?<!\w)" + _RID + r"\s*[（(]\s*(?:Critical|High|Medium|Low)\b"
    r"|\b(?:Critical|High|Medium|Low)\b"
    r"|(?:等级|评级|级别)\**\s*[:：]\s*\**\s*(?:" + LV_WORDS + r")", re.I)
RATING_COLUMN_RE = re.compile(r"等级|评级|级别|level|Impact\s*[×x*]\s*Likelihood|风险级", re.I)


def _outline(text):
    """真实标题行，跳过围栏代码块内的 `#` 行：[(行号, 级别, 标题)]。"""
    out, fence = [], None
    for i, ln in enumerate(text.split("\n")):
        m = FENCE_RE.match(ln)
        if m:
            marker = m.group(1)[:3]
            if fence is None:
                fence = marker
            elif ln.strip().startswith(fence):
                fence = None
            continue
        if fence:
            continue
        h = HEADING_RE.match(ln)
        if h:
            out.append((i, len(h.group(1)), h.group(2).strip()))
    return out


def _key(title):
    """标题比对键：去编号与空白、不分大小写（`## 1. Charter (探索目标)` → `charter(探索目标)`）。"""
    return re.sub(r"[\s\u3000]+", "", re.sub(r"^\d+[.、．)）]\s*", "", title)).lower()


def _section_body(text, aliases):
    """按真实标题取某节正文：标题键以任一别名为前缀；正文到下一个同级或更高级标题为止。

    此前对全文做子串查找——行内代码或散文里出现「## 未解之谜」就被当成该节存在，
    标题里带 Charter 字样还能顶替真正的 Charter 节（Devin 评审 PR #14）。
    """
    lines, outline = text.split("\n"), _outline(text)
    for idx, (start, level, title) in enumerate(outline):
        if not any(_key(title).startswith(_key(a)) for a in aliases):
            continue
        end = len(lines)
        for start2, level2, _ in outline[idx + 1:]:
            if level2 <= level:
                end = start2
                break
        return "\n".join(lines[start:end])
    return None


def _indent(ln):
    return len(ln) - len(ln.lstrip())


def _risk_entries(section):
    """风险清单节内的条目：[(条目文本, 所属表头文本或 None)]。

    条目文本含它自己的子项（缩进续行 / 小标题下的内容 / 加粗段落后的子项），
    表格行另带表头文本，供按列名判断字段是否存在。
    """
    lines = section.split("\n")[1:]   # 去掉节标题自身
    headers = [lines[i] for i in range(len(lines) - 1) if TABLE_SEP_RE.match(lines[i + 1]) and "|" in lines[i]]
    header_text = "\n".join(headers)
    entries, cur, kind, base = [], None, None, 0

    def close():
        nonlocal cur, kind
        if cur is not None:
            entries.append(cur)
        cur, kind = None, None

    for ln in lines:
        if RISK_TABLE_ROW_RE.match(ln):
            close(); cur = [ln, header_text]; kind = "table"
            continue
        if RISK_HEADING_RE.match(ln):
            close(); cur = [ln, None]; kind = "heading"
            continue
        if RISK_LIST_RE.match(ln):
            close(); cur = [ln, None]; kind = "list"; base = _indent(ln)
            continue
        if RISK_PARA_RE.match(ln):
            close(); cur = [ln, None]; kind = "para"
            continue
        if cur is None:
            continue
        if kind == "heading":
            if HEADING_RE.match(ln):      # 下一个标题（非条目）结束本条
                close()
            else:
                cur[0] += "\n" + ln
        elif kind == "list":
            if not ln.strip() or _indent(ln) > base:
                cur[0] += "\n" + ln       # 空行与缩进子项属于本条
            else:
                close()
        elif kind == "para":
            if not ln.strip() or LIST_ITEM_RE.match(ln) or _indent(ln) > 0:
                cur[0] += "\n" + ln       # 段落后的子项列表属于本条
            else:
                close()
        else:                            # 表格行：只取本行
            close()
    close()
    if entries:
        return [(t, h) for t, h in entries]
    # 风险有编号条目但不带 R 编号（`1. **权限收回存在延迟失效窗口**` + 子项）：按顶层列表项各算一条
    tops, cur2, base = [], None, None
    for ln in lines:
        if LIST_ITEM_RE.match(ln) and (base is None or _indent(ln) <= base):
            if cur2 is not None:
                tops.append((cur2, header_text))
            cur2, base = ln, _indent(ln)
        elif cur2 is not None:
            cur2 += "\n" + ln
    if cur2 is not None:
        tops.append((cur2, header_text))
    return tops


def _has(entry, names):
    """条目是否写了某字段：条目文本里 `字段名（可加粗）：`，或所在表格的表头含该列。"""
    text, header = entry
    label = r"\**\s*[:：]\s*\S"
    if any(re.search(n + label, text, re.I) for n in names):
        return True
    return bool(header and any(re.search(n, header, re.I) for n in names))


# confidence / Impact / Likelihood 是评级输入，不是评级结论：它们的取值（`confidence: high`、
# `Impact: High × Likelihood: Low`）不能算作「已评级」——先剔除再找等级词
_FACTOR_RE = re.compile(r"(?:confidence|impact|likelihood)\**\s*[:：]\s*[^\s｜|,，;；]+", re.I)


def _rated(entry):
    text, header = entry
    if RATING_RE.search(_FACTOR_RE.sub("", text)):
        return True
    # 表格：表头有评级列且该行单元格数多于「编号 + 描述」两格，视为在评级列给出了值
    return bool(header and RATING_COLUMN_RE.search(header) and text.count("|") >= 4)


def _items(section):
    return [ln for ln in (section or "").split("\n") if LIST_ITEM_RE.match(ln)]


def _unwrap_outer_fence(text):
    """整份笔记被一对围栏包住（模型把文档整体放进 ```markdown … ```）时去掉外层围栏。"""
    lines = text.split("\n")
    idx = [i for i, ln in enumerate(lines) if ln.strip()]
    if len(idx) < 2:
        return text
    first, last = lines[idx[0]].strip(), lines[idx[-1]].strip()
    m = re.match(r"^(`{3,}|~{3,})", first)
    if m and last == m.group(1)[:len(last)] and len(last) >= 3 and last[0] == m.group(1)[0]:
        return "\n".join(lines[idx[0] + 1:idx[-1]])
    return text


def check(text):
    errors, warnings = [], []
    text = _unwrap_outer_fence(text)

    # E1 六节（按真实标题判定）
    missing = [name for name, aliases in SECTIONS if _section_body(text, aliases) is None]
    if missing:
        errors.append("E1 缺节：" + "、".join(missing) +
                      "（探索笔记六节结构见 exploratory-testing SKILL.md 的 Schema）")

    # E2 Charter 三要素（复用 E1 命中的 Charter 节）
    charter = _section_body(text, _ALIASES["Charter"]) or ""
    lack = [name for name, pat in CHARTER_PARTS if not re.search(pat, charter)]
    if not charter:
        pass  # 已由 E1 报
    elif lack:
        errors.append("E2 Charter 缺要素：" + "、".join(lack) +
                      "（三要素：目标 / 范围 / 停点或时间盒）")

    # 风险条目（只在风险清单节内取；列表 / 表格 / 小标题三种形态都认）
    risks = _risk_entries(_section_body(text, _ALIASES["风险清单"]) or "")
    if risks:
        if not any(_rated(r) for r in risks):
            errors.append(f"E3 风险清单 {len(risks)} 条，全部缺 level——整份笔记等于未评级")

        no_ver = [r for r in risks if not _has(r, (r"verification", r"验证强度"))]
        no_conf = [r for r in risks if not _has(r, (r"confidence", r"置信度"))]
        no_stat = [r for r in risks if not _has(r, (r"(?<![\w-])status", r"状态"))]
        no_ev = [r for r in risks if not EVIDENCE_LEVEL_RE.search(r[0])]

        if no_ver:
            warnings.append(f"W1 {len(no_ver)}/{len(risks)} 条风险缺 verification（验证强度："
                            "已交叉验证 / 单次样本 / 未重试 / 未换身份·浏览器核实）")
        if no_conf or no_stat:
            warnings.append(f"W2 风险条目缺字段：confidence {len(no_conf)} 条、status {len(no_stat)} 条")
        if no_ev:
            warnings.append(f"W3 {len(no_ev)}/{len(risks)} 条风险的 evidence 无 E0–E4 等级")

    # W4 测试想法（列表项含编号行——此前只认 `-` / `*`，编号列表被当成空节）
    section = _section_body(text, _ALIASES["测试想法"])
    ideas = _items(section)
    if section is not None:
        if not ideas:
            warnings.append("W4 测试想法节为空——探索至少应留下可转化的候选")
        elif not any(INSIGHT_OWNER_RE.search(ln) for ln in ideas):
            warnings.append("W4 测试想法未标归属（可直接转用例 / 需先澄清 / 需专项环境）")

    # W5 发现的 Bug 定性
    section = _section_body(text, _ALIASES["发现的 Bug"])
    bugs = _items(section)
    if section is not None:
        if bugs and not any(UNSETTLED_MARK_RE.search(ln) for ln in bugs):
            warnings.append("W5 「发现的 Bug」有条目但全无 Hypothesis / 未定性标注"
                            "——未定性缺陷不得写成已确认结论")
    return errors, warnings


def main(argv=None):
    ap = argparse.ArgumentParser(description="探索笔记校验（exploratory-testing 产出）")
    ap.add_argument("note", help="探索笔记 markdown")
    ap.add_argument("--json", action="store_true", help="机读输出")
    args = ap.parse_args(argv)
    p = Path(args.note)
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
        print(f"探索笔记检查 — {p}")
        for w in warnings:
            print(f"  W  {w}")
        for e in errors:
            print(f"  E  {e}")
        print(("✅ 探索笔记结构通过" if not errors else
               f"✗ {len(errors)} 个错误（结构不完整，定稿前须补齐）") + f": {p.name}")
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
