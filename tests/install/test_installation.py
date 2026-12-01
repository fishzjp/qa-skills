"""Installer recovery and installed-payload checks; no model calls or network."""
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("verify_install", REPO / "scripts" / "install" / "verify_install.py")
verify_install = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify_install)


class InstallationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="qa-installer-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / "source"
        self.source.mkdir()
        shutil.copytree(REPO / "skills", self.source / "skills", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        for name in ("install.sh", "uninstall.sh"):
            shutil.copy2(REPO / name, self.source / name)
        self.target = self.root / "target with spaces"
        self.git("init", "-q")
        self.git("config", "user.name", "Installer Test")
        self.git("config", "user.email", "installer@example.invalid")
        self.git("add", ".")
        self.git("commit", "-qm", "v1 fixture")
        self.git("tag", "v0.9.0")

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.source), *args], capture_output=True, text=True, check=True)

    def run_script(self, name="install.sh", extra=(), env=None):
        return subprocess.run(["bash", str(self.source / name), "--target", str(self.target), *extra],
                              capture_output=True, text=True, env=env, timeout=20)

    def install(self, extra=()):
        result = self.run_script(extra=extra)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def snapshot(self):
        result = {}
        for p in self.target.rglob("*"):
            if p.is_symlink():
                result[str(p.relative_to(self.target))] = ("link", os.readlink(p))
            elif p.is_file():
                result[str(p.relative_to(self.target))] = ("file", p.read_bytes())
            elif p.is_dir():
                result[str(p.relative_to(self.target))] = ("dir",)
        return result

    def update_source(self):
        p = self.source / "skills/api-testing/SKILL.md"
        p.write_text(p.read_text() + "\nUpdated fixture content.\n")
        self.git("add", ".")
        self.git("commit", "-qm", "v2 fixture")
        self.git("tag", "v0.9.1")

    def failure_env(self, command, condition):
        bindir = self.root / "bin"
        bindir.mkdir(exist_ok=True)
        actual = shutil.which(command)
        self.assertIsNotNone(actual)
        wrapper = bindir / command
        wrapper.write_text('#!/bin/bash\nset -eu\n' + condition + '\nexec "' + actual + '" "$@"\n')
        wrapper.chmod(0o755)
        return dict(os.environ, PATH=str(bindir) + os.pathsep + os.environ["PATH"])

    def test_later_conflict_leaves_entire_install_unchanged(self):
        self.install()
        self.update_source()
        conflict = self.target / "automated-e2e-testing"
        shutil.rmtree(conflict)
        conflict.mkdir()
        (conflict / "foreign.txt").write_text("keep")
        before = self.snapshot()
        self.assertNotEqual(self.run_script().returncode, 0)
        self.assertEqual(self.snapshot(), before)

    def test_commit_failure_rolls_back_content_and_version(self):
        self.install()
        self.update_source()
        before = self.snapshot()
        env = self.failure_env("mv", 'case "$1" in */new/core) exit 71 ;; esac')
        result = self.run_script(env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.snapshot(), before)

    def test_version_marker_failure_rolls_back_all_units(self):
        self.install()
        self.update_source()
        before = self.snapshot()
        env = self.failure_env("mv", 'case "$1" in */new/qa-skills.VERSION) exit 72 ;; esac')
        self.assertNotEqual(self.run_script(env=env).returncode, 0)
        self.assertEqual(self.snapshot(), before)

    def test_staging_failure_leaves_previous_install_unchanged(self):
        self.install()
        before = self.snapshot()
        env = self.failure_env("cp", 'exit 73')
        self.assertNotEqual(self.run_script(env=env).returncode, 0)
        self.assertEqual(self.snapshot(), before)

    def test_failed_first_install_removes_partial_units(self):
        env = self.failure_env("mv", 'case "$1" in */new/core) exit 74 ;; esac')
        self.assertNotEqual(self.run_script(env=env).returncode, 0)
        self.assertEqual(list(self.target.iterdir()), [])

    def test_link_upgrade_failure_restores_original_links(self):
        self.install(extra=("--link",))
        before = self.snapshot()
        env = self.failure_env("mv", 'case "$1" in */new/core) exit 75 ;; esac')
        self.assertNotEqual(self.run_script(extra=("--link",), env=env).returncode, 0)
        self.assertEqual(self.snapshot(), before)

    def test_lock_blocks_install_and_uninstall(self):
        self.install()
        lock = self.target / ".qa-skills.lock"
        lock.mkdir()
        (lock / "pid").write_text("another-operation")
        before = self.snapshot()
        for script in ("install.sh", "uninstall.sh"):
            self.assertNotEqual(self.run_script(name=script).returncode, 0)
            self.assertEqual(self.snapshot(), before)

    def _plant_foreign_dir_with_slug_in_body(self):
        """第三方 skill 目录：frontmatter 没有 slug，正文恰好有一行 `slug: qa`（迁移说明之类）。"""
        foreign = self.target / "qa"
        if foreign.exists():
            shutil.rmtree(foreign)
        foreign.mkdir(parents=True)
        (foreign / "SKILL.md").write_text(
            "---\nname: qa\ndescription: someone else's skill\n---\n# qa\n\n旧版 frontmatter 写法：\n\nslug: qa\n",
            encoding="utf-8")
        (foreign / "user-notes.md").write_text("keep me", encoding="utf-8")
        return foreign

    def _uninstall_answering_prompt(self):
        # 无 VERSION 标识时 uninstall.sh 会要求确认；EOF 等同于回答 N
        return subprocess.run(["bash", str(self.source / "uninstall.sh"), "--target", str(self.target)],
                              input="y\n", capture_output=True, text=True, timeout=20)

    def test_interactive_mode_without_a_terminal_refuses(self):
        """无参数 + stdin 非终端（管道 / EOF / CI）时，交互模式不得取默认值静默安装。

        此前 read 读到 EOF 后落入默认值：无候选时默认 Y，直接创建 ~/.agents/skills 并安装，
        exit 0（2026-11-30 工程审计实测）。HOME 指向临时目录：即便本用例回退，也碰不到真实宿主目录。
        """
        fake_home = self.root / "fake-home"
        fake_home.mkdir()
        result = subprocess.run(["bash", str(self.source / "install.sh")], input="",
                                capture_output=True, text=True, timeout=20,
                                env=dict(os.environ, HOME=str(fake_home)))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("--target", result.stderr)
        self.assertFalse((fake_home / ".agents").exists())

    def test_body_slug_line_does_not_grant_ownership_on_install(self):
        """归属指纹只认 frontmatter：正文里的 `slug: qa` 不算。此前对整个 SKILL.md 做 grep，
        第三方目录被当成本框架单元整体替换，用户的补充文件随之删除（2026-11-30 工程审计实测）。"""
        foreign = self._plant_foreign_dir_with_slug_in_body()
        result = self.run_script()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("拒绝覆盖", result.stdout + result.stderr)
        self.assertEqual((foreign / "user-notes.md").read_text(encoding="utf-8"), "keep me")
        self.assertIn("slug: qa", (foreign / "SKILL.md").read_text(encoding="utf-8"))

    def test_body_slug_line_does_not_grant_ownership_on_uninstall(self):
        foreign = self._plant_foreign_dir_with_slug_in_body()
        result = self._uninstall_answering_prompt()
        self.assertTrue((foreign / "user-notes.md").exists(), result.stdout + result.stderr)
        self.assertIn("跳过 qa", result.stdout)

    def test_uninstall_that_removes_nothing_is_not_reported_as_success(self):
        """一个单元都没移除（如 --link 安装后仓库被移动）时，不得报「卸载完成」并 exit 0。"""
        self._plant_foreign_dir_with_slug_in_body()
        result = self._uninstall_answering_prompt()
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("没有移除任何单元", result.stdout + result.stderr)
        self.assertTrue((self.target / "qa" / "user-notes.md").exists())

    def test_uninstall_warns_about_skipped_units_but_succeeds_when_others_removed(self):
        self.install()
        self._plant_foreign_dir_with_slug_in_body()
        result = self.run_script("uninstall.sh")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("跳过 qa", result.stdout)
        self.assertTrue((self.target / "qa" / "user-notes.md").exists())
        self.assertFalse((self.target / "core").exists())

    # ---- 2026-12-01 frontmatter 规范化后的归属指纹：新形态 = name + metadata.publisher；兼容 ≤0.10.0 的顶层 slug ----

    LEGACY_FM = "---\nname: qa\nslug: qa\ndisplayName: QA 测试流水线\nversion: 0.10.0\ndescription: \"legacy\"\n---\n# qa\n"

    def _plant_unit(self, frontmatter):
        """在目标目录放一个指定 frontmatter 的 qa 单元（模拟已安装的旧版 / 第三方同名 skill）。"""
        unit = self.target / "qa"
        if unit.exists():
            shutil.rmtree(unit)
        unit.mkdir(parents=True)
        (unit / "SKILL.md").write_text(frontmatter, encoding="utf-8")
        return unit

    def test_legacy_slug_install_is_recognized_and_upgraded(self):
        """≤0.10.0 装出来的单元（顶层 slug 形态）升级时必须被认领：否则规范化后所有老用户升级都会被拒。"""
        self._plant_unit(self.LEGACY_FM)
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("拒绝覆盖", result.stdout + result.stderr)
        installed = (self.target / "qa" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("publisher: fishzjp/qa-skills", installed)
        self.assertNotIn("slug: qa", installed.split("---")[1])

    def test_legacy_slug_install_is_uninstalled(self):
        self._plant_unit(self.LEGACY_FM)
        result = self._uninstall_answering_prompt()   # 无 VERSION 标识时要确认，回答 y
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("跳过 qa", result.stdout)
        self.assertFalse((self.target / "qa").exists())

    def test_same_name_foreign_skill_without_publisher_is_protected(self):
        """第三方 skill 恰好也叫 qa（frontmatter name: qa，无 publisher）：既不能被覆盖，也不能被卸载。"""
        foreign = self._plant_unit('---\nname: qa\ndescription: "someone else\'s skill with the same name"\n---\n')
        (foreign / "user-notes.md").write_text("keep me", encoding="utf-8")
        result = self.run_script()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("拒绝覆盖", result.stdout + result.stderr)
        self.assertEqual((foreign / "user-notes.md").read_text(encoding="utf-8"), "keep me")
        result = self._uninstall_answering_prompt()
        self.assertIn("跳过 qa", result.stdout)
        self.assertTrue((foreign / "user-notes.md").exists())

    def test_verifier_identity_accepts_new_and_legacy_rejects_foreign(self):
        new = self.target.joinpath("SKILL.md")
        is_ours = verify_install.is_ours
        self.assertTrue(is_ours("name: qa\nmetadata:\n  publisher: fishzjp/qa-skills\n", "qa"))
        self.assertTrue(is_ours("name: qa\nslug: qa\n", "qa"))
        self.assertFalse(is_ours("name: qa\n", "qa"), "same-name third-party skill must not pass")
        self.assertFalse(is_ours("name: qa\npublisher: fishzjp/qa-skills\n", "qa"), "publisher outside metadata")
        self.assertFalse(is_ours("name: qa\nmetadata:\n  publisher: someone/else\n", "qa"))
        self.assertFalse(is_ours("name: other\nmetadata:\n  publisher: fishzjp/qa-skills\n", "qa"))
        self.assertTrue(new is not None)
        self.assertFalse((self.target / "qa-skills.VERSION").exists())

    def test_provenance_records_commit_method_and_dirty_state(self):
        (self.source / "skills/api-testing/SKILL.md").write_text("dirty fixture")
        self.install()
        marker = (self.target / "qa-skills.VERSION").read_text()
        self.assertIn("v0.9.0-dirty", marker)
        self.assertIn(self.git("rev-parse", "HEAD").stdout.strip(), marker)
        self.assertIn("method: copy", marker)

    def test_verifier_accepts_complete_install_and_detects_missing_core(self):
        self.install()
        # skills.sh does not create a VERSION file: absence is supported.
        (self.target / "qa-skills.VERSION").unlink()
        self.assertEqual(verify_install.verify(self.target)[0], [])
        shutil.rmtree(self.target / "core")
        errors, _ = verify_install.verify(self.target)
        self.assertTrue(any("core" in e for e in errors))

    def test_help_succeeds(self):
        for script in ("install.sh", "uninstall.sh"):
            result = subprocess.run(["bash", str(self.source / script), "--help"], capture_output=True)
            self.assertEqual(result.returncode, 0)


class ShellSyntaxTests(unittest.TestCase):
    """bash -n 并入 pytest 口径：安装器带 EXIT trap，尾部语法错误时进程仍以 0 退出
    （2026-12-01 目录重构实测：一行提示语丢了收尾引号，returncode 断言全绿），
    只有语法检查能拦——此前它只在 scripts/check.sh 里，本地 pytest 门看不到。"""

    def test_shell_scripts_parse(self):
        for rel in ("install.sh", "uninstall.sh", "scripts/check.sh", "tests/install/install_smoke.sh"):
            result = subprocess.run(["bash", "-n", str(REPO / rel)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, f"{rel}: {result.stderr.strip()}")


if __name__ == "__main__":
    unittest.main()
