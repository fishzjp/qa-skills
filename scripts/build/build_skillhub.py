#!/usr/bin/env python3
"""build_skillhub.py — 生成腾讯 SkillHub 发布副本（主树保持 Agent Skills 规范形态）。

SkillHub（skillhub.cn）的发布规范要求 SKILL.md frontmatter 含**顶层** `slug` / `displayName` /
`version` / `summary` / `license`（见 https://skillhub.cn/tutorials）。Agent Skills 规范
（agentskills.io/specification）的顶层键是封闭集合，官方 skills-ref 校验器对这些键直接报
Unexpected fields——两者互斥。所以仓库主树只保持规范形态，需要更新 SkillHub 上架时用本脚本
生成一份带平台字段的副本，对副本执行 `skillhub publish <副本/单元> --dry-run` 预检与发布。

字段的来源（都取自主树 frontmatter）：
    slug         = <slug-prefix><name>（默认无前缀 = 单元目录名，延续 v0.5.0 既有上架的标识）
    displayName  = metadata.display-name
    version      = metadata.version
    summary      = scripts/build/skillhub-summaries.json 里的中文简介（可用 --summaries 映射文件覆盖；
                   两者都没有时退回 description）
    license      = license
其余内容原样复制（含 metadata），正文与脚本一字不改。

用法：
    python3 scripts/build/build_skillhub.py --out /tmp/qa-skills-skillhub
    python3 scripts/build/build_skillhub.py --out DIR [--slug-prefix fishzjp-qa-skills-] [--only qa,api-testing]
                                      [--summaries summaries.json]
退出码：0 生成并自检通过 / 1 源 frontmatter 不合规或自检失败 / 2 用法错误
"""
import argparse
import json
import re
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SKILLS = REPO / "skills"
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store")
DEFAULT_SUMMARIES = REPO / "scripts" / "build" / "skillhub-summaries.json"
FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n", re.S)
PLATFORM_FIELDS = ("slug", "displayName", "version", "summary", "license")


def _parse(frontmatter):
    """行级解析规范形态的 frontmatter：返回 {顶层键: 行文本} 与 metadata 映射。只认本仓库的固定写法。"""
    top, meta = {}, {}
    in_meta = False
    for line in frontmatter.split("\n"):
        if not line.strip():
            continue
        if line.startswith(" "):
            if in_meta:
                k, _, v = line.strip().partition(":")
                meta[k] = v.strip().strip('"').strip("'")
            continue
        k = line.partition(":")[0]
        top[k] = line
        in_meta = line.rstrip() == "metadata:"
    return top, meta


def _value(line):
    v = line.partition(":")[2].strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return json.loads(v) if v[0] == '"' else v[1:-1]
    return v


def platform_frontmatter(unit, text, slug_prefix, summary_override):
    """把规范形态的 SKILL.md 文本改写为 SkillHub 形态；返回 (新文本, 用于自检的顶层字段映射)。"""
    m = FRONTMATTER.match(text)
    if not m:
        raise ValueError(f"{unit}: SKILL.md 缺少 frontmatter")
    top, meta = _parse(m.group(1))
    for key in ("name", "description", "license", "metadata"):
        if key not in top:
            raise ValueError(f"{unit}: frontmatter 缺 {key}（主树须先过 validate_skills.py）")
    for key in ("version", "display-name"):
        if not meta.get(key):
            raise ValueError(f"{unit}: metadata 缺 {key}")
    name = _value(top["name"])
    if name != unit:
        raise ValueError(f"{unit}: frontmatter name '{name}' 与目录名不一致")
    summary = (summary_override or {}).get(unit) or _value(top["description"])
    fields = {
        "slug": f"{slug_prefix}{name}",
        "displayName": meta["display-name"],
        "version": meta["version"],
        "summary": summary,
        "license": _value(top["license"]),
    }
    lines = ["---", f"slug: {fields['slug']}",
             f"displayName: {json.dumps(fields['displayName'], ensure_ascii=False)}",
             f"version: {json.dumps(fields['version'])}",
             f"summary: {json.dumps(fields['summary'], ensure_ascii=False)}",
             f"license: {fields['license']}"]
    lines += [top[k] for k in ("name", "description", "license", "metadata") if k in top and k not in PLATFORM_FIELDS]
    lines += [l for l in m.group(1).split("\n") if l.startswith("  ")]
    return "\n".join(lines) + "\n---\n" + text[m.end():], fields


def check_platform_copy(skill_md):
    """自检副本：五个平台字段齐全非空。返回错误列表。"""
    m = FRONTMATTER.match(skill_md.read_text(encoding="utf-8"))
    if not m:
        return [f"{skill_md}: 缺少 frontmatter"]
    top, _ = _parse(m.group(1))
    errors = []
    for key in PLATFORM_FIELDS:
        if not _value(top[key]) if key in top else True:
            errors.append(f"{skill_md}: 缺平台字段 {key}")
    return errors


def load_summaries(path=None):
    """读取简介映射：默认文件 + 可选覆盖文件合并；返回 (映射, 错误文本或 None)。"""
    merged = {}
    for f in (DEFAULT_SUMMARIES, Path(path) if path else None):
        if f is None:
            continue
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            return {}, f"读取简介文件失败：{f}：{e}"
        if not isinstance(data, dict):
            return {}, f"简介文件须是 {{单元名: 简介字符串}} 的 JSON 映射：{f}"
        merged.update({k: v for k, v in data.items() if not k.startswith("_") and isinstance(v, str)})
    return merged, None


def build(out, slug_prefix="", only=None, summaries=None, source=SKILLS):
    """生成副本；summaries 为 None 时加载默认中文简介（scripts/build/skillhub-summaries.json）。"""
    if summaries is None:
        summaries, err = load_summaries()
        if err:
            raise ValueError(err)
    units = sorted(p.name for p in source.iterdir() if (p / "SKILL.md").is_file())
    if only:
        missing = sorted(set(only) - set(units))
        if missing:
            raise ValueError(f"--only 指定了不存在的单元：{missing}（可选：{units}）")
        units = [u for u in units if u in only]
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    written = {}
    for unit in units:
        src = source / unit
        text = (src / "SKILL.md").read_text(encoding="utf-8")
        new_text, fields = platform_frontmatter(unit, text, slug_prefix, summaries)
        shutil.copytree(src, out / unit, ignore=IGNORE)
        (out / unit / "SKILL.md").write_text(new_text, encoding="utf-8")
        written[unit] = fields
    errors = []
    for unit in written:
        errors += check_platform_copy(out / unit / "SKILL.md")
    return written, errors


def main(argv=None):
    ap = argparse.ArgumentParser(description="生成腾讯 SkillHub 发布副本（主树保持 Agent Skills 规范形态）")
    ap.add_argument("--out", required=True, help="输出目录（已存在会整体重建）")
    ap.add_argument("--slug-prefix", default="", help="slug 前缀；SkillHub 要求 slug 全网唯一，新上架建议带账号前缀")
    ap.add_argument("--only", default="", help="逗号分隔的单元名，默认全部")
    ap.add_argument("--summaries", default="", help="JSON 映射文件 {单元: 中文简介}，覆盖 scripts/build/skillhub-summaries.json 的默认简介")
    args = ap.parse_args(argv)
    summaries, err = load_summaries(args.summaries)
    if err:
        print(f"❌ {err}", file=sys.stderr)
        return 2
    only = [u.strip() for u in args.only.split(",") if u.strip()] or None
    try:
        written, errors = build(Path(args.out), args.slug_prefix, only, summaries)
    except ValueError as e:
        print(f"❌ {e}", file=sys.stderr)
        return 1
    for unit, f in written.items():
        print(f"  {unit:24s} slug={f['slug']}  {f['version']}  {f['displayName']}")
    if errors:
        print("\n".join(f"❌ {e}" for e in errors), file=sys.stderr)
        return 1
    no_cn = [u for u, f in written.items() if u not in summaries]
    if no_cn:
        print(f"   注意：{no_cn} 没有中文简介（scripts/build/skillhub-summaries.json），summary 退回了 description")
    print(f"✅ 已生成 {len(written)} 个单元 → {args.out}")
    print("   下一步（需要 SkillHub 账号的实名认证与 API Token）：")
    print(f"     skillhub publish {args.out}/<单元> --dry-run && skillhub publish {args.out}/<单元> --changelog \"...\"")
    return 0


if __name__ == "__main__":
    sys.exit(main())
