#!/usr/bin/env python3
"""Test Case Schema 校验器（markmap ↔ schema.yaml 一致性）+ 测试策略类型域校验（V1–V6 + 覆盖门禁）.

模式一（用例 Schema，配套 core/schema-extraction.md，抽取 / 修订重抽后运行）：

    python3 validate_schema.py 测试用例_markmap.md 测试用例.schema.yaml

  1. YAML 可解析（转义纪律）——环境装有 PyYAML 时全量解析并检查枚举值；
     未安装时降级为基础 lint（引号配对 / 裸引号），仍能抓住
     "双引号值内裸放引号" 这类最常见的中断下游消费的解析错误，但判门禁未执行
     （✗ + 退出码 1，提示安装 PyYAML）——缺依赖不等于通过
  2. TC 编号一致性——schema 中的 id 必须存在于 markmap（孤儿报错），
     markmap 中的编号缺失于 schema（遗漏告警，增量更新场景可接受但需人工确认）
  3. 占位符——title / steps / expected 等字段值出现 {xxx} / <xxx> / 「某某」即报错
     （用例可执行性红线，见 core/executability.md）
  4. 契约词表与结构——tags 词表外标签告警；module 编号与 TC 编号首段不一致报错；
     用例级 preconditions 与顶层 modules 表共享前置重复仅告警

模式二（测试策略类型域决策，配套 core/test-type-matrix.md，test-strategy 落盘后运行）：

    python3 validate_schema.py 测试策略.md

  V1 全轴必答——十轴齐全且 decision ∈ include/exclude/handoff（单行 flow 或块式均接受，
     推荐 flow；同一轴重复声明报错）；
     depth ∈ full/standard/light（"不测"是范围决策不是深度值：功能域 include: false，
     类型域 decision: exclude/handoff）
  V2 include 挂证据——signals 或 risk_refs 非空（无证据纳入 = 过测）
  V3 exclude 挂理由——rationale 非空 + scanned 含 G 级与 S 级双记录（无理由排除 = 漏测；
     无代码仓库场景豁免 S 级）；security_business 为硬默认轴（Web/API 系统无排除
     出口），其 exclude 须在 rationale 声明非 Web/API 依据，否则告警级提示复核
  V4 full 有预算——depth=full 轴必须挂 risk_refs；full 总数（两域合并）≤3，
     超限须有 budget_review（预算裁决记录，R6>R1）；depth_budget.full_axes 与实际一致。
     两域 scope 可写在同一或不同 yaml 代码块，均纳入统计
  V4-终态留痕——include 且挂 Critical 风险的类型域轴若 depth 未达 full，其轴名必须出现
     在 budget_review 文本中（堵住"先超限触发检查点、再裁剪回 ≤3 后无迹可查"的逃逸窗口：
     维持低档也须留一行依据，不许无声消失）
  V6（告警级）范围假设声明——test_strategy.scope_assumption 字段或等价散文声明
     （"本策略限于系统级黑盒 / 单元集成属开发侧"）缺失时告警：该声明决定报告结论的
     适用边界，实测 On 臂仅 39% 产物带（其余强制项 80–95%），属"有要求无门"的典型漏项；
     因属声明性文字、不改变决策正确性，定为告警不阻断。
  V5 移交不断链——execution_status=blocked 必带 todo；executor 非空且非 agent 时
     （含 handoff）必带 handoff_ref，且该 ref 指向的移交包文件必须真实存在
     （按测试策略文件所在目录解析，支持 glob；模板占位符视为未落盘）

模式三（可选增强参数，两模式均可叠加）：

    --strategy 测试策略.md   仅模式一生效：从策略正文的 Risk Map 提取 Critical/High 风险编号，
                             校验每条均被至少一条用例的 risk_ref 反向覆盖（证据链最后一环，
                             Critical/High 风险零覆盖 = 报错）；risk_ref 指涉未知编号则告警（疑似笔误）
    --repo-root <仓库路径>   抽查指涉真实性：axis signals 与用例 code_refs 中形如
                             "path.ext:行号" 的文件必须在指定仓库下真实存在（缺失告警，
                             防"格式合规的幻觉证据"穿过 V2/V3 形式闸门）

退出码：0 通过（含告警）/ 1 有错误
"""
import argparse
import re
import sys
from pathlib import Path

TC_RE = re.compile(r"TC-\d+-\d+")
PLACEHOLDER_RE = re.compile(r"\{[^}\n]{1,40}\}|<[^>\n]{1,40}>|某[某数据个账号]")
ENUMS = {
    "priority": {"P0", "P1", "P2"},
    "type": {"functional", "boundary", "exception", "permission",
             "regression", "state", "data", "reliability", "concurrency",
             "security", "compatibility"},
    "execution_model": {"ui", "dev-collab"},
    "status": {"active", "changed", "deprecated"},
}
TEXT_FIELDS = ("title", "steps", "expected", "preconditions", "test_data")

# ---------- 三层契约词表（core/schema-extraction.md「文件整体形态」） ----------
# tags 两组合法值：可测试性标注 + 类型域轴标签；开放格式下的拼写防呆，词表外只告警
TAG_VOCAB = {
    "[需真机]", "[需Mock]", "[需专业环境]",
    "[并发]", "[可靠]", "[安全]", "[兼容]", "[迁移]", "[集成]", "[国际化]",
}
MODULE_NUM_RE = re.compile(r"^\s*(\d+)")   # 一级模块标题首段编号（"2. 营销活动" → 2）

# ---------- 审计加固常量（覆盖门禁 / 终态留痕 / 指涉抽查） ----------
# 硬默认轴集合：矩阵 §轴2——Web/API 系统一律 standard，无 R4 排除出口
HARD_DEFAULT_AXES = {"security_business"}
# 风险编号与等级词形：risk-model.md 权威口径为 R1…Rn + Critical/High/Medium/Low
RISK_ID_RE = re.compile(r"\bR\d{1,3}\b")
CRITICAL_WORD_RE = re.compile(r"\bCritical\b", re.I)
HIGH_WORD_RE = re.compile(r"\bHigh\b", re.I)
# 仓库内文件指涉形态："路径/文件名.ext:行号"（signals 与 code_refs 共用）
REPO_FILE_LOC_RE = re.compile(
    r"([\w.\-/\\]{1,120}\.(?:py|go|java|kt|swift|m|ts|tsx|js|jsx|mjs|vue|svelte|"
    r"rb|php|cs|scala|dart|sql|yaml|yml|json|toml|xml|proto|sh|gradle)):(\d+)", re.I)


def extract_markmap_tcs(md_text):
    """markmap 用例编号：剔除删除线段（~~TC-xx~~ 已废弃，同行的存活编号保留）。

    附录中的编号交叉引用不剔除（无可靠的附录起点判定）——正文已删而附录残留
    的不一致场景交由 test-case-review 独立审查发现，不在本函数硬猜边界。
    """
    ids = []
    for line in md_text.splitlines():
        line = re.sub(r"~~[^~]+~~", "", line)  # 删除线段不算遗漏，整行丢弃会漏提同行存活编号
        m = re.match(r"\s*-\s*\*{0,2}(TC-\d+-\d+)", line)
        if m:
            ids.append(m.group(1))
    return ids


def lint_yaml_basic(text, errors):
    """零依赖降级 lint：抓最常见的中断解析的转义错误（引号配对 / 裸引号）。"""
    for no, line in enumerate(text.splitlines(), 1):
        code = _strip_yaml_comment(line)
        n_dq = code.count('"')
        if n_dq % 2 == 1:
            errors.append(f"L{no}: 双引号数量为奇数（值内裸放引号或漏转义）: {line.strip()[:60]}")
        # key: "值" 闭合后又有非分隔符内容 = 值内裸放引号（如 "满100减20"券"，最常见的中断解析错误）；
        # 逗号/右花括号除外（flow 映射中为合法分隔）
        if re.search(r':\s*"(?:[^"\\]|\\.)*"[ \t]*[^\s#,}]', code):
            errors.append(f"L{no}: 双引号值闭合后又出现内容（疑似裸引号未转义）: {line.strip()[:60]}")


def _strip_yaml_comment(line):
    """去掉双引号外首个 # 及其后内容（引号内的 # 是值的一部分，不截断）。"""
    in_q = False
    for i, c in enumerate(line):
        if c == '"':
            in_q = not in_q
        elif c == "#" and not in_q:
            return line[:i]
    return line


def walk_cases(node, out):
    """递归收集含 TC 编号 id 的映射节点。"""
    if isinstance(node, dict):
        vid = node.get("id")
        if isinstance(vid, str) and TC_RE.fullmatch(vid):
            out.append(node)
        for v in node.values():
            walk_cases(v, out)
    elif isinstance(node, list):
        for v in node:
            walk_cases(v, out)


def check_case(case, errors, warnings):
    cid = case.get("id", "?")
    for field, allowed in ENUMS.items():
        val = case.get(field)
        if val is not None and val not in allowed:
            errors.append(f"{cid}: {field}='{val}' 不在枚举 {sorted(allowed)}")
    for field in TEXT_FIELDS:
        val = case.get(field)
        blobs = val if isinstance(val, list) else [val]
        for blob in blobs:
            if isinstance(blob, str):
                m = PLACEHOLDER_RE.search(blob)
                if m:
                    errors.append(f"{cid}: {field} 含占位符 '{m.group(0)}'（可执行性红线）")
    # tags 词表防呆：未知标签不阻断，但提示人工确认拼写或补词表
    for tag in as_list(case.get("tags")):
        if tag not in TAG_VOCAB:
            warnings.append(f"{cid}: tags 含词表外标签 '{tag}'（合法集见 schema-extraction.md tags 注释）")
    # module 编号与 TC 编号首段一致性：挂错模块属结构性笔误；任一侧解析不出编号则跳过
    m_case = re.match(r"TC-(\d+)-\d+", str(cid))
    mod = case.get("module")
    if m_case and isinstance(mod, str):
        m_mod = MODULE_NUM_RE.match(mod)
        if m_mod and int(m_mod.group(1)) != int(m_case.group(1)):
            errors.append(f"{cid}: id 模块号 {m_case.group(1)} 与 module '{mod}' 的编号不一致")


def collect_shared_preconditions(doc):
    """读取顶层 modules 表的共享前置集合 {前置原文: 模块名}；旧形态无此键时返回空表。"""
    out = {}
    for mod in (doc.get("modules") or []) if isinstance(doc, dict) else []:
        if isinstance(mod, dict):
            name = str(mod.get("module", "?"))
            for pre in as_list(mod.get("shared_preconditions")):
                out[pre] = name
    return out


def as_list(val):
    """字段值统一为字符串列表（兼容 str / list / None 三种落盘形态）。"""
    if isinstance(val, list):
        return [v for v in val if isinstance(v, str)]
    if isinstance(val, str):
        return [val]
    return []


INLINE_LEVEL_TOKEN_RE = re.compile(r"\bR\d{1,3}\b|\bCritical\b|\bHigh\b", re.I)


INLINE_CLAUSE_SEP_RE = re.compile(r"[。；;！？!?]")


def _scan_inline_levels(line):
    """按分组语义把行内风险编号与等级词配对，返回 ([(rid, level)], 未配对编号)。

    - `R1/R2 为 Critical，R3 High` → R1,R2=Critical；R3=High
    - `R1（Critical 20）> R2（High 16）` → R1=Critical；R2=High
    - `| R1 | … | Critical |`（表格行）→ R1=Critical
    等级词先于编号出现（如 `Critical 影响 R1`）时不强行归属，留给下一轮编号匹配。

    句末标点（。；！？ 与半角 ;!?）是分组边界：不得跨句把后文等级并进前文编号组。
    实测失败形态：`…R5 / R6（Medium）。Critical 全落在 functional / permission …`——
    句号后的 Critical 被并给 R5/R6，把 Medium 风险误判成 Critical，进而误触 V4-终态。
    表格行以 `|` 分列，不属边界（否则同一行编号会被切断）。
    """
    pairs, pending = [], []
    prefix_level = None          # 等级词出现在编号之前（如表格 `| Critical | R1 |`）
    last_end = 0
    for m in INLINE_LEVEL_TOKEN_RE.finditer(line):
        if INLINE_CLAUSE_SEP_RE.search(line[last_end:m.start()]):
            pending = []
            prefix_level = None   # 句界同时清空前缀等级，防跨句污染
        last_end = m.end()
        tok = m.group(0)
        if tok[0] in "Rr" and tok[1:].isdigit():
            if prefix_level:      # 前缀等级作用于同句内紧随的编号
                pairs.append((tok, prefix_level))
            else:
                pending.append(tok)
            continue
        level = "Critical" if tok.lower() == "critical" else "High"
        if pending:
            pairs.extend((rid, level) for rid in pending)
            pending = []
        else:
            prefix_level = level  # 记下，供同句后续编号使用
    return pairs, pending


def extract_risk_levels_detailed(md_text):
    """提取（{风险编号: 等级}, 有等级依据的编号集合），同号取最高级（Critical > High > 其余忽略）。

    只认 Critical / High 两个门禁相关等级。识别两种书写形态（取并集）：
    1. 行内同现——同一行同时出现 Rn 与等级词（markdown 表格行、行内散文）；
    2. 跨行记录——yaml 风险块中 `id: Rn` 行与其后最近的等级词行（risk-model.md §4
       权威格式的 id 与 level 即分行书写，此前逐行启发式对它整块失效 → 门禁静默放行）。
       记录边界为下一个 id 行 / 代码围栏 / 标题 / 空行；嵌套块（如 evidence.level）按
       缩进深于 id 行排除，不充当记录自身的等级依据。
    第二返回值 = 出现过等级依据的编号：已映射 Critical/High，或记录/行内存在任意值的
    level: 字段或 Medium/Low 等级词（仅 Medium/Low 属正常不入门禁，不算提取缺口）。
    供"部分记录提取失败"的缺口告警使用——只看映射为空会在混合形态下继续 fail-open。
    """
    levels = {}
    leveled = set()
    id_line_re = re.compile(r"^\s*(?:-\s*)?id:\s*[\"']?(R\d{1,3})\b")
    level_field_re = re.compile(r"\blevel\s*[:：]", re.I)
    medium_word_re = re.compile(r"\bMedium\b", re.I)
    low_word_re = re.compile(r"\bLow\b", re.I)

    def _raise(rid, lv):
        old = levels.get(rid)
        if old == "Critical" or (old == "High" and lv != "Critical"):
            return
        levels[rid] = lv

    current = None
    id_indent = 0
    for line in md_text.splitlines():
        m = id_line_re.match(line)
        if m:
            current = m.group(1)  # 进入新风险记录
            # id token 的列位置作为记录基准缩进：映射式 `  id:` 为行首缩进；列表式
            # `  - id:` 需把列表标记宽度计入（否则其同缩进 level: 会被误判为嵌套）
            id_indent = line.find("id:")
        stripped = line.strip()
        if current and (not stripped or stripped.startswith("```")
                        or stripped.startswith("#")):
            current = None  # 记录边界：空行 / 围栏 / 标题（这些行也不会携带等级词）
        lv = None
        if CRITICAL_WORD_RE.search(line):
            lv = "Critical"
        elif HIGH_WORD_RE.search(line):
            lv = "High"
        rids = set(RISK_ID_RE.findall(line))
        has_level_field = level_field_re.search(line) is not None
        has_subgate_level = (medium_word_re.search(line) is not None
                             or low_word_re.search(line) is not None)
        if rids:
            # 形态 1：行内同现——按"编号累积到等级词"的分组语义归属
            # （2026-11-09 修：此前一行内所有编号共用该行出现的最高等级词，
            #  `R1/R2 为 Critical，R3 High` 会把 R3 也判成 Critical，进而让
            #  V4-终态 对 R3 的引用轴误报"Critical 降档未留痕"——27/75 份真实
            #  产物命中该形态）。分组语义同时覆盖 `R1（Critical 20）> R2（High 16）`。
            line_pairs, _pending = _scan_inline_levels(line)
            for rid, lvl in line_pairs:
                _raise(rid, lvl)
                leveled.add(rid)
            if not line_pairs and (has_subgate_level or has_level_field):
                leveled.update(rids)  # 行内有 Medium/Low 词或 level: 字段 → 有依据
        elif current:
            if lv:  # 形态 2：跨行记录内的等级行
                _raise(current, lv)
                leveled.add(current)
            elif has_level_field and (len(line) - len(line.lstrip())) <= id_indent:
                leveled.add(current)  # 记录自身缩进层的 level: 字段（Medium/Low 等）
    return levels, leveled


def extract_risk_levels(md_text):
    """风险等级映射（单返回值兼容形式；提取缺口告警用 extract_risk_levels_detailed）。"""
    return extract_risk_levels_detailed(md_text)[0]


def check_path_refs(items, repo_root, ctx, warnings):
    """抽查 items 中 "文件.ext:行号" 指涉在 repo_root 下真实存在；缺失按告警不按错误。

    行号无法机械核对（代码会漂移），文件存在性是最便宜的反幻觉锚点：
    抓"穿了 V2/V3 合规外衣、指向不存在文件的幻觉证据"这一最高频伪造形态。
    """
    seen = set()
    for item in items:
        m = REPO_FILE_LOC_RE.search(item)
        if not m:
            continue
        rel = m.group(1)
        key = f"{ctx}:{rel}"
        if key in seen:
            continue
        seen.add(key)
        if not (repo_root / rel).is_file():
            warnings.append(f"{ctx}: 指涉文件不存在于 --repo-root 仓库: {rel}（核实是否幻觉证据或路径笔误）")


def check_risk_coverage(cases, strategy_md_path, errors, warnings):
    """覆盖门禁：策略 Risk Map 中全部 Critical/High 风险必须被 ≥1 条用例的 risk_ref 反向覆盖。

    risk-model.md §双向引用主从规则：机器消费一律走 case.risk_ref 反查——
    此前该末环无任何机械校验，Critical 风险零覆盖也能全绿过检。本函数补上这最后一道闸。
    """
    try:
        text = Path(strategy_md_path).read_text(encoding="utf-8").replace("\r\n", "\n")
    except OSError as e:
        errors.append(f"--strategy 文件不可读: {e}")
        return
    levels, leveled = extract_risk_levels_detailed(text)
    gaps = sorted(set(RISK_ID_RE.findall(text)) - leveled)
    if gaps:
        shown = ", ".join(gaps[:8]) + ("…" if len(gaps) > 8 else "")
        warnings.append(
            f"--strategy 风险编号 {shown} 无门禁等级依据（未提取到 Critical/High，"
            "记录中也无 level 字段）——对应风险不参与风险覆盖门禁，请核对 Risk Map "
            "书写格式（支持 yaml 块 id 与 level 分行、表格行内同现两种形态）")
    known_ids = set(levels)
    covered = set()
    for case in cases:
        refs = as_list(case.get("risk_ref"))
        for r in refs:
            rid = r.strip()
            if RISK_ID_RE.fullmatch(rid):
                covered.add(rid)
            if rid and known_ids and rid not in known_ids:
                warnings.append(f"{case.get('id', '?')}: risk_ref='{rid}' 未在策略 Risk Map 中找到（疑似编号笔误）")
    gate = {rid for rid, lv in levels.items() if lv in ("Critical", "High")}
    for rid in sorted(gate - covered):
        errors.append(f"风险覆盖: {levels[rid]} 风险 {rid} 无任何用例通过 risk_ref 覆盖"
                      "（证据链最后一环断裂——要么补用例挂 ref，要么经预算裁决降级并留痕）")


# ---------- 模式二：测试策略类型域校验（V1–V6，配套 core/test-type-matrix.md） ----------

TYPE_AXES = ["performance", "security_business", "reliability", "concurrency",
             "compatibility", "accessibility", "visual", "i18n", "migration",
             "contract_integration"]
FULL_MAX = 3
DEPTHS = {"full", "standard", "light"}
# 轴 2（security_business）排除的合法依据形态：系统非 Web/API（命令行 / 桌面 / 离线库等）。
# 宽松匹配——告警级提示复核，不是门禁
NON_WEB_API_RE = re.compile(
    r"非\s*[-/·、\s]*[Ww]eb|非\s*[-/·、\s]*API|无\s*[-/·、\s]*[Ww]eb|无\s*[-/·、\s]*API"
    r"|不是\s*[Ww]eb|不是\s*API|命令行|CLI|桌面|离线|纯库|无网络|无界面")
FLOW_LINE_RE = re.compile(r"^[ \t]*([\w-]+):[ \t]*\{(.+)\}[ \t]*$")
# `}` 之后还有非注释内容（非法 YAML）。单独识别：否则这一行会被 flow / 块式两个分支
# 互相让给对方后静默消失，随后以「V1 轴缺失」的面目报在别的方向上
FLOW_TAIL_RE = re.compile(r"^[ \t]*([\w-]+):[ \t]*\{.*\}[ \t]*(\S.*)$")


def _cut_trailing_comment(line):
    """按 YAML 语义剥行尾注释：只在引号外、且位于行首或空白之后的 # 才是注释起点。

    引号内的 # 是值的一部分（signals: ["需求 4.2 # SLA"]）；双引号内的转义（\\\\"）不闭合引号。
    SKILL.md 示例的轴行带行尾说明注释，模型照抄后此前整行不被识别。
    """
    quote = None
    i = 0
    while i < len(line):
        c = line[i]
        if quote:
            if quote == '"' and c == "\\":
                i += 2
                continue
            if c == quote:
                quote = None
        elif c in "\"'":
            quote = c
        elif c == "#" and (i == 0 or line[i - 1] in " \t"):
            return line[:i]
        i += 1
    return line


def _axis_id_hint(name):
    """未知轴 id 的修正提示：连字符 / 大小写变体直接给出正确写法，其余给最近似的合法轴。"""
    import difflib
    norm = name.lower().replace("-", "_")
    if norm in KNOWN_AXES:
        return f"——轴 id 须用下划线小写，应写作 '{norm}'"
    close = difflib.get_close_matches(norm, sorted(KNOWN_AXES), n=1, cutoff=0.6)
    if close:
        return f"——疑似想写 '{close[0]}'；合法轴 id 以 core/test-type-matrix.md 各轴小节标题为准"
    return "——容器下只允许写轴条目，说明文字请放到 rationale 或正文"


def parse_flow_map(inner):
    """解析单行 flow 映射 {k: v, ...}；值保留原文，列表保留 [ ] 内文本。"""
    kv = {}
    for m in re.finditer(r"(\w+)\s*:\s*(\[[^\]]*\]|\"[^\"]*\"|'[^']*'|[^,{}]+)", inner):
        kv[m.group(1)] = m.group(2).strip()
    return kv


def list_items(val):
    """列表取值：兼容 flow 的 `[a, b]` 原文与块式解析出的 list 对象。"""
    if isinstance(val, (list, tuple)):
        return [str(x).strip().strip("\"'") for x in val if str(x).strip()]
    if not val or not isinstance(val, str) or not val.startswith("["):
        return []
    return [x.strip().strip("\"'") for x in val[1:-1].split(",") if x.strip()]


def scalar(kv, key):
    """取标量值并剥引号（块式列表值折叠为逗号连接，供包含式判断使用）。"""
    val = kv.get(key, "")
    if isinstance(val, (list, tuple)):
        return ", ".join(str(x) for x in val).strip().strip("\"'").strip()
    return str(val).strip().strip("\"'").strip()


FUNCTIONAL_AXES = ["functional", "boundary", "permission", "state",
                   "data_consistency", "regression"]
KNOWN_AXES = set(TYPE_AXES) | set(FUNCTIONAL_AXES)
CONTAINER_RE = re.compile(r"^([ \t]*)(functional_scope|type_scope):[ \t]*$", re.M)


AXIS_KEY_RE = re.compile(r"^([\w-]+):\s*(.*)$")


def _parse_block_axes(lines, taken, problems, unknown, broken=None):
    """解析块式（多行）轴条目：functional_scope / type_scope 容器下的直接子键。

    块式是 yaml 的自然写法，语义与单行 flow 完全等价（2026-11-09 起接受）：
        performance:
          decision: exclude
          rationale: "无 SLA"
          scanned:
            - "需求信号未命中(G)"
    入参 lines 须已剥行尾注释（容器行带 `# 说明` 时，此前整段容器不被识别、块式轴全丢）。
    返回 [(轴名, kv)]；子键缩进以容器后首个非空行为准，遇同级或更浅缩进即结束。

    taken = 已由 flow 分支记录的行号（容器内的单行 flow 不重复计，否则误报重复轴）。
    unknown 收集容器下的未知键：写错的轴 id（如 security-business）此前被两个分支
    互相让掉，最终只报「V1 轴缺失: security_business」——错在别处却指向缺失。
    """
    out = []
    i = 0
    while i < len(lines):
        m = CONTAINER_RE.match(lines[i])
        if not m:
            i += 1
            continue
        container = m.group(2)
        container_indent = len(m.group(1))
        i += 1
        child_indent = None
        while i < len(lines):
            line = lines[i]
            stripped = line.strip()
            if not stripped:
                i += 1
                continue
            indent = len(line) - len(line.lstrip())
            if indent <= container_indent:
                break  # 容器结束
            if child_indent is None:
                child_indent = indent
            if indent != child_indent:
                i += 1
                continue
            cm = AXIS_KEY_RE.match(stripped)
            if not cm:
                i += 1
                continue
            name, inline = cm.group(1), cm.group(2).strip()
            if name not in KNOWN_AXES:
                unknown.setdefault(name, container)
            if i in taken:
                # 容器内的单行 flow 条目：已由 parse_axis_entries 的 flow 分支记录，
                # 这里跳过，否则同一轴会被计两次（flow + block → 误报重复轴）
                i += 1
                continue
            if inline.startswith("{"):
                # flow 分支没认出的 `{` 行：`}` 之后有多余内容（非法 YAML）或轴 id 写错
                tail = FLOW_TAIL_RE.match(line)
                if tail and name in KNOWN_AXES:
                    problems.append(
                        f"V1 {name}: 单行 flow 的 `}}` 之后有多余内容「{tail.group(2).strip()[:40]}」，"
                        "该行无法解析——说明请写成以 # 开头的行尾注释或独立一行")
                    broken.add(name)
                i += 1
                continue
            kv = {}
            if inline:
                # 紧凑标量形态 `performance: exclude` 是合法写法；但 `performance: 已排除（…）`
                # 这类散文是决策摘要/说明行，不是轴声明——忽略它，避免把摘要块误判成重复轴
                # （2026-09-01 minreg 存档里就有一份这样的文档：旧解析看不见摘要行、新解析误报）。
                if inline.strip().strip("\"'") not in ("include", "exclude", "handoff"):
                    i += 1
                    continue
                kv["decision"] = inline
                i += 1
                out.append((name, kv))
                continue
            i += 1
            # 收集本轴的子行（更深缩进）：`key: value`、`key:` + `- item` 列表
            current_key = None
            while i < len(lines):
                s2 = lines[i]
                st2 = s2.strip()
                if not st2 or st2.startswith("#"):
                    i += 1
                    continue
                ind2 = len(s2) - len(s2.lstrip())
                if ind2 <= child_indent:
                    break
                if st2.startswith("- ") or st2 == "-":
                    if current_key:
                        item = st2[1:].strip().strip("'\"")
                        prev = kv.get(current_key)
                        kv[current_key] = (prev if isinstance(prev, list) else []) + [item]
                    i += 1
                    continue
                km = re.match(r"^([\w-]+):\s*(.*)$", st2)
                if km:
                    k, v = km.group(1), km.group(2).strip()
                    if v:
                        kv[k] = v
                        current_key = None
                    else:
                        kv[k] = []
                        current_key = k
                i += 1
            out.append((name, kv))
    return out


def parse_axis_entries(block, problems=None, unknown=None, broken=None):
    """两域 scope 的轴条目统一视图：flow 与块式都接受，返回 {轴名: {"kv", "styles"}}。

    styles 出现多次 = 同一轴重复决策（V1 报错）；kv 合并两类写法的键值。
    行尾注释按 YAML 语义剥除后再匹配（引号内的 # 不算注释）；容器下写错的轴 id 记入
    unknown，problems 收集「`}` 之后有多余内容」这类无法解析的行——两者由调用方并入 V1。
    """
    problems = [] if problems is None else problems
    unknown = {} if unknown is None else unknown
    broken = broken if broken is not None else set()   # 行形态导致无法解析的轴：已单独报错，调用方不再重复报「轴缺失」
    entries = {}
    lines = [_cut_trailing_comment(l) for l in block.split("\n")]
    taken = set()
    for no, line in enumerate(lines):
        m = FLOW_LINE_RE.match(line)
        if not m or m.group(1) not in KNOWN_AXES:
            continue
        e = entries.setdefault(m.group(1), {"kv": {}, "styles": []})
        e["kv"].update(parse_flow_map(m.group(2)))
        e["styles"].append("flow")
        taken.add(no)
    for name, kv in _parse_block_axes(lines, taken, problems, unknown, broken):
        if name not in KNOWN_AXES:
            continue
        e = entries.setdefault(name, {"kv": {}, "styles": []})
        e["kv"].update(kv)
        e["styles"].append("block")
    for name, container in sorted(unknown.items()):
        problems.append(f"V1 未知轴 '{name}'（{container} 下）{_axis_id_hint(name)}")
    return entries


def extract_scope_blocks(text):
    """合并所有含 functional_scope:/type_scope:/depth_budget: 的 yaml 块。

    两域 scope 与 depth_budget（含 budget_review）可写进同一或不同代码块，均纳入检查；
    注意 full_axes 声明须用行内数组写法（与 test-strategy SKILL.md 示例一致），多行展开式不校验。
    """
    parts = [b for b in re.findall(r"```yaml\n(.*?)```", text, re.S)
             if "type_scope:" in b or "functional_scope:" in b or "depth_budget:" in b]
    return "\n".join(parts) if parts else None


def _unclosed_fence_line(text):
    """type_scope / functional_scope / depth_budget 是否落在一个没闭合的围栏里；是则返回开栏行号（从 1 起）。

    弱档实测（2026-12-01 发版前对照，6 份策略产出里 2 份）：模型开了 ```yaml 后忘记收尾，
    整份文档余下内容都成了代码块——校验器读不到其中的 type_scope，此前只报「未找到 yaml
    代码块」，把人引向补章节而不是补围栏。闭合围栏：同字符、长度不短于开栏、后面不带信息串。
    """
    fence = None   # [围栏字符, 开栏长度, 开栏行号, 块内是否出现 scope 键]
    for no, ln in enumerate(text.split("\n"), 1):
        m = re.match(r"^\s*(`{3,}|~{3,})", ln)
        if m:
            run = m.group(1)
            if fence is None:
                fence = [run[0], len(run), no, False]
            elif run[0] == fence[0] and len(run) >= fence[1] and not ln.strip()[len(run):].strip():
                fence = None
            continue
        if fence is not None and re.match(r"^\s*(?:type_scope|functional_scope|depth_budget)\s*:", ln):
            fence[3] = True
    return fence[2] if fence is not None and fence[3] else None


def _handoff_ref_exists(ref, base):
    """handoff_ref 是否指向真实存在的移交包（V5 断链实体核验）。

    解析顺序：绝对路径 → 策略文件同目录 → 当前工作目录；同目录/ cwd 下额外允许
    glob 形态（如 `专项移交_性能_*.yaml`，多份历史移交包并存时的写法）。
    模板占位符（含 `{` / `<`）一律视为未落盘。
    """
    ref = (ref or "").strip()
    if not ref or "{" in ref or "<" in ref:
        return False
    cands = [Path(ref)] if Path(ref).is_absolute() else [Path(base) / ref, Path.cwd() / ref]
    for c in cands:
        if c.exists():
            return True
        if any(ch in ref for ch in "*?["):
            parent = c.parent
            if parent.is_dir() and any(parent.glob(c.name)):
                return True
    return False


def validate_strategy(path, repo_root=None):
    errors, warnings = [], []
    # 统一换行（Windows 宿主产物的 CRLF 会让行锚定正则全部失配）
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    block = extract_scope_blocks(text)
    if block is None:
        if re.search(r"(?m)^[ \t]*(?:type_scope|functional_scope|depth_budget)[ \t]*:", text):
            # scope 键在文件里，但不在任何闭合的 ```yaml 块里：指出真正的原因
            open_line = _unclosed_fence_line(text)
            if open_line is not None:
                errors.append(
                    f"yaml 代码块未闭合：第 {open_line} 行的围栏没有结束标记，其中的 type_scope / depth_budget "
                    "校验器读不到（渲染时其后全文也会显示成代码）——在该 yaml 块末尾补一行 ``` 后重跑")
            else:
                errors.append("type_scope 写在 ```yaml 代码块之外——请放进一个闭合的 ```yaml 围栏里"
                              "（校验器只读 ```yaml 代码块；其他信息串的围栏与无围栏的缩进块都不读）")
            return errors, warnings
        # 单参数调用时可能是"误把用例文件当策略文件"——给可执行提示，而不是让人卡在
        # 「未找到 type_scope」这种与用例无关的错上（qa 阶段 3 判据曾这么写，实测踩到）
        if re.search(r"^\s*[-*]\s+(?:\*\*)?\s*TC-\d+-\d+", text, re.M):
            errors.append(
                "这个文件用的是例（含 TC 编号），而当前是**测试策略**校验模式——"
                "用例 Schema 校验需要两个参数：validate_schema.py {用例markmap} {测试用例.schema.yaml}")
        else:
            errors.append("未找到含 type_scope:/functional_scope: 的 yaml 代码块——测试策略必须包含类型域十轴决策（V1）")
        return errors, warnings
    # Risk Map 等级抽取：供 V4-终态留痕判定哪些轴挂着 Critical 风险；
    # 同时支持 yaml 块 id/level 分行（risk-model.md §4 权威格式）与行内同现（表格/散文）
    risk_levels, leveled = extract_risk_levels_detailed(text)
    gaps = sorted(set(RISK_ID_RE.findall(text)) - leveled)
    if gaps:
        shown = ", ".join(gaps[:8]) + ("…" if len(gaps) > 8 else "")
        warnings.append(
            f"风险编号 {shown} 无门禁等级依据（未提取到 Critical/High，记录中也无 "
            "level 字段）——对应风险不参与 V4-终态留痕与风险覆盖门禁，请核对 "
            "Risk Map 书写格式（支持 yaml 块 id 与 level 分行、表格行内同现两种形态）")

    def has_mark(items, marks):
        return any(mk in s for s in items for mk in marks)

    # V6（告警级）：范围假设声明——结构化字段优先，等价散文也算
    # （scope_assumption 不是十轴之一，故不走 entries；直接在 yaml 块与正文里找）
    _scope = ""
    m_scope = re.search(r"(?mi)^[ \t]*scope_assumption[ \t]*:[ \t]*(.+)$", block)
    if m_scope:
        _scope = m_scope.group(1).strip().strip("\"'")
    if not _scope:
        _scope = " ".join(re.findall(
            r"[^\n]*(?:范围假设|系统级黑盒|单元/集成[^\n]{0,20}开发侧|黑盒[^\n]{0,8}前提)[^\n]*", text))
    if not _scope.strip():
        warnings.append(
            "V6 缺范围假设声明（scope_assumption）——本策略限于系统级黑盒、单元/集成测试属开发侧职责、"
            "结论以此为前提；该声明决定报告结论的适用边界，请补一行（结构化字段或等价散文）")

    problems, unknown, broken = [], {}, set()
    entries = parse_axis_entries(block, problems, unknown, broken)
    errors.extend(problems)
    # 连字符 / 大小写变体的轴 id：缺失报错里点名文件里的实际写法，别让人对着「缺失」找不出原因
    misspelled = {k.lower().replace("-", "_"): k for k in unknown}
    for axis in TYPE_AXES:
        entry = entries.get(axis)
        if not entry:
            if axis in broken:
                continue   # 已按「行无法解析」单独报错，不再叠加一条「轴缺失」
            hint = f"（文件中写的是 '{misspelled[axis]}'，轴 id 须用下划线小写）" if axis in misspelled else ""
            errors.append(f"V1 轴缺失: {axis}{hint}（十轴必答；单行 flow 与块式书写均可，推荐 flow）")
            continue
        if len(entry["styles"]) > 1:
            errors.append(f"V1 {axis}: 出现 {len(entry['styles'])} 次——每轴只允许一处决策，重复轴请合并")
        kv = entry["kv"]
        decision = scalar(kv, "decision")
        if decision not in ("include", "exclude", "handoff"):
            errors.append(f"V1 {axis}: decision='{decision or '(缺)'}' 不在 include/exclude/handoff")
            continue

        if decision == "include":
            if not (list_items(kv.get("signals")) or list_items(kv.get("risk_refs"))):
                errors.append(f"V2 {axis}: include 但 signals / risk_refs 均为空（无证据纳入 = 过测）")
        elif decision == "exclude":
            rationale = scalar(kv, "rationale")
            if not rationale:
                errors.append(f"V3 {axis}: exclude 缺 rationale（无理由排除 = 漏测）")
            elif axis == "security_business" and not NON_WEB_API_RE.search(rationale):
                # 硬默认轴（矩阵 §4：Web/API 系统一律 standard，无排除出口）——
                # 脚本无法判定系统形态，故仅告警：排除仅在非 Web/API 系统成立，
                # rationale 未声明该依据时提示人工复核
                warnings.append(
                    f"V3 {axis}: exclude 但 rationale 未声明非 Web/API 依据——"
                    "该轴为硬默认轴（Web/API 系统无排除出口），请复核排除是否成立")
            scanned = list_items(kv.get("scanned"))
            if not scanned:
                errors.append(f"V3 {axis}: exclude 缺 scanned 清单（G 级 + S 级双记录）")
            else:
                if not has_mark(scanned, ("(G)", "G级", "G 级", "G:")):
                    errors.append(f"V3 {axis}: scanned 无 G 级扫描记录（G+S 双确认，缺 G 级 = 扫描未执行）")
                if "无代码" not in rationale and not has_mark(scanned, ("(S)", "S级", "S 级", "S:")):
                    errors.append(f"V3 {axis}: scanned 无 S 级复核记录（exclude 须 G+S 双确认，"
                                  "防脚本盲区制度化；无代码仓库场景须在 rationale 注明）")
        else:  # handoff
            if not scalar(kv, "executor"):
                errors.append(f"V5 {axis}: handoff 缺 executor")
            if not scalar(kv, "handoff_ref"):
                errors.append(f"V5 {axis}: handoff 缺 handoff_ref（移交包文件，防移交即消失）")

        if scalar(kv, "execution_status") == "blocked" and not scalar(kv, "todo"):
            errors.append(f"V5 {axis}: execution_status=blocked 缺 todo（向谁索取什么）")
        executor = scalar(kv, "executor")
        if decision == "include" and executor and executor != "agent" and not scalar(kv, "handoff_ref"):
            errors.append(f"V5 {axis}: include + 外部执行器({executor}) 缺 handoff_ref")
        # V5 断链实体核验（2026-11-09 补）：handoff_ref 此前只查"非空"，指向不存在的
        # 文件也能全绿——移交包"写了名字但没落盘"是本门要防的失败形态本身。
        # 解析基准：策略文件所在目录（任务产物同目录落盘），其次 cwd（跨目录调用时的宽容路径）。
        href = scalar(kv, "handoff_ref")
        if href and not _handoff_ref_exists(href, path.parent):
            errors.append(
                f"V5 {axis}: handoff_ref 指向的文件不存在：{href}（按测试策略文件所在目录解析）——"
                "移交包必须与策略一同落盘；若是模板占位符请替换为实际文件名并生成该文件")

    # V4：depth 枚举 + full 档逐行统计（functional_scope + type_scope 两域合并）
    full_axes = []
    critical_low_axes = []  # include 且挂 Critical 风险但 depth<full 的轴名——终态留痕候选
    for name, entry in entries.items():
        kv = entry["kv"]
        depth = scalar(kv, "depth")
        decision = scalar(kv, "decision")
        # depth 缺省警示：类型域 include 轴必须显式声明档位，否则绕过 full_axes/预算审计链；
        # exclude/handoff 轴按 schema 约定本就不写 depth（"不测"是范围决策），不告警防误伤
        if name in TYPE_AXES and not depth and decision not in ("exclude", "handoff"):
            warnings.append(
                f"V4 {name}: depth 缺省——档位未声明则不参与 full_axes/预算审计，"
                "请显式写入 full/standard/light（'不测'应表达为 exclude/handoff 并挂理由）")
        # 指涉真实性抽查：signals / scanned 中 "文件.ext:行号" 必须真实存在于仓库（告警级，
        # 抓"格式合规的幻觉证据"，见 --repo-root 参数说明）
        if repo_root is not None:
            check_path_refs(list_items(kv.get("signals")) + list_items(kv.get("scanned")),
                            repo_root, name, warnings)
        # V4-终态留痕候选：挂 Critical 风险却未给足深度的降档裁量，必须在 budget_review 留痕
        rids = [r.strip() for r in list_items(kv.get("risk_refs"))]
        if (decision == "include" and depth and depth != "full"
                and any(risk_levels.get(r) == "Critical" for r in rids)):
            critical_low_axes.append(name)
        if depth and depth not in DEPTHS:
            errors.append(f"V4 {name}: depth='{depth}' 不在 full/standard/light（'不测'是范围决策："
                          "功能域 include: false，类型域 decision: exclude/handoff，均须挂理由）")
        if depth == "full":
            full_axes.append(name)
            if not list_items(kv.get("risk_refs")):
                errors.append(f"V4 {name}: depth=full 但 risk_refs 为空（须挂风险编号作升档依据）")
    m_budget = re.search(r"full_axes:\s*\[([^\]]*)\]", block)
    if m_budget:
        declared = [x.strip() for x in m_budget.group(1).split(",") if x.strip()]
        if sorted(declared) != sorted(full_axes):
            errors.append(f"V4 depth_budget.full_axes {declared} 与实际 full 轴 {full_axes} 不一致")
    elif full_axes:
        # 实际存在 full 轴却检不出行内数组声明：或漏写、或用了多行展开式（后者不受支持），
        # 两种情况都令一致性核对失效——警示级提示人工补声明
        warnings.append(
            f"V4 未检出 depth_budget.full_axes 行内数组声明（实际 full 轴 {full_axes}）"
            "——缺声明或多行展开式（不受支持），无法核对一致性")
    if len(full_axes) > FULL_MAX and not re.search(r"^[ \t]*budget_review:", block, re.M):
        errors.append(f"V4 full 轴 {len(full_axes)} 个 > {FULL_MAX}（两域合并）："
                      "须触发预算裁决检查点并记录 budget_review（R6 > R1）")
    # V4-终态留痕：堵住"先超限触发裁决、再裁剪回 ≤3 后无迹可查"的逃逸窗口——
    # 每条 Critical 降档裁量都须在 budget_review 文本中留下轴名，不许无声消失
    if critical_low_axes:
        m_br = re.search(r"(?ms)^[ \t]*budget_review:[ \t]*(.*?)(?=^[ \t]*\w+:|\Z)", block)
        br_text = m_br.group(1) if m_br else ""
        for ax in critical_low_axes:
            if ax not in br_text:
                errors.append(
                    f"V4-终态 {ax}: include 且挂 Critical 风险但 depth 未达 full,"
                    " 且 budget_review 中无该轴的降档依据（深度降档属重大裁量，须留一行依据）")
    return errors, warnings


def build_arg_parser():
    """构造 CLI 参数解析器：位置文件参数个数区分两模式，可选增强参数可叠加。"""
    parser = argparse.ArgumentParser(
        description="Test Case Schema 校验器（模式一）+ 测试策略类型域校验（模式二）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__)
    parser.add_argument("files", nargs="+", metavar="文件",
                        help="1 个 = 测试策略.md（模式二）；2 个 = markmap + schema.yaml（模式一）")
    parser.add_argument("--strategy", metavar="PATH", default=None,
                        help="仅模式一：风险覆盖门禁——策略 Risk Map 中的 Critical/High 风险"
                             "必须被至少一条用例的 risk_ref 反向覆盖")
    parser.add_argument("--repo-root", metavar="DIR", default=None, dest="repo_root",
                        help="指涉真实性抽查：signals / code_refs 中 '文件.ext:行号' 形式的"
                             "引用须在该目录下真实存在（缺失告警）")
    return parser


def main(argv=None):
    """CLI 入口：按位置参数个数分发模式一/二，并叠加覆盖门禁与指涉抽查两项增强校验。"""
    args = build_arg_parser().parse_args(argv)
    paths = [Path(p) for p in args.files]
    repo_root = Path(args.repo_root) if args.repo_root else None
    strategy_md = Path(args.strategy) if args.strategy else None

    # 参数前置体检：目录/文件存在性在进任何业务校验前拦截
    if repo_root is not None and not repo_root.is_dir():
        print(f"错误: --repo-root 不是存在的目录: {repo_root}")
        return 1
    if len(paths) > 2:
        print(build_arg_parser().format_usage())
        print("错误: 文件参数最多 2 个（markmap + schema.yaml，或仅一个测试策略.md）")
        return 1
    for p in paths:
        if not p.is_file():
            print(f"错误: 文件不存在或不是普通文件 {p}")
            return 1
    if strategy_md is not None and len(paths) != 2:
        print("提示: --strategy 仅模式一（两个文件参数）生效，本次调用已忽略")
        strategy_md = None

    # ---------- 模式二：测试策略类型域校验（单文件参数） ----------
    if len(paths) == 1:
        p = paths[0]
        errors, warnings = validate_strategy(p, repo_root=repo_root)
        for e in errors:
            print(f"  ✗ {e}")
        for w in warnings:
            print(f"  ⚠ {w}")
        verdict = "✅ 类型域决策校验通过（V1–V6 + 终态留痕）" if not errors else f"✗ {len(errors)} 个错误"
        print(f"{verdict}: {p.name}")
        return 1 if errors else 0

    # ---------- 模式一：用例 Schema 校验（双文件参数） ----------
    md_path, yaml_path = paths
    errors, warnings = [], []
    for _p, _label in ((yaml_path, "schema"), (md_path, "markmap")):
        try:
            _p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            print(f"错误: {_label} 文件非 UTF-8 编码（{_p}）。"
                  "请以 UTF-8 重新保存后重试（Windows 记事本默认 ANSI/GBK）")
            return 1
    yaml_text = yaml_path.read_text(encoding="utf-8")
    md_text = md_path.read_text(encoding="utf-8")

    cases = []
    shared_pres = {}   # {前置原文: 模块名}：顶层 modules 表的共享前置，供去冗余复核
    parsed_ok = False   # 仅在 PyYAML 真正完成解析时置位（降级 lint 不算，防止误报零用例）
    try:
        import yaml  # type: ignore
        docs = [d for d in yaml.safe_load_all(yaml_text) if d is not None]
        for doc in docs:
            walk_cases(doc, cases)
            shared_pres.update(collect_shared_preconditions(doc))
        parsed_ok = True
    except ImportError:
        warnings.append("未安装 PyYAML，降级为基础 lint（引号配对 / 裸引号）")
        lint_yaml_basic(yaml_text, errors)
        # 门禁缺依赖 = 不能绿：降级 lint 只查引号，枚举 / 占位符 / TC 一致性 / 零用例防线
        # 全部没跑。此前无 PyYAML 仍输出「✅ 校验通过」exit 0，带 5 处错误的 schema 被放行
        # （2026-11-30 实测，系统 python3 通常不带 PyYAML）。记为错误：agent 看到的是
        # 「门禁没跑、去装依赖」，不是「schema 有错、去改文件」
        errors.append("Schema 门禁未执行：未安装 PyYAML，以上仅为引号配对的基础 lint"
                      "（枚举 / 占位符 / TC 一致性 / 零用例防线均未运行），不构成通过。"
                      "安装后重跑：python3 -m pip install pyyaml")
    except Exception as e:  # yaml.YAMLError 等
        errors.append(f"YAML 解析失败（检查转义纪律，见 core/schema-extraction.md）: {e}")

    # 零用例骗绿防线：YAML 合法但一条 TC 都没收集到（顶层 key 拼错/结构漂移的典型形态），
    # 直接判失败——格式合法的空产物是最常见的失败形态，不能让它全绿通过
    if parsed_ok and not cases:
        errors.append("schema 中未发现任何 TC 用例（检查顶层 key 是否为 cases、"
                      "结构是否符合 core/schema-extraction.md 的三层形态：strategy_ref / modules / cases）")

    for case in cases:
        check_case(case, errors, warnings)
        # 共享前置去冗余复核（case-format §5）：与模块级重复声明仅告警
        cid = str(case.get("id", "?"))
        for pre in as_list(case.get("preconditions")):
            if pre in shared_pres:
                warnings.append(
                    f"{cid}: 前置 '{pre}' 与模块级共享前置重复"
                    f"（module={shared_pres[pre]}），应只写该条特有部分")

    # 代码模式弱断言（schema-extraction「模式相关必填」）：markmap 顶部带测准声明即为
    # 代码模式，code_refs 与 evidence 三件套必填——字段留有"注明实现形态"的豁免出口，
    # 无法机械判定豁免是否成立，故为告警级，不做门禁
    if "测准声明" in md_text:
        for case in cases:
            cid = str(case.get("id", "?"))
            refs = case.get("code_refs")
            refs_items = refs if isinstance(refs, list) else ([refs] if refs else [])
            if not refs_items:
                warnings.append(
                    f"{cid}: 代码模式但 code_refs 为空——无代码位置即没有被审查资格"
                    "（确无一比一对应实现时注明实现形态，见 core/schema-extraction.md）")
            ev = case.get("evidence")
            if not isinstance(ev, dict) or not all(ev.get(k) for k in ("level", "source", "confidence")):
                warnings.append(
                    f"{cid}: 代码模式但 evidence 三件套（level/source/confidence）不全"
                    "（代码模式必填，见 core/schema-extraction.md）")

    if cases:
        yaml_ids = [c["id"] for c in cases]
        md_ids = extract_markmap_tcs(md_text)
        orphans = sorted(set(yaml_ids) - set(md_ids))
        missing = sorted(set(md_ids) - set(yaml_ids))
        for tc in orphans:
            errors.append(f"{tc}: schema 中存在但 markmap 无此用例（孤儿条目）")
        for tc in missing:
            warnings.append(f"{tc}: markmap 中存在但 schema 未抽取（遗漏，确认是否应抽取）")
        if len(yaml_ids) != len(set(yaml_ids)):
            dupes = sorted({t for t in yaml_ids if yaml_ids.count(t) > 1})
            errors.append(f"schema 中 id 重复: {', '.join(dupes)}")

    # 增强校验一：--strategy 风险覆盖门禁（证据链最后一环）
    if strategy_md is not None:
        check_risk_coverage(cases, strategy_md, errors, warnings)
    # 增强校验二：--repo-root 指涉抽查（code_refs 反幻觉锚点）
    if repo_root is not None:
        for case in cases:
            check_path_refs(as_list(case.get("code_refs")), repo_root,
                            str(case.get("id", "?")), warnings)

    for e in errors:
        print(f"  ✗ {e}")
    for w in warnings:
        print(f"  ⚠ {w}")
    n_ok = len(cases)
    verdict = "✅ 校验通过" if not errors else f"✗ {len(errors)} 个错误"
    print(f"{verdict}（用例 {n_ok} 条，错误 {len(errors)}，告警 {len(warnings)}）: {yaml_path.name}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
