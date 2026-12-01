#!/usr/bin/env python3
"""Skills 架构红线校验（CI 核心，也可本地跑）.

对齐 CONTRIBUTING.md 的架构红线与提交前自检：
  1. 每个 skill 目录的 SKILL.md frontmatter 含 name（与目录名一致）与 description（≤300 字符）；
     顶层键只能是 Agent Skills 规范六键（name / description / license / compatibility /
     metadata / allowed-tools），metadata 下 version / display-name / publisher 齐全
     （publisher 是安装器归属指纹：官方 skills-ref 与 Claude 打包校验对多余顶层键直接报错）
  2. SKILL.md ≤ 500 行（L2 工作流红线）
  3. 每个 skill 必须有 "When NOT to Use" 段（反触发边界）
  4. core/ 为纯共享引用层：SKILL.md 仅作安装依赖单元，必须声明不独立触发
  5. 引用的仓库内路径必须存在，且相对路径的书写基准 = 消费方 SKILL.md 所在目录
     （core/test-type-matrix.md 路径口径注；references/、templates/ 等子目录文件同样
     按此基准书写）。校验范围为 skills/ 下全部 .md（SKILL.md、references/、
     templates/、core/**）。识别三种形态：
     a) 反引号 + 前缀引用：`../`、`references/`、`templates/`、`core/`，
        兼容 core 文件的 skills 根相对写法
     b) 反引号 + 文件相对裸引用：core/**/*.md 内的 `x.md`、`methods/x.md`、`../x.md`
     c) markdown 链接（行内 ](...) 与引用式 [x]: path）/ html <img src> / <source srcset>
        （全 skills 范围；外链与纯锚点跳过；目标存在时同样过红线 6 归属判定）
     中文产物名与代码块内示例不在校验范围
  6. 禁止跨 skill 引用：任何 skill 的文件不得引用兄弟 skill 目录内的文件——
     被多 skill 消费的方法/格式/规则一律下沉 core/（skill 自包含红线）
  7. 各 SKILL.md frontmatter metadata.version ↔ package.json version ↔ CHANGELOG 同名定版小节三处同步（机械防线）
  8. eval/harness/*.json 与 eval/golden/*/annotation.json 必须是合法 JSON
  9. 产品自包含：skills/ 内不得引用 eval/ 等本地评测链路路径（公开分发面 = skills 产品本体）
 10. 跟踪面白名单：git 跟踪的每个文件必须落在白名单内（根目录既有文件 + 产品目录前缀）——
     临时文件、测试数据、实验报告、开发报告、开发计划等与 skills 无关的内容不得入库
 11. skills/ 下每个一级子目录必须含 SKILL.md（合法安装单元的最低形态；临时杂物不得放 skills/ 下）

用法：python3 scripts/validate_skills.py （仓库根或任意目录均可）
退出码：0 通过 / 1 有违规
"""
import json
import re
import subprocess
import sys
from pathlib import Path

try:
    import yaml  # noqa: N813 —— frontmatter 严格校验用（缺依赖 = 整门 FAIL，见 main）
except ImportError:
    yaml = None

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _gate_common import extract_local_refs, fence_error, find_git, mask_fenced, visible_lines  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
SKILLS_ROOT = REPO / "skills"   # 产品本体（13 个 skill + core/ 共享库）统一在此
MAX_LINES = 500
MAX_DESC_CHARS = 300
REF_PATTERN = re.compile(r"`((?:\.\./|references/|templates/|core/|scripts/)[\w./-]+\.(?:md|json|py|ya?ml))`")
CORE_BARE_PATTERN = re.compile(r"`((?:\.\./)?(?:[\w-]+/)*[\w-]+\.(?:md|py))`")
FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n", re.S)
# Agent Skills 规范（agentskills.io/specification）的顶层键是封闭集合：多出的键官方 skills-ref
# 校验器与 Claude 打包校验直接报 Unexpected fields。2026-12-01 前每个 SKILL.md 都带为腾讯 SkillHub
# 写入的 slug / displayName / version 三个非规范顶层键（官方校验 0/14 通过），现改为规范给的扩展点
# metadata（字符串键 → 字符串值）；SkillHub 发布所需的顶层字段由 scripts/build_skillhub.py 在发布时生成。
SPEC_TOP_LEVEL_KEYS = ("name", "description", "license", "compatibility", "metadata", "allowed-tools")
METADATA_KEYS = ("version", "display-name", "publisher")
PUBLISHER = "fishzjp/qa-skills"   # 归属指纹：install.sh / uninstall.sh / verify_install.py 同口径
SEMVER_RE = re.compile(r"\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?")
# 「`references/x.md`（第 2–3 节：判定树 + 证据表）」形态的节号指针：目标反引号引用 +
# 同行紧邻的第 N 节（含可选区间与可选关键词说明）。用于节号指针核对（check_section_pointers）。
SEC_PTR_PATTERN = re.compile(
    r"`((?:\.\./|references/|templates/|core/|scripts/)[\w./-]+\.(?:md|py|ya?ml))`"
    r"[^`\n]{0,80}?第\s*(\d+)\s*(?:[–—\-到至]\s*(\d+)\s*)?节"
    r"(?:\s*[：:]\s*([^()）\n]{1,80}))?"
)
# 「`references/x.md`（§2–3）」形态：仓内活跃写法（bug-analysis/regression-testing 等），
# 只做越界层核对（无关键词惯例），节号指针核对的双轨覆盖
SEC_PTR_SHA_PATTERN = re.compile(
    r"`((?:\.\./|references/|templates/|core/|scripts/)[\w./-]+\.(?:md|py|ya?ml))`"
    r"[^`\n]{0,80}?§\s*(\d+)(?:\s*[–—\-到至]\s*(\d+))?"
)

# 红线 10 白名单：白名单制而非黑名单关键词——临时文件命名不可枚举，
# 且 test-case-writing、report-template 等合法文件名含 test/report 字样会被关键词误杀。
# 新增合法产品路径时：同步扩展此处常量并登记 CONTRIBUTING.md 架构红线 8
# docs/ 整目录本地维护（规划文档与设计稿不入库，.gitignore 隔离），不设白名单
ALLOWED_ROOT_FILES = {
    ".gitignore", "AGENTS.md", "CHANGELOG.md", "CONTRIBUTING.md",
    "LICENSE", "README.en.md", "README.md", "RELEASING.md", "index.html",
    "install.sh", "llms.txt", "package.json", "uninstall.sh",
    "CONTRIBUTING.en.md", "requirements-dev.txt", ".editorconfig", ".gitattributes",
    # llms.txt：站点根机器可读摘要（AI 引擎/agent 检索面），随 pages.yml 与落地页一同部署
    # skills.sh.json：skills.sh 仓库页的分组展示配置（仅影响该站展示；一致性由 validate_repo 清单门校验）
    "skills.sh.json",
}
ALLOWED_DIR_PREFIXES = ("skills/", "scripts/", ".github/", ".dsh/", "assets/", "examples/", "tests/")


def skill_dirs():
    return sorted(d for d in SKILLS_ROOT.iterdir()
                  if d.is_dir() and (d / "SKILL.md").exists())


def owning_skill_dir(path: Path):
    """文件所属的 skill 目录（向上最近的含 SKILL.md 祖先）；core/ 等非 skill 路径返回 None。"""
    for p in path.parents:
        if p == SKILLS_ROOT:
            return None
        if (p / "SKILL.md").exists():
            return p
    return None


def check_frontmatter(text, dirname, errors):
    m = FRONTMATTER.match(text)
    if not m:
        errors.append(f"{dirname}/SKILL.md: 缺少 frontmatter（--- name/description ---）")
        return None
    fm = m.group(1)
    # 重复键检测：手写行解析取首个匹配、标准 YAML 解析 last-wins——同名键并存时
    # 校验口径与宿主解析结果分裂（2026-10-10 对抗审查：name 双写逃检）
    fm_keys = re.findall(r"^([A-Za-z][\w-]*):", fm, re.M)
    dupes = sorted({k for k in fm_keys if fm_keys.count(k) > 1})
    if dupes:
        errors.append(f"{dirname}/SKILL.md: frontmatter 存在重复键 {dupes}——"
                      "手写解析取首个、标准 YAML last-wins，宿主侧解析结果与校验口径分裂")
    name = re.search(r"^name:\s*(.+)$", fm, re.M)
    desc = _fm_scalar(fm, "description")
    # YAML 合法性门：手写行解析（上方 _fm_scalar）与标准解析器口径可能分裂——
    # 宿主侧（Claude Code / skills CLI / skills.sh）用标准 YAML 库，frontmatter
    # 写成合法 YAML 是"能被装上"的前提。2026-09-07 事故：plain scalar 内含 ": "
    # 的 description 手写解析放行、标准解析器全炸（0.8.0 短暂携带后 0.8.1 修复）。
    if yaml is not None:
        try:
            data = yaml.safe_load(fm)
        except Exception as e:
            errors.append(f"{dirname}/SKILL.md: frontmatter 不是合法 YAML（标准解析器拒绝，宿主将无法加载）: {e}")
            data = None
        if isinstance(data, dict):
            parsed_desc = data.get("description")
            if not isinstance(parsed_desc, str) or len(parsed_desc.strip()) < 20:
                errors.append(f"{dirname}/SKILL.md: frontmatter 经 YAML 解析后 description 缺失或过短")
            elif desc is not None and parsed_desc.strip() != desc.strip():
                errors.append(f"{dirname}/SKILL.md: description 手写解析值与 YAML 解析值不一致"
                              f"（口径漂移）：{desc[:40]!r} vs {parsed_desc[:40]!r}")
    if not name:
        errors.append(f"{dirname}/SKILL.md: frontmatter 缺 name")
    elif name.group(1).strip() != dirname:
        errors.append(f"{dirname}/SKILL.md: name '{name.group(1).strip()}' 与目录名 '{dirname}' 不一致")
    elif not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", dirname) or len(dirname) > 64:
        errors.append(f"{dirname}/SKILL.md: name '{dirname}' 不符合 Agent Skills 规范"
                      "（1–64 个小写字母 / 数字，单个连字符分隔、不首尾不连续）——宿主按此校验")
    # 规范封闭键集：多出的顶层键在官方 skills-ref 校验器 / Claude 打包校验里是硬错误（不是警告），
    # 而 Claude Code / skills CLI 本地装载时静默忽略——本地「能装上」不代表规范合法
    extra_keys = sorted(set(fm_keys) - set(SPEC_TOP_LEVEL_KEYS))
    if extra_keys:
        errors.append(f"{dirname}/SKILL.md: frontmatter 顶层键 {extra_keys} 不在 Agent Skills 规范允许集合内"
                      f"（{' / '.join(SPEC_TOP_LEVEL_KEYS)}）——官方 skills-ref 校验器与 Claude 打包校验直接报错，"
                      "扩展信息写进 metadata")
    license_ = _fm_scalar(fm, "license")
    if license_ != "MIT":
        errors.append(f"{dirname}/SKILL.md: frontmatter license 应为 MIT（与仓库 LICENSE 一致），当前 {license_!r}")
    # 归属指纹：install.sh / uninstall.sh / verify_install.py 都以「name 与目录名一致 + metadata.publisher」
    # 判定「这个单元是不是本框架装的」（兼容 ≤0.10.0 老安装的顶层 slug）。指纹缺失或漂移后升级被拒
    # （拒绝覆盖）、卸载不认领，所以在这里钉死；metadata 本身是规范里唯一的扩展点
    meta, meta_problems = _fm_metadata(fm)
    for p in meta_problems:
        errors.append(f"{dirname}/SKILL.md: frontmatter {p}")
    if meta is None:
        errors.append(f"{dirname}/SKILL.md: frontmatter 缺 metadata 映射——version / display-name / publisher "
                      "写在 `metadata:` 下的两空格缩进行里（规范顶层只允许六键）")
        meta = {}
    unknown_meta = sorted(set(meta) - set(METADATA_KEYS))
    if unknown_meta:
        errors.append(f"{dirname}/SKILL.md: metadata 含未约定键 {unknown_meta}（允许：{' / '.join(METADATA_KEYS)}；"
                      "新增须同步 install.sh / uninstall.sh / verify_install.py 与本门")
    if meta.get("publisher") != PUBLISHER:
        errors.append(f"{dirname}/SKILL.md: frontmatter 缺 metadata.publisher 或值不是 {PUBLISHER}——"
                      "安装器归属指纹，缺失将导致升级被拒、卸载不认领")
    if not (meta.get("display-name") or "").strip():
        errors.append(f"{dirname}/SKILL.md: frontmatter 缺 metadata.display-name（skill 的中文展示名）")
    version = (meta.get("version") or "").strip()
    if not version:
        errors.append(f"{dirname}/SKILL.md: frontmatter 缺 metadata.version（发版时与 package.json / CHANGELOG 同步）")
    elif not SEMVER_RE.fullmatch(version):
        errors.append(f"{dirname}/SKILL.md: metadata.version '{version}' 不是语义化版本号（如 0.10.1）")
    if yaml is not None and isinstance(data, dict):
        parsed_meta = data.get("metadata")
        if not isinstance(parsed_meta, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in parsed_meta.items()):
            errors.append(f"{dirname}/SKILL.md: frontmatter 经 YAML 解析后 metadata 不是字符串键值映射"
                          "（规范要求 map[string]string；数字 / 嵌套值要加引号）")
        elif parsed_meta != meta:
            errors.append(f"{dirname}/SKILL.md: metadata 手写解析值与 YAML 解析值不一致（口径漂移）："
                          f"{meta!r} vs {parsed_meta!r}")
    if not desc or len(desc.strip()) < 20:
        errors.append(f"{dirname}/SKILL.md: frontmatter 缺 description 或过短（需含触发词与反触发，≥20 字）")
    elif len(desc) > MAX_DESC_CHARS:
        errors.append(f"{dirname}/SKILL.md: description {len(desc)} 字符超过 {MAX_DESC_CHARS} 上限"
                      "（description 常驻每个会话上下文，机制细节移入正文 When to Use）")
    return version or None


def _fm_metadata(fm):
    """手写解析 frontmatter 的 `metadata:` 映射：只认其后连续的两空格缩进「键: 值」行。

    返回 (dict 或 None, 问题列表)；没有 metadata 键时 dict 为 None。值按 YAML 双引号 / 单引号 /
    裸标量三种形态剥壳——有 PyYAML 时 check_frontmatter 会再做一次标准解析比对。
    """
    lines = fm.split("\n")
    idx = next((n for n, l in enumerate(lines) if l.rstrip() == "metadata:"), None)
    if idx is None:
        return None, []
    out, problems = {}, []
    for l in lines[idx + 1:]:
        if not l.strip():
            continue
        if not l.startswith(" "):
            break   # 缩进结束 = 映射结束（遇到下一个顶级键）
        m = re.fullmatch(r"[ \t]+([A-Za-z][\w-]*):[ \t]*(.*)", l)
        if not m:
            problems.append(f"metadata 行不是「缩进 + 键: 值」形态：{l.strip()!r}")
            continue
        k, v = m.group(1), m.group(2).strip()
        if k in out:
            problems.append(f"metadata 重复键 {k!r}（手写解析取首个、标准 YAML last-wins）")
            continue
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            try:
                v = json.loads(v) if v[0] == '"' else v[1:-1]
            except json.JSONDecodeError:
                problems.append(f"metadata.{k} 的双引号值不是合法的转义字符串：{v}")
                continue
        out[k] = v
    return out, problems


def _fm_scalar(fm, key):
    """读取 frontmatter 单值标量，兼容 YAML 块标量（| / > 及其 chomp 变体）——
    仅取首行的正则会把多行 description 整体漏出 300 字符上限检查。"""
    m = re.search(rf"^{key}:[ \t]*(.*)$", fm, re.M)
    if not m:
        return None
    val = m.group(1).strip()
    if re.fullmatch(r"[|>](?:\d?[+-]?|[+-]?\d?)", val):
        folded = []
        for line in fm[m.end():].splitlines():
            if line.startswith((" ", "\t")):
                folded.append(line.strip())
            elif line.strip():
                break  # 下一顶级 key，块标量结束
        # `|` 字面块保留换行、`>` 折叠块空格连接——混用空格折叠会让多行 `|` 值
        # 恒与 YAML 解析值不一致（2026-10-10 二轮审查：`|` 块恒报口径漂移误拒）
        val = ("\n" if val[0] == "|" else " ").join(folded)
    else:
        # 引号包裹标量：剥配对包裹引号并做对应反转义（与 dsh parseSkill 同口径），
        # 300 字符上限按 YAML 解析后的内容长度计——与标准解析器一致
        if len(val) >= 2 and val[0] == '"' and val[-1] == '"':
            val = val[1:-1].replace('\\"', '"').replace("\\\\", "\\")
        elif len(val) >= 2 and val[0] == "'" and val[-1] == "'":
            val = val[1:-1].replace("''", "'")
    return val

def resolve_ref(md_path: Path, ref: str):
    """按项目路径约定解析文档内相对引用。

    约定（见 core/test-type-matrix.md）：相对路径的基准 = 消费方 SKILL.md 所在目录，
    即引用文件所属 skill 的根目录（references/、templates/ 等子目录文件同样如此）。
    返回 (resolved_path, basis)：basis ∈ {"convention", "self", None}——
    convention=约定基准命中；self=仅文件自身基准命中（违反约定，由调用方定级）；
    None=都不存在。core/ 文件（含 methods/ 等子目录）无单一消费方 skill——core 自身的
    SKILL.md 只是安装依赖单元而非工作流消费方——其内部相对路径按文件自身解析即约定
    （另作 SKILLS_ROOT 兜底，兼容 skills 根相对写法）。
    """
    md_real = md_path.resolve()
    in_core = md_real.is_relative_to((SKILLS_ROOT / "core").resolve())
    owner = None if in_core else owning_skill_dir(md_path)
    candidates = []  # (基准目录, basis)
    if owner is not None and owner != md_path.parent:
        candidates.append((owner, "convention"))
    # 文件自身基准：SKILL.md 本身（owner==parent）与 core/ 文件（无 owner）时即约定基准，
    # 其余（references/、templates/ 子目录文件）命中则属违反约定
    self_is_convention = owner is None or owner == md_path.parent
    candidates.append((md_path.parent, "convention" if self_is_convention else "self"))
    if owner is None:  # core/ 文件：skills 根相对写法兜底（历史兼容）
        candidates.append((SKILLS_ROOT, "convention"))
    for base, basis in candidates:
        target = base / ref
        if target.exists():
            return target, basis
    return None, None


def check_target(md_path, ref, errors, line_no=None):
    """引用目标存在性 + 路径约定 + 跨 skill 红线（红线 5/6）。line_no 仅供报错定位。"""
    where = f"{md_path.relative_to(REPO)}" + (f":{line_no}" if line_no else "")
    target, basis = resolve_ref(md_path, ref)
    if target is None:
        err = f"{where}: 引用的文件不存在 `{ref}`"
        if err not in errors:
            errors.append(err)
        return
    if basis == "self":
        # 按"相对消费方 SKILL.md"约定解析不到、仅按文件自身解析得到——目标虽在，
        # 但 agent 以文件自身为基准解析时行为与写法绑定，两套基准并存是解析歧义源
        err = (f"{where}: 路径基准违反约定 `{ref}`——文档内相对路径应相对消费方 "
               f"SKILL.md 所在目录书写（见 core/test-type-matrix.md 路径口径注）")
        if err not in errors:
            errors.append(err)
        return
    target = target.resolve()
    root = SKILLS_ROOT.resolve()   # resolve 统一符号链接展开（macOS /var 等），否则前缀判定失效
    if not target.is_relative_to(root):
        return
    if target.is_relative_to(root / "core"):
        return  # core 共享层：其 SKILL.md 仅为安装依赖单元，不算跨引用
    # 两侧统一 resolve 后比较：macOS tempdir（/var → /private/var）这类 symlink 环境
    # 下，未 resolve 的 md_path 与已 resolve 的 target 会把同 skill 误判成跨引用
    src_owner = owning_skill_dir(md_path.resolve())
    tgt_owner = owning_skill_dir(target)
    if tgt_owner is not None and tgt_owner != src_owner:
        bad = f"{where}: 跨 skill 引用 `{ref}`（属于 {tgt_owner.name}/）——被多 skill 消费的内容应下沉 core/"
        if bad not in errors:
            errors.append(bad)


def check_references(md_path, errors):
    """反引号引用（前缀形态全库 skills/**/*.md + 裸相对形态仅 core），报错带行号。

    fenced code block 内的示例写法不在校验范围（与 docstring 口径一致）。
    """
    in_core = md_path.resolve().is_relative_to((SKILLS_ROOT / "core").resolve())
    for i, line in visible_lines(md_path.read_text(encoding="utf-8")):
        for m in REF_PATTERN.finditer(line):
            check_target(md_path, m.group(1), errors, i)
        if in_core:
            for m in CORE_BARE_PATTERN.finditer(line):
                ref = m.group(1)
                if "/" not in ref and not ref.startswith("../"):
                    continue  # 纯文件名提及（无路径成分）不强制视为引用，避免误伤术语
                check_target(md_path, ref, errors, i)


def check_md_links(md_path, errors):
    """markdown 链接（行内 + 引用式定义）/ html img 目标的本地存在性（外链、锚点、
    含占位符的模板串跳过；不限后缀——.png/.sh/.html 等资产链接断链同样红，
    2026-10-10 对抗审查：此前只查 md/py/yaml/json 后缀，其余后缀断链照绿）。

    目标存在时同样过红线 6 归属判定——防止用链接形态绕过反引号形态的跨 skill 检查。
    """
    rel = md_path.relative_to(REPO)
    for line_no, raw, path in extract_local_refs(md_path.read_text(encoding="utf-8")):
        if any(ch in path for ch in "{}<>:*|"):
            continue  # 模板占位符 / 通配描述不在校验范围
        if not (md_path.parent / path).exists():
            errors.append(f"{rel}:{line_no}: 链接目标不存在 ({raw})")
        else:
            check_target(md_path, path, errors, line_no)


def check_when_not_to_use(text, dirname, errors):
    """红线 3：When NOT to Use——锚定真实二级标题形态，防 code fence 示例或正文顺带
    提及骗过朴素子串闸（基于掩码文本，围栏示例内的标题不算数）；且段体非空
    （剥 HTML 注释后判空——纯注释段体渲染为空，反触发边界同样退化归零；
    2026-10-10 审查：此前只查标题存在不查内容）。
    """
    text = mask_fenced(text)
    m = re.search(r"^## +When NOT to Use\s*$", text, re.M)
    if not m:
        errors.append(f"{dirname}/SKILL.md: 缺 '## When NOT to Use' 二级标题段（须指明交给哪个 skill）")
        return
    tail = text[m.end():]
    nxt = re.search(r"^## ", tail, re.M)
    body = tail[:nxt.start()] if nxt else tail
    body = re.sub(r"<!--.*?-->", "", body, flags=re.S)
    if not body.strip():
        errors.append(f"{dirname}/SKILL.md: 'When NOT to Use' 段内容为空（须指明交给哪个 skill）")


def _numbered_h2s(text):
    """二级标题的编号映射 {节号: 标题文本}——`## 2. 判定树` / `## 2 判定树` 形态。"""
    secs = {}
    for m in re.finditer(r"^##\s+(\d+)[.、]?\s*(.+)$", text, re.M):
        secs[int(m.group(1))] = m.group(2).strip()
    return secs


def check_section_pointers(md_path, errors):
    """节号指针核对：「`references/x.md`（第 2–3 节：判定树 + 证据表）」形态与目标
    文件实际节序比对——引用检查此前只查路径存在性，不查"§N 指向的是不是声称的内容"，
    属结构绿、语义漂（2026-10-10 对抗审查：flaky-playbook 判定树+证据表实际在 §2–3
    而 SKILL.md 写 1–2；triage 三层分工 §7 写成 §6）。

    两层核对：①范围越界（第 N 节 ≤ 目标最大编号节）；②带关键词说明的指针
    （「第 a–b 节：kw1 + kw2」）按 + 、／ 拆词，须命中引用范围节标题的并集。
    §N 形态（仓内活跃写法）纳入越界层。目标节图基于掩码文本——围栏内伪标题
    投毒可抬高节图骗过越界、或覆盖真节题制造误报（2026-10-10 二轮审查实测）。
    无编号节的文档、无反引号路径的口语化指针不在核对范围（宁漏勿误）。
    """
    for i, line in visible_lines(md_path.read_text(encoding="utf-8")):
        for m in SEC_PTR_SHA_PATTERN.finditer(line):
            ref, start, end = m.group(1), int(m.group(2)), m.group(3)
            target, _basis = resolve_ref(md_path, ref)
            if target is None:
                continue
            secs = _numbered_h2s(mask_fenced(target.read_text(encoding="utf-8")))
            if not secs:
                continue
            end_n = int(end) if end else start
            if start > max(secs) or end_n > max(secs):
                errors.append(f"{md_path.relative_to(REPO)}:{i}: 节号指针越界 `{ref}` §{start}"
                              + (f"–{end_n}" if end else "") + f"——目标实际节号 1–{max(secs)}")
        for m in SEC_PTR_PATTERN.finditer(line):
            ref, start, end, kw = m.group(1), int(m.group(2)), m.group(3), m.group(4)
            target, _basis = resolve_ref(md_path, ref)
            if target is None:
                continue  # 路径不存在由红线 5 报，这里不重复
            secs = _numbered_h2s(mask_fenced(target.read_text(encoding="utf-8")))
            if not secs:
                continue  # 目标无编号节（清单型文档），无从核对
            where = f"{md_path.relative_to(REPO)}:{i}"
            end_n = int(end) if end else start
            scope = f"第 {start}" + (f"–{end_n}" if end else "") + " 节"
            if start < 1 or end_n > max(secs):
                errors.append(f"{where}: 节号指针越界 `{ref}` {scope}——目标实际节号 1–{max(secs)}")
                continue
            if kw:
                titles = " ".join(secs.get(n, "") for n in range(start, end_n + 1))
                miss = [w for w in (k.strip() for k in re.split(r"\s*[+＋、／/]\s*", kw))
                        if len(w) >= 2 and w not in titles]
                if miss:
                    errors.append(f"{where}: 节号指针与目标节题不符 `{ref}` {scope}"
                                  f"——关键词 {'、'.join(miss)} 不在节题「{titles.strip()}」中")


def check_versions(errors, versions):
    """红线 7：SKILL.md frontmatter version ↔ package.json 三处同步。

    versions 为 (skill 目录名, frontmatter version 或 None)，由 main 循环
    解析 frontmatter 时顺带收集，避免二次解析。

    三处同步含 CHANGELOG 定版小节存在性（RELEASING §2 声称"由本规则机械强制"，
    2026-10-10 对抗审查发现实现只比 SKILL↔package.json——补齐使名实相符）；
    package.json / CHANGELOG 缺失 = 门没法跑 = FAIL 而非跳过（fail-loud 口径）。
    """
    pkg = REPO / "package.json"
    if not pkg.exists():
        errors.append("package.json: 缺失——版本一致性校验无法执行（跟踪面应有文件缺失，先查 git status）")
        return
    try:
        pkg_version = json.loads(pkg.read_text(encoding="utf-8"))["version"]
    except (json.JSONDecodeError, KeyError) as e:
        errors.append(f"package.json: 无法读取版本号（{e}）")
        return
        for name, v in versions:
            if v != pkg_version:
                errors.append(f"{name}/SKILL.md: frontmatter metadata.version '{v}' 与 package.json '{pkg_version}' 不一致"
                              "（发版时三处同步：全部 SKILL.md / package.json / CHANGELOG）")
    changelog = REPO / "CHANGELOG.md"
    if not changelog.exists():
        errors.append("CHANGELOG.md: 缺失——版本一致性校验无法执行")
    else:
        # 掩码 + 节界锚定：围栏内的伪节头不算数、[0.9.0]-rc1 前缀不顶替定版节
        #（2026-10-10 二轮对抗审查实测构造）
        body = mask_fenced(changelog.read_text(encoding="utf-8"))
        if not re.search(rf"^## \[{re.escape(pkg_version)}\](?:[ \t]|$)", body, re.M):
            errors.append(f"CHANGELOG.md: 缺 [{pkg_version}] 定版小节"
                          "（发版时三处同步：全部 SKILL.md / package.json / CHANGELOG）")


JUNK_SUFFIXES = (".orig", ".rej", ".tmp", ".bak", ".swp", ".pyc", ".log", ".DS_Store")


def payload_shape_error(f, root=None):
    """skills/ 发布载荷的文件形态；合规返回 None，否则返回违规说明。

    skills/ 随安装器整体复制（cp -R），白名单内的前缀制在这里不够严：合并残留（.orig / .rej）、
    临时文件、二进制、嵌套的 SKILL.md 都会原样进入用户宿主目录，verify_install 还会要求它们
    在场（2026-11-30 变异审计：四类全部逃逸，安装冒烟照绿）。
    """
    if not f.startswith("skills/"):
        return None
    name = f.rsplit("/", 1)[-1]
    if name == "SKILL.md":
        if f.count("/") != 2:
            return f"{f}: SKILL.md 只能出现在 skills/<单元>/ 一层——嵌套的 SKILL.md 会被宿主当成独立 skill"
        return None
    if name.endswith(JUNK_SUFFIXES) or name == "Thumbs.db":
        return (f"{f}: 合并残留 / 临时文件不得入库——skills/ 随安装器整体复制，"
                "会原样进入用户的宿主 skills 目录")
    try:
        head = (Path(root or REPO) / f).read_bytes()[:8192]
    except OSError:
        return None
    if b"\0" in head:
        return f"{f}: 二进制文件不得放在 skills/——发布载荷只含文本指令与脚本"
    return None


def check_tracked_files(errors):
    """红线 10：仓库跟踪面白名单——git ls-files 全量枚举，白名单外即违规。

    白名单内的 skills/ 文件另过发布载荷形态检查（payload_shape_error）。
    无 git 环境时显式打印跳过并明示，避免静默空转假绿。
    """
    git = find_git()
    if not git:
        print("(i) 未检出 git——跳过跟踪面白名单校验")
        return
    r = subprocess.run([git, "ls-files", "-z"], cwd=REPO, capture_output=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        errors.append(f"跟踪面白名单: git ls-files 执行失败（{r.stderr.strip()}）")
        return
    # -z：NUL 分隔输出，关闭 core.quotePath 的非 ASCII 八进制转义（中文路径可读）
    for f in r.stdout.split("\0"):
        f = f.strip()
        if not f:
            continue
        if f in ALLOWED_ROOT_FILES or f.startswith(ALLOWED_DIR_PREFIXES):
            shape = payload_shape_error(f)
            if shape:
                errors.append(shape)
            continue
        errors.append(f"{f}: 不在跟踪面白名单内——临时文件 / 测试数据 / 实验报告 / 开发报告 / 开发计划"
                      "等与 skills 无关内容禁止入库（确属产品内容：扩展 validate_skills.py 白名单常量"
                      "并在 CONTRIBUTING.md 架构红线 8 登记）")


def main():
    errors = []

    # frontmatter YAML 合法性门依赖 PyYAML——缺依赖 = 门没跑 = 不能绿（与 validate_repo 同口径）
    if yaml is None:
        print("FAIL: PyYAML 未安装，frontmatter YAML 合法性门无法执行（pip install \"pyyaml>=6.0\"）。"
              "缺失依赖时放行 = 非法 frontmatter 会被标准解析器宿主静默拒载（2026-09-07 事故口径），按 fail-loud 处理。")
        return 2

    # 红线 11：skills/ 下每个一级子目录必须含 SKILL.md——skill 目录的最低合法形态
    #（core 亦满足；临时杂物放 skills/ 下会逃过全部 per-skill 红线）
    for d in sorted(SKILLS_ROOT.iterdir()):
        if d.is_dir() and not (d / "SKILL.md").exists():
            errors.append(f"skills/{d.name}/: 目录缺 SKILL.md——skill 目录必须含 SKILL.md"
                          "（临时/非产品内容勿放 skills/ 下）")

    # 红线 4：core/ 是纯共享引用层——SKILL.md 允许存在（作为安装器可识别的依赖单元），
    # 但必须声明"不独立触发"，防止共享知识库被当成面向任务的 skill 使用
    core_sk = SKILLS_ROOT / "core" / "SKILL.md"
    if core_sk.exists():
        core_text = core_sk.read_text(encoding="utf-8")
        if ("不要独立触发" not in core_text) or ("When NOT to Use" not in core_text):
            errors.append("skills/core/SKILL.md: 必须声明不独立触发（description + When NOT to Use 段）")

    versions = []
    for d in skill_dirs():
        sk = d / "SKILL.md"
        text = sk.read_text(encoding="utf-8")
        # 红线 1：frontmatter（返回的 version 供红线 7 一致性检查复用）
        versions.append((d.name, check_frontmatter(text, d.name, errors)))
        # 红线 2：行数
        n = len(text.splitlines())
        if n > MAX_LINES:
            errors.append(f"{d.name}/SKILL.md: {n} 行超过 {MAX_LINES} 行红线（方法细节下沉 references/ 或 core/）")
        # 红线 3：When NOT to Use（标题存在 + 段体非空）
        check_when_not_to_use(text, d.name, errors)

    # 围栏闭合自检：未闭合围栏会让其后内容对引用检查静默不可见——先显式报出，
    # 不让掩码的保守行为吞掉区间内的坏引用（fail-loud，2026-10-10 审查加固）
    all_mds = sorted(SKILLS_ROOT.rglob("*.md"))
    n_fence = 0
    for md in all_mds:
        fe = fence_error(md.read_text(encoding="utf-8"))
        if fe:
            errors.append(f"{md.relative_to(REPO)}:{fe[0]}: 未闭合的 fenced code block（{fe[1]}）"
                          "——其后内容对引用检查静默不可见，先修围栏")
            n_fence += 1

    # 红线 5/6：skills/ 下全部 .md 的引用检查（SKILL.md、references/、templates/、core/ 一次遍历）
    for md in all_mds:
        check_references(md, errors)

    # 红线 5c：全库 markdown 链接存在性（不限后缀）+ 归属判定
    for md in all_mds:
        check_md_links(md, errors)

    # 节号指针核对（结构绿、语义漂防线）：在引用存在性之后跑——路径存在才谈节号对不对
    for md in all_mds:
        check_section_pointers(md, errors)

    # 红线 7：版本一致性
    check_versions(errors, versions)

    # 红线 9：产品自包含——skills/ 内不得引用 eval/ 等本地评测链路路径
    #（\b 收紧：evaluation / retrieval / medieval 等词不触发）
    for md in sorted(SKILLS_ROOT.rglob("*.md")):
        for i, line in enumerate(md.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"\beval/", line, re.IGNORECASE):
                errors.append(f"{md.relative_to(REPO)}:{i}: 引用本地评测链路路径 eval/"
                               "（skills 必须自包含，评测依赖不得进产品）")

    # JSON 合法性（harness 配置 + golden 标注；归档运行结果不在此范围）
    # eval/ 为维护者本地评测链路，公开检出中不存在则跳过并明示，避免静默空转假绿
    checked_json = 0
    for pattern in ("eval/harness/*.json", "eval/golden/*/annotation.json"):
        for f in REPO.glob(pattern):
            checked_json += 1
            try:
                json.loads(f.read_text(encoding="utf-8"))
            except json.JSONDecodeError as e:
                errors.append(f"{f.relative_to(REPO)}: 非法 JSON（{e}）")
    if checked_json == 0 and not (REPO / "eval").exists():
        print("(i) 未检出 eval/（本地评测链路不随仓库分发）——跳过 JSON 校验")

    # 红线 10：跟踪面白名单——临时文件 / 测试数据 / 实验·开发报告 / 开发计划等不得入库
    check_tracked_files(errors)

    skills = [d for d in skill_dirs() if d.name != "core"]
    n_core = sum(1 for m in all_mds if m.resolve().is_relative_to((SKILLS_ROOT / "core").resolve()))
    print(f"校验 {len(skills)} 个 skill + core/ {n_core} 个共享文档（引用校验覆盖全部 {len(all_mds)} 个 md）")
    if errors:
        print(f"\n❌ {len(errors)} 处违规：")
        for e in errors:
            print(f"  - {e}")
        return 1
    print("✅ 架构红线全部通过（frontmatter / ≤500 行 / When NOT to Use / core 依赖单元声明 / "
          "引用完整含 md 链接与引用式定义 / 无跨 skill 引用 / 版本一致 / JSON 合法 / 无 eval 越界引用 / "
          "跟踪面白名单 / skills 目录形态）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
