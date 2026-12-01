#!/usr/bin/env python3
"""Benchmark 确定性模式运行器——不依赖外部模型通道。

接受"已有产物文件"作为输入，运行全部适用的确定性校验器，输出多维评分。
外部模型通道恢复后可扩展 generate 模式。

clean 口径：已运行的校验器全部退出码 0 且无错误。校验器退出码非 0 而输出里解析不出
错误行，按一条失败计；无法执行的校验（如用例文件没有配套 schema 时的双文件校验）记入
gates_skipped，不计入 clean。类型识别：文件名约定优先；内容回退只认结构证据（cases =
用例条目行或「…测试用例」标题，README / report 等说明汇总类文件名不走内容回退；
handoff = yaml 顶层 `axis:` 键，正文提到「专项移交包」不算）。用例与配套 schema 同目录
另有 `测试策略*.md` 时传入 `--strategy` 核对高风险覆盖，结果以 strategy_context 区分
「已核对」与「同目录无策略」。--dir 只排除本仓库自己的 skills/ 源目录（按规范化路径比较，
相对 / 绝对路径结果一致）；一份产物都没评上分时退出码 1，不把空结果报成成功。

用法：
    # 对单份产物评分（类型自动识别）
    python3 benchmark_run.py --file 测试策略.md

    # 对目录中的全部产物评分（自动识别类型；相对、绝对路径均可）
    python3 benchmark_run.py --dir eval/results/runs/20260919_*/outputs/

    # 对比两个版本的评分
    python3 benchmark_run.py --dir out_main/ --label master
    python3 benchmark_run.py --dir out_rsi/  --label experiment
    python3 benchmark_run.py --compare results/master.json results/experiment.json

输出：JSON 格式的多维评分结果（stdout）或对比表（--compare）。
退出码：0 = 完成；1 = 参数错误 / 文件不存在 / 没有一份产物完成评分。
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))

# ---- 类型识别 ----
# 文件名约定优先（Round 52 第二轮教训：产物互相引用词汇——流水线状态引用
# 「测试报告」路径、报告引用「execution_status」、需求模型引用「未解之谜」——
# 内容特征对交叉引用文档天然脆弱；skill 产物链命名是硬纪律，文件名即类型）。
# 内容模式只作回退（run-dir 归档文件 {task}__{arm}__{s} 无类型文件名）。
FILENAME_PATTERNS = [
    ("handoff",           r"^专项移交_"),
    ("report",            r"^测试报告_"),
    ("regression",        r"^回归清单_"),
    ("explore",           r"^探索笔记_"),
    ("bug_entry",         r"^Bug条目"),
    ("strategy",          r"^测试策略"),
    ("cases",             r"测试用例_markmap|markmap"),
    ("case_schema",       r"\.schema\.ya?ml$|^测试用例\.schema"),
    ("pipeline_state",    r"^流水线状态"),
    ("plan",              r"流水线执行方案"),
    ("reliability",       r"^可靠性报告"),
    ("requirement_model", r"^需求模型|^评审报告|^测试流水线执行方案"),
]

# 内容回退顺序 = 特征独特性降序；且只认**强结构证据**（标题锚/yaml 键/多信号共现）。
# Round 52 第三轮教训：编排类文档会引用所有产物名（"探索笔记_{主题}.md""测试报告_日期"
# "Risk Map"…），单弱信号回退会截获错类型 → 假红。弱提及不算类型证据。
# 内容回退的 cases 判定只认结构证据：用例条目行（列表项或小标题以 TC 编号开头），或
# 「…测试用例」一二级标题。正文任意位置出现 TC 编号 / markmap 字样不算——README、E2E 规格、
# run 汇总都会引用 TC 编号，此前它们被当作用例送进 case_lint；而无 skill 的产出没有 TC 编号、
# 只有标题，此前被判 unknown 排除在清洁率分母之外（2026-11-30 回放归档 1587 份：151 份，142 份是 Off 臂）
CASES_ENTRY_RE = re.compile(r"^\s{0,8}(?:[-*+]\s+|#{2,6}\s+)\*{0,2}\s*TC-[A-Za-z0-9]+-\d+", re.M)
CASES_HEADING_RE = re.compile(r"^#{1,2}\s[^\n]{0,40}测试用例", re.M)
# 说明 / 汇总类文件名：文件名约定未命中时不再走内容回退
NON_ARTIFACT_NAME_RE = re.compile(r"^(readme|report|changelog|contributing|agents)\b", re.I)

TYPE_PATTERNS = [
    # 移交包只认结构证据（yaml 顶层 `axis:`）：此前「专项移交包」四个字命中即判 handoff，
    # 而该类型没有校验器——归档 16 份含 type_scope 的策略只因正文提到移交就被跳过、从未过策略闸门
    ("handoff",    r"^axis:\s",                                       re.M),
    ("plan",       r"^#{1,3}\s*.{0,16}流水线执行方案",                     re.M),
    ("reliability", r"^#\s*可靠性报告|重试策略裁决",                        re.M),
    ("report",     r"exit_code_hint|^#{1,6}\s*[^\n]{0,20}机读摘要",         re.M),
    ("regression", r"^#+\s*回归清单|必须回归[\s\S]{0,2000}无影响确认",      re.M),
    ("explore",    r"^#\s*探索笔记",                                    re.M),
    ("strategy",   r"^\s*type_scope:",                                 re.M),
    ("cases",      CASES_ENTRY_RE.pattern,                     0),
    # bug_entry 垫底：run-dir 归档里 BUG-n 引用多出现在用例文档正文（关联缺陷编号），
    # 真 Bug 条目产物按命名纪律叫 Bug条目_*.md，走文件名路由先行命中
    ("bug_entry",  r"BUG-\d+[\s\S]{0,400}严重程度|严重程度[\s\S]{0,400}BUG-\d+|根因分析[\s\S]{0,1500}严重程度", 0),
]

# 标题锚只在**已闭合**的代码围栏外算标题：围栏里的 `#` 行是代码注释。pytest 产物里的
# 「# 以下测试用例将直接使用 client fixture」曾被当成「…测试用例」标题，整份脚本被送进 case_lint 报 E0。
# 未闭合围栏的后续正文照旧参与判定——产物结构坏时保持原有行为，不因围栏没写完而静默判 unknown。
FENCE_LINE_RE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
HEADING_ANCHORED_TYPES = frozenset({"plan", "explore"})   # 纯标题锚的类型；复合锚（含正文词）仍看全文


def _without_closed_fences(text):
    """剔除已闭合代码围栏后的文本（围栏行与围栏内容都去掉）。"""
    out, lines, i = [], text.split("\n"), 0
    while i < len(lines):
        m = FENCE_LINE_RE.match(lines[i])
        if not m:
            out.append(lines[i]); i += 1; continue
        run = m.group(1)
        close = re.compile(r"^\s{0,3}" + re.escape(run[0]) + "{" + str(len(run)) + r",}\s*$")
        j = i + 1
        while j < len(lines) and not close.match(lines[j]):
            j += 1
        if j < len(lines):
            i = j + 1                      # 找到闭栏：整块剔除
        else:
            out.append(lines[i]); i += 1  # 未闭合：围栏行与其后正文原样保留
    return "\n".join(out)


def detect_type(text, name=""):
    """产物类型识别：文件名约定优先，内容特征回退。"""
    if name:
        for type_name, pat in FILENAME_PATTERNS:
            if re.search(pat, name):
                return type_name
        if NON_ARTIFACT_NAME_RE.match(name):
            return "unknown"
    prose = _without_closed_fences(text)
    for type_name, pat, flags in TYPE_PATTERNS:
        if flags:
            if re.search(pat, prose if type_name in HEADING_ANCHORED_TYPES else text, flags):
                return type_name
        elif type_name == "cases":
            if re.search(CASES_ENTRY_RE, text) or re.search(CASES_HEADING_RE, prose):
                return type_name
        elif re.search(pat, text):
            return type_name
    return "unknown"


def _sibling_schema(p):
    """markmap 配套的 Schema 文件（命名约定 `测试用例_markmap.md` ↔ `测试用例.schema.yaml`）；没有则 None。"""
    candidates = [p.with_name(re.sub(r"_markmap", "", p.stem) + ".schema.yaml"), p.with_suffix(".schema.yaml")]
    return next((c for c in candidates if c.is_file()), None)


def _sibling_strategy(p):
    """同目录的上游测试策略（命名约定 `测试策略.md`；多份时取同名的，否则取排序首个）；没有则 None。

    用例的工作流要求每条 High / Critical 风险都有用例覆盖，靠 `--strategy` 开启这项核对；
    同目录明明有策略却不传，未覆盖的高风险用例照样判 clean。
    """
    candidates = sorted(p.parent.glob("测试策略*.md"))
    exact = [c for c in candidates if c.name == "测试策略.md"]
    return (exact or candidates or [None])[0]


# ---- 校验器注册表 ----
# (checker_module, check_function_or_script, applies_to_types)
GATES = {
    "handoff":    [],  # 暂无专属校验器（移交包内容校验器在候选队列，无漂移数据前不建）
    "case_schema": [],  # schema 须与 markmap 双文件校验（validate_schema 双参模式），单文件不判
    "pipeline_state": [],
    "plan":       [],  # 编排方案暂无专属校验器（qa SKILL 判据在编排层 prose）
    "reliability": [],  # 可靠性报告的机读摘要是 rel 专属 schema（total_cases/clean_passes…），
                        # 与测试报告机读摘要不同构；专属校验器在候选队列
    "requirement_model": [],
    "strategy":   [("validate_schema.py",  None, "strategy_gate")],
    "cases":      [("case_lint.py",        None, "lint"),
                   ("validate_schema.py",  None, "schema_dual")],
    "explore":    [("explore_note_check.py", "check", "note_check")],
    "bug_entry":  [("bug_entry_check.py",    "check", "bug_check")],
    "regression": [("regression_checklist_check.py", "check", "regression_check")],
    "report":     [("report_meta_check.py",  "check", "report_check")],
}


def run_gate(script, func, mode, file_path, extra_files=()):
    """运行单个校验器，返回 (exit_code, errors, warnings) 或 None。

    退出码非 0 而解析不出错误行时，记一条「退出码 N」按失败计——clean 不得因为"错误数是 0"
    而成立（2026-11-30 审计实测：case_lint 输出 `E3  行…`、validate_schema 输出 `✗ V1…`，
    旧的 `E ` 前缀匹配永远命中不到，cases 与 strategy 两类产物的 clean 恒为 True）。
    """
    script_path = SCRIPTS / script
    if not script_path.is_file():
        return None
    try:
        if func:
            # 直接 import 并调用 check 函数
            import importlib
            spec = importlib.util.spec_from_file_location(script.replace(".py", ""), script_path)
            mod = importlib.util.module_from_spec(spec)
            sys.modules[script.replace(".py", "")] = mod
            spec.loader.exec_module(mod)
            check_fn = getattr(mod, func, None)
            if check_fn is None:
                return None
            text = Path(file_path).read_text(encoding="utf-8", errors="replace")
            errors, warnings = check_fn(text)
            return (0 if not errors else 1, errors, warnings)
        # subprocess 调用 CLI：case_lint 走 --json；validate_schema 为文本输出
        cmd = [sys.executable, str(script_path), str(file_path)]
        cmd += ["--json"] if script == "case_lint.py" else [str(f) for f in extra_files]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired:
            return (124, [f"{script} 超时（60 秒）——按失败计"], [])
        code, errors, warnings = r.returncode, [], []
        if script == "case_lint.py":
            try:
                for item in json.loads(r.stdout).get("findings", []):
                    line = f"{item.get('code')} {item.get('message')}"
                    (errors if item.get("severity") == "error" else warnings).append(line)
            except (json.JSONDecodeError, AttributeError):
                pass  # 输出不是 JSON（如异常退出）：交由下方按退出码兜底
        else:
            for ln in r.stdout.splitlines():
                s = ln.strip()
                if re.match(r"^✗\s*\d+\s*个错误", s):
                    continue  # 汇总行
                if s.startswith("✗"):
                    errors.append(s.lstrip("✗ ").strip())
                elif s.startswith("⚠"):
                    warnings.append(s.lstrip("⚠ ").strip())
                elif s.startswith("错误:"):
                    errors.append(s)
        if code != 0 and not errors:
            tail = (r.stderr or "").strip().splitlines()[-1:]
            errors.append(f"{script} 退出码 {code}，未解析到具体错误行（按失败计）"
                          + (f"；stderr: {tail[0][:120]}" if tail else ""))
        return (code, errors, warnings)
    except Exception as exc:
        return (1, [f"校验器异常: {exc}"], [])


def score_file(file_path):
    """对单份产物运行全部适用校验器，返回评分结果。

    clean = 已运行的校验器全部退出码 0 且无错误；未执行的校验器（如用例文件没有配套 schema
    时的双文件校验）单独计 gates_skipped，不计入 clean，也不静默消失。
    """
    p = Path(file_path)
    if not p.is_file():
        return {"error": f"文件不存在: {p}"}
    try:
        text = p.read_text(encoding="utf-8", errors="replace")
    except Exception as e:
        return {"error": str(e)}

    file_type = detect_type(text, p.name)
    if file_type == "unknown":
        return {"file": str(p), "type": "unknown", "skipped": True}

    gates = GATES.get(file_type, [])
    results = {}
    total_errors = 0
    total_warnings = 0
    gates_run = 0
    gates_passed = 0
    gates_skipped = 0
    strategy_context = None   # cases 专用："checked" = 同目录策略已传入 --strategy；"absent" = 同目录没有策略

    for script, func, mode in gates:
        extra = ()
        if script == "validate_schema.py" and mode == "schema_dual":
            schema = _sibling_schema(p)
            if schema is None:
                # 单参数调用会被当成测试策略校验（每个合法用例文件都必然报错）——没有配套
                # schema 就不跑，如实记 skipped
                results[script] = {"skipped": True,
                                   "reason": "无配套 .schema.yaml——Schema 双文件校验未执行（不计入 clean）"}
                gates_skipped += 1
                continue
            extra = (schema,)
            strategy = _sibling_strategy(p)
            if strategy is not None:
                extra += ("--strategy", strategy)
            strategy_context = "checked" if strategy is not None else "absent"
        r = run_gate(script, func, mode, p, extra)
        if r is None:
            continue
        code, errors, warnings = r
        gates_run += 1
        gates_passed += (1 if code == 0 else 0)
        total_errors += len(errors)
        total_warnings += len(warnings)
        results[script] = {"exit_code": code, "errors": errors, "warnings": warnings}

    if gates_run == 0:
        return {"file": str(p), "type": file_type, "skipped": True, "reason": "无适用校验器"}

    return {
        "file": str(p),
        "type": file_type,
        "gates_run": gates_run,
        "gates_passed": gates_passed,
        "gates_skipped": gates_skipped,
        "strategy_context": strategy_context,
        "gate_pass_rate": round(gates_passed / gates_run, 3) if gates_run else 0,
        "total_errors": total_errors,
        "total_warnings": total_warnings,
        "clean": gates_passed == gates_run and total_errors == 0,
        "gate_results": results,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="Benchmark 确定性模式运行器")
    ap.add_argument("--file", help="单份产物文件")
    ap.add_argument("--dir", help="产物目录（递归扫描 .md/.yaml）")
    ap.add_argument("--label", default="", help="版本标签（用于对比）")
    ap.add_argument("--compare", nargs=2, metavar=("FILE_A", "FILE_B"),
                    help="对比两个评分结果 JSON")
    ap.add_argument("--output", help="输出文件（默认 stdout）")
    args = ap.parse_args(argv)

    if args.compare:
        a = json.loads(Path(args.compare[0]).read_text())
        b = json.loads(Path(args.compare[1]).read_text())
        la = a.get("label", "A"); lb = b.get("label", "B")
        sa = a.get("summary", {}); sb = b.get("summary", {})
        print(f"\n{'指标':24s} {la:>12s} {lb:>12s} {'变化':>8s}")
        print("-" * 60)
        for key in ("files_scored", "clean_count", "clean_rate", "total_errors", "total_warnings",
                    "gates_skipped"):
            va, vb = sa.get(key, 0), sb.get(key, 0)
            delta = vb - va
            marker = "" if delta == 0 else (" ↑" if delta > 0 else " ↓")
            fmt = ".1%" if "rate" in key else "d"
            print(f"{key:24s} {va:>12{fmt}} {vb:>12{fmt}} {delta:>+8{fmt}}{marker}")
        return 0

    files = []
    if args.file:
        files = [args.file]
    elif args.dir:
        d = Path(args.dir)
        # 只排除本仓库自己的 skills/ 源目录（按规范化路径比较）。此前用「路径里不含 skills/ 子串」判断：
        # 检出目录名以 skills 结尾（qa-skills）时，绝对路径下每一份产物都被排除，
        # 汇总 0 份、清洁率 0% 且退出码 0（Devin 评审 PR #14；2026-11-30 审计时自己撞上）
        skills_root = SCRIPTS.parents[1].resolve()
        files = sorted(set(
            str(f) for f in list(d.rglob("*.md")) + list(d.rglob("*.yaml"))
            if not f.resolve().is_relative_to(skills_root) and "__pycache__" not in f.parts
        ))
    else:
        print("错误: 需要 --file 或 --dir", file=sys.stderr)
        return 1

    if args.dir and not files:
        print(f"错误: {d} 下没有找到任何 .md / .yaml 文件", file=sys.stderr)
        return 1

    results = [score_file(f) for f in files]
    if args.file and results and "error" in results[0]:
        print(f"错误: {results[0]['error']}", file=sys.stderr)
        return 1
    scored = [r for r in results if "error" not in r and not r.get("skipped")]
    if not scored:
        # 空结果不是通过：一份都没评上分时不得以「清洁率 0%」exit 0 收场
        unreadable = sum(1 for r in results if "error" in r)
        unknown = sum(1 for r in results if r.get("skipped") and r.get("type") == "unknown")
        no_gate = len(results) - unreadable - unknown
        print(f"错误: 扫到 {len(results)} 份文件，没有一份完成评分（类型无法识别 {unknown} 份 / "
              f"该类型没有校验器 {no_gate} 份 / 读取失败 {unreadable} 份）——空结果不算通过", file=sys.stderr)
        return 1
    clean = sum(1 for r in scored if r.get("clean"))
    total_err = sum(r.get("total_errors", 0) for r in scored)
    total_warn = sum(r.get("total_warnings", 0) for r in scored)
    gates_skipped = sum(r.get("gates_skipped", 0) for r in scored)

    summary = {
        "label": args.label,
        "files_scored": len(scored),
        "files_skipped": len(results) - len(scored),
        "clean_count": clean,
        "clean_rate": round(clean / len(scored), 3) if scored else 0,
        "total_errors": total_err,
        "total_warnings": total_warn,
        "gates_skipped": gates_skipped,
        "by_type": {},
    }
    for r in scored:
        t = r["type"]
        if t not in summary["by_type"]:
            summary["by_type"][t] = {"total": 0, "clean": 0, "errors": 0}
        summary["by_type"][t]["total"] += 1
        summary["by_type"][t]["clean"] += (1 if r.get("clean") else 0)
        summary["by_type"][t]["errors"] += r.get("total_errors", 0)

    output = {"label": args.label, "summary": summary, "results": results}
    out_json = json.dumps(output, ensure_ascii=False, indent=1)
    if args.output:
        Path(args.output).write_text(out_json, encoding="utf-8")
        print(f"结果已写入 {args.output}")
    else:
        print(out_json)
        print(f"\n📊 汇总: {len(scored)} 份产物 | 清洁率 {summary['clean_rate']:.1%} "
              f"| 错误 {total_err} | 告警 {total_warn} | 未执行的校验 {gates_skipped}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
