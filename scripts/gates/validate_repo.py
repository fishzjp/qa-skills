#!/usr/bin/env python3
"""仓库面守门（CI 第二道门，与 skills 内容红线 validate_skills.py 分工）.

validate_skills 守 skills/ 内容架构；本脚本守"仓库机体"——以下此前无人机查、坏了照绿的面：
  1. Python 语法：git 跟踪的全部 .py 可编译（此前只有被单测导入的脚本被覆盖，
     新增脚本写错语法 CI 照绿）
  2. YAML 合法性：git 跟踪的全部 .yml/.yaml 可解析（ci/pages workflow、labeler、
     ISSUE 模板、dsh cordis 补丁）。语法坏掉的 pages.yml 这类 paths 触发的 workflow
     会静默不跑且没有红叉——最典型的骗绿形态
  3. JSON 合法性：git 跟踪的全部 .json（package.json）
  4. 门面文档相对链接：git 跟踪的全部 .md（README 双语 / CONTRIBUTING / RELEASING /
     CHANGELOG / AGENTS / examples / .github 模板）的 ](...) 链接与 <img src> /
     <source srcset> 的本地目标必须存在（外链、锚点、data: 跳过；此前只扫根目录
     *.md，examples/ 与 .github/ 处于门禁真空——2026-10-10 对抗审查）
  5. 落地页资产：website/index.html 引用的本地 src/href/srcset 必须存在。pages.yml 只负责搬运
     （cp 不校验引用完整性），引用了不存在的配图 = CI 绿、线上破图
  6. 落地页静态双语对：website/index.html 的 zh-only / en-only 计数相等且序列相邻交替
     （成对性此前只活在提交信息里的人工实测，缺一半照绿——2026-10-10 对抗审查）
  7. 落地页 JSON-LD softwareVersion 与 package.json version 一致
     （GEO 层机器可读事实不得陈旧，曾停更两个版本）
  8. skill 清单一致性：README 双语的徽章计数与技能表、llms.txt 的 Skills 小节与计数、
     package.json 的计数与 private、core/SKILL.md 索引、落地页的技能目录 / 跑马灯 / 计数、
     issue 模板的问题区域下拉、dsh 插件头注释——各自陈述的 skill 数量与名称必须与 skills/ 下
     实际单元一致（此前只靠 RELEASING.md §2 的人工同步表；新增第 13 个 skill 后徽章仍写 12、
     下拉缺一项，全部校验照绿——2026-11-30 变异审计）

无 git 环境时 git 类校验显式打印跳过（不静默假绿）；未装 PyYAML 时 YAML 门 **FAIL 而非跳过**
（2026-09-03 骗绿事故后的纪律：门禁缺依赖 = 门没跑 = 不能绿。CI 由「安装测试依赖」步骤保证）。
用法：python3 scripts/gates/validate_repo.py（仓库根或任意目录均可）
退出码：0 通过 / 1 有违规
"""
import json
import os
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

try:
    import yaml  # type: ignore
except ImportError:
    yaml = None

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _gate_common import extract_local_refs, fence_error, find_git  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
SITE_PAGE = "website/index.html"   # 落地页源文件（仓内路径）：资产 / 双语对 / JSON-LD / 清单各门的统一入口
SITE_BUILDER = "scripts/build/build_site.py"


def tracked_files(suffixes, errors):
    """git ls-files 枚举跟踪文件并按后缀过滤；无 git 返回 None（调用方显式跳过）。"""
    git = find_git()
    if not git:
        return None
    r = subprocess.run([git, "ls-files", "-z"], cwd=REPO, capture_output=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        errors.append(f"git ls-files 执行失败（{r.stderr.strip()}）")
        return None
    # -z：NUL 分隔输出，关闭 core.quotePath 的非 ASCII 八进制转义（中文路径可读）
    return [f for f in r.stdout.split("\0") if f and f.endswith(tuple(suffixes))]


def check_python(root, files, errors):
    """跟踪 .py 全部可编译；统一 UTF-8（utf-8-sig 容忍 BOM）。"""
    n = 0
    for f in files:
        try:
            text = (root / f).read_text(encoding="utf-8-sig")
        except UnicodeDecodeError as e:
            errors.append(f"{f}: 非 UTF-8 编码（{e}）——Python 源码统一 UTF-8")
            continue
        try:
            compile(text, str(root / f), "exec")
        except SyntaxError as e:
            errors.append(f"{f}: Python 语法错误（行 {e.lineno}：{e.msg}）")
        n += 1
    return n


def check_yaml(files, errors):
    n = 0
    if yaml is None:
        # 门禁缺依赖 = 门没跑 = 不能绿（2026-09-03 validate_schema 降级骗绿事故同族）。
        # CI 由「安装测试依赖」步骤保证；本地裸环境 pip install pyyaml 后重跑。
        errors.append("未安装 PyYAML——YAML 合法性门无法执行（pip install pyyaml 后重跑；"
                      "workflow 由「安装测试依赖」步骤保证）")
        return 0
    for f in files:
        try:
            text = (REPO / f).read_text(encoding="utf-8-sig")
        except UnicodeDecodeError as e:
            errors.append(f"{f}: 非 UTF-8 编码（{e}）")
            continue
        try:
            list(yaml.safe_load_all(text))
        except yaml.YAMLError as e:
            errors.append(f"{f}: YAML 解析失败（{str(e).splitlines()[0]}）")
        n += 1
    return n


def check_json(files, errors):
    n = 0
    for f in files:
        try:
            json.loads((REPO / f).read_text(encoding="utf-8-sig"))
        except UnicodeDecodeError as e:
            errors.append(f"{f}: 非 UTF-8 编码（{e}）")
        except json.JSONDecodeError as e:
            errors.append(f"{f}: 非法 JSON（{e}）")
        n += 1
    return n


def check_md_links(root, files, errors):
    """git 跟踪全部 .md 的本地链接 / 图片目标存在性（相对基准 = 文件所在目录；
    前导 / 的目标按仓库根基准——GitHub 渲染语义，此前误按文件所在目录误报；
    无 git 时退化只扫根目录 *.md，显式打印跳过面）。
    附带围栏闭合自检：未闭合围栏会让其后链接静默逃检（本批扩面自带的缺口，
    2026-10-10 二轮对抗审查实测构造确认）。"""
    if files is None:
        files = [p.name for p in sorted(root.glob("*.md"))]
        print("(i) 未检出 git——md 链接校验只扫根目录（examples/、.github/ 等不在范围）")
    n = 0
    for rel in files:
        md = root / rel
        text = md.read_text(encoding="utf-8-sig")
        fe = fence_error(text)
        if fe:
            errors.append(f"{rel}:{fe[0]}: 未闭合的 fenced code block（{fe[1]}）"
                          "——其后链接静默逃检，先修围栏")
        for line_no, raw, path in extract_local_refs(text):
            n += 1
            base = root if path.startswith("/") else md.parent
            if not (base / path.lstrip("/")).exists():
                errors.append(f"{rel}:{line_no}: 链接目标不存在 ({raw})")
    return n


def check_html_assets(root, errors):
    """index.html 引用的本地资源存在性（相对页面所在目录解析；落地页只发布 index.html + assets/，
    引用断了就是线上破图）。"""
    page = root / SITE_PAGE
    if not page.exists():
        print(f"(i) 未检出 {SITE_PAGE}——跳过落地页资产校验")
        return 0
    # 站点根 = 页面所在目录（部署后即 _site/）：相对路径与 / 开头的站点根绝对路径都落在这里
    site_root = Path(os.path.normpath(page.parent))
    n = 0
    for line_no, raw, path in extract_local_refs(page.read_text(encoding="utf-8-sig")):
        n += 1
        # Static language route is generated from index.html by the site builder.
        if path == "en/" and (root / SITE_BUILDER).is_file():
            continue
        # 相对页面所在目录解析，与部署布局同构（_site/index.html 与 _site/assets/ 同级）；
        # 页面不在仓库根时按仓库根解析会误报 / 误放行（2026-12-01 目录重构实测）。
        # 站点根之上不存在任何东西：../ 逃逸引用上线必破，即便目标在仓库里碰巧存在
        target = Path(os.path.normpath(site_root / path.lstrip("/")))
        if not target.is_relative_to(site_root) or not target.exists():
            errors.append(f"{SITE_PAGE}:{line_no}: 引用的资源不存在或越出站点目录 ({raw})")
    return n


def check_bilingual_pairs(root, errors):
    """落地页静态双语对：zh-only / en-only 元素计数相等且序列相邻交替。

    成对性是"切到 EN 无中文残留"的结构前提——此前只活在发版提交信息里的人工实测，
    缺一半照绿（2026-10-10 对抗审查实测构造确认）。序列按文档出现顺序提取，
    相邻交替破坏（连续两个同类）即报——当前页面全部为相邻兄弟形态，本规则同时
    钉住"新增成对元素必须相邻"的既有设计约定。返回检查的元素总数。
    """
    page = root / SITE_PAGE
    if not page.exists():
        return 0

    class PairScan(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.seq = []
            self.ambiguous = []

        def handle_starttag(self, tag, attrs):
            classes = (dict(attrs).get("class") or "").split()
            kinds = {"zh-only", "en-only"} & set(classes)
            if len(kinds) > 1:
                self.ambiguous.append(self.getpos()[0])
            elif kinds:
                self.seq.append((kinds.pop(), self.getpos()[0]))

    scan = PairScan()
    scan.feed(page.read_text(encoding="utf-8-sig"))
    for line in scan.ambiguous:
        errors.append(f"{SITE_PAGE}:{line}: 同一元素同时挂 zh-only 与 en-only（显隐语义自相矛盾）")
    zh = [x for x in scan.seq if x[0] == "zh-only"]
    en = [x for x in scan.seq if x[0] == "en-only"]
    if len(zh) != len(en):
        errors.append(f"{SITE_PAGE}: 静态双语对不完整（zh-only {len(zh)} 个 / en-only {len(en)} 个）——"
                      "缺一半时切换语言会残留另一语言内容")
        return len(scan.seq)
    if not zh:
        errors.append(f"{SITE_PAGE}: 未检出 zh-only/en-only 静态双语对（落地页双语结构缺失或被重构）")
        return 0
    for (k1, l1), (k2, l2) in zip(scan.seq, scan.seq[1:]):
        if k1 == k2:
            errors.append(f"{SITE_PAGE}:{l2}: 双语对相邻性破坏——连续两个 {k2}（前一个在第 {l1} 行）")
            break
    return len(scan.seq)


def check_jsonld_version(root, errors):
    """index.html JSON-LD softwareVersion 与 package.json version 一致。

    GEO 层的机器可读版本事实不得陈旧（该字段曾停更两个版本——RELEASING §2 已列为
    发版检查项，本门把它从人工检查单机制化为常驻校验）。返回是否执行了比对。
    """
    page = root / SITE_PAGE
    pkg = root / "package.json"
    if not page.exists() or not pkg.exists():
        return False
    # 只在 application/ld+json 块内取值：全文件首个命中会被前方 JS 字面量遮蔽
    # （2026-10-10 二轮对抗审查实测构造：注入 const cfg={"softwareVersion":...} 即骗绿）
    blocks = re.findall(
        r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>',
        page.read_text(encoding="utf-8-sig"), re.S | re.I)
    found = [v for b in blocks
             for v in re.findall(r'"softwareVersion"\s*:\s*"([^"]+)"', b)]
    try:
        pkg_version = json.loads(pkg.read_text(encoding="utf-8"))["version"]
    except (json.JSONDecodeError, KeyError) as e:
        errors.append(f"package.json: 无法读取版本号（{e}）")
        return True
    if not found:
        errors.append(f"{SITE_PAGE}: 缺 JSON-LD softwareVersion 字段（GEO 层机器可读版本事实）")
    elif len(found) > 1 and len(set(found)) > 1:
        errors.append(f"{SITE_PAGE}: 多个 JSON-LD 块的 softwareVersion 不一致（{sorted(set(found))}）")
    elif found[0] != pkg_version:
        errors.append(f"{SITE_PAGE}: JSON-LD softwareVersion '{found[0]}' 与 package.json '{pkg_version}'"
                      " 不一致（定版时随版本号同步）")
    return True


def skill_units(errors):
    """skills/ 下的 skill 单元名（不含 core）：优先取 git 跟踪的 skills/*/SKILL.md，无 git 时取磁盘。"""
    tracked = tracked_files(("/SKILL.md",), errors)
    if tracked is not None:
        names = {f.split("/")[1] for f in tracked if f.startswith("skills/") and f.count("/") == 2}
    else:
        names = {p.parent.name for p in (REPO / "skills").glob("*/SKILL.md")}
    return sorted(n for n in names if n != "core")


def _flag_count(errors, label, text, pattern, expected):
    """文本里所有「N …」计数陈述都必须等于实际 skill 数。"""
    hits = re.findall(pattern, text)
    wrong = sorted({h for h in hits if h != str(expected)}, key=int)
    if wrong:
        shown = "、".join(wrong[:3]) + ("…" if len(wrong) > 3 else "")
        errors.append(f"{label}: 写的是 {shown} 个，实际 skill 数为 {expected}（新增 / 下线 skill 后同步）")


def _flag_names(errors, label, found, expected, what):
    """陈述的 skill 名称集合必须与实际单元一致（缺与多都报）。"""
    missing = sorted(expected - found)
    extra = sorted(found - expected)
    if missing:
        errors.append(f"{label}: {what}缺少 skill {missing}")
    if extra:
        errors.append(f"{label}: {what}出现不存在的 skill {extra}（实际单元见 skills/）")


def _mentions(text, name):
    return re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", text) is not None


def check_skill_inventory(root, names, errors):
    """skill 清单一致性：各陈述面的数量与名称 ↔ skills/ 实际单元。names 为不含 core 的单元名。"""
    if not names:
        errors.append("skills/ 下没有任何 skill 单元（skills/*/SKILL.md）——清单校验无法进行")
        return 0
    n = len(names)
    expected = set(names)
    checks = 0

    def read(rel):
        p = root / rel
        if not p.is_file():
            errors.append(f"{rel}: 文件缺失——skill 清单的陈述面之一（RELEASING.md §2 同步表）")
            return None
        return p.read_text(encoding="utf-8-sig")

    # 1) README 双语：徽章计数 + 技能表（core 是依赖单元说明，不计入 skill）
    for rel in ("README.md", "README.en.md"):
        text = read(rel)
        if text is None:
            continue
        _flag_count(errors, rel, text, r"skills-(\d+)-", n)
        rows = re.findall(r"\]\(\./skills/([a-z0-9-]+)/SKILL\.md\)", text)
        rows = [r for r in rows if r != "core"]
        _flag_names(errors, rel, set(rows), expected, "技能表")
        dup = sorted({r for r in rows if rows.count(r) > 1})
        if dup:
            errors.append(f"{rel}: 技能表里 {dup} 出现多次")
        checks += 1

    # 2) llms.txt：## Skills 小节的条目集合 + 导语计数
    text = read("llms.txt")
    if text is not None:
        m = re.search(r"(?ms)^## Skills[ \t]*\n(.*?)(?=^## |\Z)", text)
        listed = re.findall(r"(?m)^- ([a-z0-9-]+):", m.group(1)) if m else []
        if not m:
            errors.append("llms.txt: 未找到「## Skills」小节")
        _flag_names(errors, "llms.txt", set(listed), expected, "Skills 小节")
        _flag_count(errors, "llms.txt", text, r"(\d+) testing skills", n)
        checks += 1

    # 3) package.json：description 计数 + private（语法错误由 JSON 门报，这里不重复）
    p = root / "package.json"
    if not p.is_file():
        errors.append("package.json: 文件缺失——skill 清单的陈述面之一")
    else:
        try:
            pkg = json.loads(p.read_text(encoding="utf-8-sig"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            pkg = None
        if isinstance(pkg, dict):
            _flag_count(errors, "package.json", str(pkg.get("description", "")), r"(\d+) testing skills", n)
            if pkg.get("private") is not True:
                errors.append("package.json: private 必须为 true（项目已停止 npm 发布，见 RELEASING.md）")
            checks += 1

    # 4) core/SKILL.md 索引：计数 + 逐名枚举
    text = read("skills/core/SKILL.md")
    if text is not None:
        _flag_count(errors, "skills/core/SKILL.md", text, r"(\d+)\s+个\s+skill（", n)
        missing = [s for s in names if not _mentions(text, s)]
        if missing:
            errors.append(f"skills/core/SKILL.md: 索引未列出 skill {missing}")
        checks += 1

    # 5) 落地页：技能目录链接 + 跑马灯 + 计数陈述
    text = read(SITE_PAGE)
    if text is not None:
        _flag_names(errors, SITE_PAGE, set(re.findall(r"tree/main/skills/([a-z0-9-]+)", text)),
                    expected, "技能目录")
        start, end = text.find('<div class="ticker"'), text.find('<main id="main"')
        if 0 <= start < end:
            _flag_names(errors, SITE_PAGE, set(re.findall(r"<span>([a-z0-9-]+)</span>", text[start:end])),
                        expected, "跑马灯")
        _flag_count(errors, SITE_PAGE, text, r"(\d+) 个测试技能", n)
        _flag_count(errors, SITE_PAGE, text, r"(\d+) testing skills", n)
        _flag_count(errors, SITE_PAGE, text, r"查看全部 (\d+) 个技能", n)
        _flag_count(errors, SITE_PAGE, text, r"Browse all (\d+) skills", n)
        checks += 1

    # 6) issue 模板：问题区域下拉须覆盖全部 skill（YAML 语法错误由 YAML 门报）
    if yaml is not None:
        text = read(".github/ISSUE_TEMPLATE/bug_report.yml")
        if text is not None:
            try:
                form = yaml.safe_load(text) or {}
            except yaml.YAMLError:
                form = {}
            options = []
            for item in form.get("body") or []:
                if isinstance(item, dict) and item.get("id") == "area":
                    options = [str(o) for o in ((item.get("attributes") or {}).get("options") or [])]
            if not options:
                errors.append(".github/ISSUE_TEMPLATE/bug_report.yml: 未找到 id: area 的问题区域下拉")
            else:
                joined = "\n".join(options)
                missing = [s for s in names if not _mentions(joined, s)]
                if missing:
                    errors.append(f".github/ISSUE_TEMPLATE/bug_report.yml: 问题区域下拉缺少 {missing}")
            checks += 1

    # 7) dsh 插件头注释的技能计数
    text = read(".dsh/plugins/qa-skills.js")
    if text is not None:
        _flag_count(errors, ".dsh/plugins/qa-skills.js", text, r"(\d+) 个测试技能", n)
        checks += 1

    # 8) skills.sh.json：仓库页分组配置——每个 skill 恰好出现在一个分组里；core 是依赖单元，
    #    不分组（notGrouped: bottom 让它排在页尾的 Other skills）。语法错误由 JSON 门报
    p = root / "skills.sh.json"
    if p.is_file():
        try:
            cfg = json.loads(p.read_text(encoding="utf-8-sig"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            cfg = None
        if isinstance(cfg, dict):
            listed = [s for g in cfg.get("groupings") or [] if isinstance(g, dict)
                      for s in (g.get("skills") or [])]
            _flag_names(errors, "skills.sh.json", set(map(str, listed)), expected, "分组配置")
            dup = sorted({str(s) for s in listed if listed.count(s) > 1})
            if dup:
                errors.append(f"skills.sh.json: {dup} 出现在多个分组（skills.sh 只取首个分组）")
            if "core" in listed:
                errors.append("skills.sh.json: core 是依赖单元，不应列入分组（保持 notGrouped 置底）")
            checks += 1
    return checks


def main():
    errors = []
    n_py = n_yml = n_json = n_md = n_html = n_pair = 0

    py_files = tracked_files((".py",), errors)
    if py_files is None:
        if not find_git():
            print("(i) 未检出 git——Python 语法校验跳过")
    else:
        n_py = check_python(REPO, py_files, errors)

    yml_files = tracked_files((".yml", ".yaml"), errors)
    if yml_files is not None:
        n_yml = check_yaml(yml_files, errors)

    json_files = tracked_files((".json",), errors)
    if json_files is not None:
        n_json = check_json(json_files, errors)

    md_files = tracked_files((".md",), errors)
    n_md = check_md_links(REPO, md_files, errors)
    n_html = check_html_assets(REPO, errors)
    n_pair = check_bilingual_pairs(REPO, errors)
    check_jsonld_version(REPO, errors)
    units = skill_units(errors)
    n_inv = check_skill_inventory(REPO, units, errors) if units else 0

    print(f"仓库面守门：py {n_py} 个 / yml {n_yml} 个 / json {n_json} 个 / "
          f"门面文档链接目标 {n_md} 个 / 落地页引用 {n_html} 个 / 双语对元素 {n_pair} 个 / "
          f"skill 清单陈述面 {n_inv} 个（{len(units)} 个 skill）")
    if errors:
        print(f"\n❌ {len(errors)} 处违规：")
        for e in errors:
            print(f"  - {e}")
        return 1
    print("✅ 仓库面守门全部通过（py 语法 / yml 合法性 / json 合法性 / 全量 md 链接 / "
          "落地页资产 / 静态双语对 / JSON-LD 版本一致 / skill 清单一致）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
