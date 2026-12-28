"""离线 CLI 回归：python3 -m unittest discover -s tests -v"""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

PLUGIN = Path(__file__).resolve().parents[1]
SKILL = PLUGIN / "skills/engineering-arch"
SCRIPT = SKILL / "scripts/validate_arch.py"
ASSETS = SKILL / "assets"
CHARTER = "ARCHITECTURE.md"
AGENTS = "AGENTS.md"


LEGACY = """| 字段 | 决策 |
| --- | --- |
| 编号与状态 | AL-001 · Superseded |
| 原设计设想 | 用通知决定任务状态。 |
| 真实代价 | 旧帧覆盖新结果。 |
| 现行红线 | 旧帧不得改写终态。 |
| 编号与状态 | AL-002 · Avoided |
| 原设计设想 | 取消时顺带删除。 |
| 真实代价 | 可能误删。 |
| 现行红线 | 删除另确认。 |
"""
INDEX = "| 任务与主题 | 现行红线与反例 |\n| --- | --- |\n"
RULE = "| #42 通知 | 旧帧不得改写终态。[反例](tests/test_notify.py) |\n"
OBS = "观察点：重放旧通知后终态不变；补验人：客户端负责人"


class Project(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.root = self.home / "project"
        self.root.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, HOME=str(self.home))
        subprocess.run(["git", "init", "-q"], cwd=self.root, env=self.env, check=True)
        self.charter = (ASSETS / CHARTER).read_text(encoding="utf-8")
        self.agents = (ASSETS / AGENTS).read_text(encoding="utf-8")
        self.put(CHARTER, self.charter)
        self.put(AGENTS, self.agents)

    def put(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def page(self, table):
        start = self.charter.split("## 架构错题本")[0].replace("[评审触发条件](#评审触发条件)", "")
        return start + "## 架构错题本\n\n" + table

    def parent(self, table):
        def git(*args):
            return subprocess.check_output(["git", *args], cwd=self.root, env=self.env, text=True).strip()

        self.put(CHARTER, self.page(table))
        git("add", ".")
        git("-c", "user.name=test", "-c", "user.email=test@example.invalid", "commit", "-qm", "parent")
        sha = git("rev-parse", "HEAD")
        git("checkout", "-q", "--orphan", "branch-" + sha[:12])
        return sha

    def validate(self, fail=None, strict=True, cwd=None, parents=()):
        command = [sys.executable, SCRIPT] + (["--strict"] if strict else [])
        for parent in parents:
            command.extend(["--parent", parent])
        result = subprocess.run(command, cwd=cwd or self.root, env=self.env, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        output = result.stdout
        self.assertNotIn("Traceback", output)
        self.assertNotIn("Warning:", output)
        self.assertEqual(result.returncode, int(fail is not None), output)
        if fail:
            self.assertIn(fail, output)
        return output

    def test_templates_read_only(self):
        self.assertIn("0 个错误，0 个警告", self.validate())
        for source, folder in [("review-1pager.md", "reviews"), ("lesson-entry.md", "lessons")]:
            self.put(f"arch/{folder}/example.md", (ASSETS / source).read_text(encoding="utf-8"))

        self.validate("导航")
        self.put(CHARTER, self.charter + "\n[示例](arch/lessons/example.md)\n")

        def snapshot():
            return {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in self.root.rglob("*") if p.is_file()}

        before = snapshot()
        self.validate()
        self.assertEqual(before, snapshot())
        self.assertFalse(any(self.root.rglob("*.py")))

    def test_git_root_required(self):
        self.validate("Git 仓库根目录", cwd=self.home)
        sub = self.root / "sub"
        sub.mkdir()
        self.validate("Git 仓库根目录", cwd=sub)

    def test_missing_charter(self):
        (self.root / CHARTER).unlink()
        self.validate(CHARTER, strict=False)

    def test_agents_trigger(self):
        (self.root / AGENTS).unlink()
        self.validate(AGENTS)
        for text in ("", "engineering-arch ARCHITECTURE.md", "架构巡检只读 ARCHITECTURE.md",
                     "架构评审先加载 engineering-arch", f"<!-- {self.agents} -->", f"~~~\n{self.agents}~~~"):
            with self.subTest(text=text):
                self.put(AGENTS, text)
                self.validate("触发条件")

    def test_layout_and_count_do_not_decide_a_review(self):
        first, rest = self.charter.split("## 核心信条")
        self.put(CHARTER, first + "## 核心信条\n- 断网时显示上次结果。\n"
                 "## 架构错题本" + rest.split("## 架构错题本")[1] + "\n" * 160)
        self.validate()

    def test_overview_and_map_need_content(self):
        for section, body in (("系统全景", "只有口号。"), ("模块地图", "| 模块 | 职责 | 代码 | 边界 |\n|---|---|---|---|")):
            page = re.sub(r"## [^\n]*" + section + r".*?(?=\n## )", "## " + section + "\n" + body,
                          self.charter, flags=re.S)
            self.put(CHARTER, page)
            self.validate(section)

    def test_external_lessons_and_global_numbers(self):
        self.put(CHARTER, self.page("[索引](arch/lessons/index.md)"))
        self.put("arch/lessons/index.md", "| 域 | 记录 |\n|--|--|\n| 消息 | [通知](chat.md) |\n| 任务 | [任务](tasks.md) |")
        rule = INDEX + RULE.replace("#42", "AL-003 · #42").replace("(tests/", "(../../tests/")
        self.put("arch/lessons/chat.md", rule)
        self.put("arch/lessons/tasks.md", LEGACY)
        self.validate("补验人")
        self.put("tests/test_notify.py", "assert True")
        self.validate()
        self.put("arch/lessons/chat.md", rule.replace("003", "002"))
        self.validate("重复编号 AL-002")
        self.put("arch/lessons/chat.md", rule)
        self.put("arch/lessons/tasks.md", LEGACY.split("| 真实代价")[0])
        self.validate("tasks.md:3")
        self.put("arch/lessons/tasks.md", LEGACY)
        self.put(CHARTER, self.page(LEGACY + "[索引](arch/lessons/index.md)"))
        self.validate("重复编号 AL-001")

    def test_external_parent_and_relative_proof(self):
        self.put("tests/test_notify.py", "assert True")
        rule = INDEX + RULE.replace("#42", "AL-003 · #42")
        original = self.parent(rule)
        link = "[通知](arch/lessons/chat.md)"
        self.put("arch/lessons/chat.md", rule.replace("(tests/", "(../../tests/"))
        split = self.parent(link)
        self.validate(parents=[original, split])
        self.put(CHARTER, self.page(""))
        (self.root / "arch/lessons/chat.md").unlink()
        self.validate(f"{split[:12]}:#42 通知", parents=[split])

    def test_legacy_root_migration_and_mixed_table_navigation(self):
        old = "## 产品目标\n跨设备查看导出。\n## 核心信条\n- 保留终态。\n## 架构错题本\n" + LEGACY
        self.put(CHARTER, old)
        self.assertIn("建议补齐", self.validate())
        self.put(CHARTER, old.replace(LEGACY, ""))
        self.validate("系统全景")
        self.put(CHARTER, self.page("").replace("## 架构错题本", "[通知](arch/lessons/chat.md)"))
        self.put("arch/lessons/chat.md", LEGACY)
        self.validate()

    def test_external_legacy_relocation_does_not_hide_changed_links(self):
        self.put("arch/doc.md", "# 详情")
        self.put("arch/other.md", "# 详情")
        parent = self.parent(LEGACY.replace("删除另确认。", "删除另确认。[证据](arch/doc.md#详情)"))
        self.put(CHARTER, self.page("[通知](arch/lessons/chat.md)"))
        migrated = LEGACY.replace("删除另确认。", "删除另确认。[证据](../doc.md#详情)")
        self.put("arch/lessons/chat.md", migrated)
        self.validate(parents=[parent])
        self.put("arch/lessons/chat.md", migrated.replace("doc.md", "other.md"))
        self.validate("改义", parents=[parent])

    def test_budget_is_advisory(self):
        rows = "".join(LEGACY.replace("AL-00", f"AL-{i}0") for i in range(3))
        self.put(CHARTER, self.page(rows))
        self.assertIn("arch/lessons/", self.validate())
        self.put(CHARTER, self.page("大" * 4096))
        self.assertIn("1 个警告", self.validate())

    def test_product_goal_required(self):
        for goal in ("", "## 产品目标\n", "## 产品目标\n<!-- 待定 -->\n", "## 产品目标\n```\n示例\n```\n"):
            with self.subTest(goal=goal):
                self.put(CHARTER, re.sub(r"## 产品目标.*?(?=## 核心信条)", goal, self.charter, flags=re.S))
                self.validate("缺少产品目标", strict=False)

    def test_tenets_section_required(self):
        self.put(CHARTER, self.charter.replace("## 核心信条", "## 口号"))
        self.validate("缺少核心信条")

    def test_tenet_placeholder_is_not_a_rule(self):
        self.put(CHARTER, re.sub(r"^3\. .*", "3. TODO", self.charter, flags=re.M))
        self.validate("信条内容", strict=False)

    def test_empty_history_needs_no_dummy_table(self):
        self.put(CHARTER, self.page(""))
        self.validate()
        for untracked in ("- #42 通知 旧帧不得改写终态。", "AL-001 · #42 通知"):
            self.put(CHARTER, self.page(untracked))
            self.validate("未登记")
        self.put(CHARTER, self.page("").replace("## 架构错题本", "## 记录"))
        self.validate("错题本")

    def test_lesson_fields_required_for_each_entry(self):
        self.charter = self.page(LEGACY)
        for key in ("编号与状态", "原设计设想", "真实代价", "现行红线"):
            row = next(line for line in self.charter.splitlines() if line.startswith(f"| {key} |"))
            for replacement in ("", f"| {key} |   |", f"| {key} | TODO |"):
                with self.subTest(key=key, replacement=replacement):
                    self.put(CHARTER, self.charter.replace(row, replacement))
                    self.validate("错题", strict=False)

    def test_last_entry_and_duplicates(self):
        self.charter = self.page(LEGACY + "### 评审触发条件\n")
        self.put(CHARTER, self.charter.replace("AL-002", "AL-001"))
        self.validate("重复编号 AL-001")
        self.put(CHARTER, self.charter.replace("### 评审触发条件", "| 编号与状态 | AL-003 · Avoided |\n### 评审触发条件"))
        self.validate("缺少原设计设想")

    def test_lesson_id_and_status(self):
        self.charter = self.page(LEGACY)
        for value in ("AL-002", "Avoided", "AL-002 · Proposed", "AL-X · Superseded", "AL-002 · Avoided?"):
            with self.subTest(value=value):
                self.put(CHARTER, self.charter.replace("AL-002 · Avoided", value))
                self.validate("错题编号与状态")

    def test_compact_requires_rule_and_real_evidence(self):
        self.put(CHARTER, self.page(INDEX + RULE))
        self.validate("链接目标不存在")
        self.put("tests/test_notify.py", "def test_notify(): assert 1\n")
        self.validate()
        self.put("tests/fake.md", "note").chmod(0o755)
        self.put("tests/empty.py", "   \n")
        for bad in ("[反例](tests/fake.md)", "[反例](tests/empty.py)", "观察点：检查；补验人：待定。[反例](AGENTS.md)",
                    "", "[反例](tests/)", "[反例](ARCHITECTURE.md)", "[反例](https://example.invalid/x)",
                    "`[反例](tests/test_notify.py)`", "观察点：重放旧通知", "观察点：待定；补验人：TODO"):
            with self.subTest(bad=bad):
                self.put(CHARTER, self.page(INDEX + RULE.replace("[反例](tests/test_notify.py)", bad)))
                self.validate("补验人", strict=False)
        self.put(CHARTER, self.page(INDEX + RULE.replace("[反例](tests/test_notify.py)", OBS)))
        self.validate()
        self.put(CHARTER, self.page(INDEX + RULE.replace("旧帧不得改写终态。", "")))
        self.validate("红线")

    def test_mixed_ids_and_nested_duplicates(self):
        row = RULE.replace("[反例](tests/test_notify.py)", OBS)
        for extra, error in ((row.replace("#42", "AL-001 · #42"), "重复编号 AL-001"),
                             (row * 2, "重复主题")):
            self.put(CHARTER, self.page(LEGACY + "\n### 新增\n" + INDEX + extra))
            self.validate(error)

    def test_adjacent_tables_and_duplicate_after_prose(self):
        row = RULE.replace("[反例](tests/test_notify.py)", OBS)
        for tables in (LEGACY + "\n" + INDEX + row, INDEX + row + "\n" + LEGACY):
            self.put(CHARTER, self.page(tables))
            self.validate()
        self.put(CHARTER, self.page(LEGACY + "\n说明\n" + row.replace("#42", "AL-001 · #42")))
        self.validate("重复编号 AL-001")
        self.put(CHARTER, self.page(INDEX + row + row.replace("#42 ", "#42   ")))
        self.validate("重复主题")

    def test_legacy_number_can_also_be_the_table_header(self):
        split = LEGACY.replace("| 编号与状态 | AL-002 · Avoided |",
                               "\n| 编号与状态 | AL-002 · Avoided |\n| --- | --- |")
        self.put(CHARTER, self.page(split))
        self.validate()
        self.put(CHARTER, self.page(split.replace("AL-002", "AL-001")))
        self.validate("重复编号 AL-001")
        parent = self.parent(split)
        self.put(CHARTER, self.page(split.replace("删除另确认。", "直接删除。")))
        self.validate("AL-002", parents=[parent])

    def test_divider_cannot_hide_duplicate_or_malformed_topic(self):
        row = RULE.replace("[反例](tests/test_notify.py)", OBS)
        for line, error in ((row.replace("#42", "AL-001 · #42") + "| --- | --- |\n", "重复编号 AL-001"),
                            (INDEX + row.replace("#42", "AL-X · #42"), "错题"),
                            (INDEX + row.replace("#42 通知", "#42"), "错题")):
            with self.subTest(line=line):
                self.put(CHARTER, self.page(LEGACY + "\n" + line))
                self.validate(error)

    def test_merge_requires_each_parent_rule_or_explicit_decision(self):
        left = self.parent(LEGACY)
        right = self.parent(LEGACY.replace("删除另确认。", "不得自动执行作品。"))
        for table, lost in ((LEGACY, right), (LEGACY.replace("删除另确认。", "不得自动执行作品。"), left)):
            self.put(CHARTER, self.page(table))
            self.validate(f"{lost[:12]}:AL-002", parents=(left, right))
        merged = LEGACY + f"| AL-003 · #43 作品 | 不得自动执行作品。{OBS} |\n"
        decision = f"[裁决 {right[:12]}:AL-002](arch/review.md)"
        self.put(CHARTER, self.page(merged + "\n" + decision))
        self.put("arch/review.md", "# 裁决\n\n待定\n")
        self.validate("AL-002", parents=(left, right))
        self.put("arch/review.md", "原作品红线移到 AL-003，保留原授权边界。")
        self.put(CHARTER, self.page(merged + "\n" + decision))
        self.validate(parents=(left, right))
        self.put(CHARTER, self.page(merged + "\n`" + decision + "`"))
        self.validate("AL-002", parents=(left, right))
        self.put(CHARTER, self.page(LEGACY.replace("不得", "必须")))
        self.validate("AL-001", parents=(left,))
        self.validate("父版本", parents=("unavailable",))

    def test_merge_ignores_moved_evidence_but_not_new_meaning(self):
        self.put("arch/notes.md", "通知时序")
        evidence = "[时序](arch/notes.md)"
        original = LEGACY + f"| 证据 | {evidence} |\n"
        parent = self.parent(original)
        moved = LEGACY.replace("删除另确认。", f"删除另确认。 {evidence}")
        self.put(CHARTER, self.page(moved))
        self.validate(parents=(parent,))
        self.put(CHARTER, self.page(moved.replace("删除另确认。", "删除免确认。")))
        self.validate("AL-002", parents=(parent,))

    def test_branch_topics_survive_numbering(self):
        self.put("tests/test_notify.py", "def test_notify(): assert 1\n")
        parent = self.parent(INDEX + RULE)
        self.validate("展示编号", parents=(parent,))
        self.put(CHARTER, self.page(INDEX + RULE.replace("#42", "AL-004 · #42")))
        self.validate(parents=(parent,))
        self.put(CHARTER, self.page(INDEX))
        self.validate("#42 通知", parents=(parent,))

    def test_valid_relative_links_and_anchors(self):
        self.put("arch/reviews/a (1).md", "# **决策** A\n\n# 决策 A\n\n<a id=\"x\"></a>\n"
                 "[回到入口](../../ARCHITECTURE.md#核心信条)\n[重名](#决策-a-1) [显式](#x)")
        self.put(CHARTER, self.charter + '[标题](<arch/reviews/a (1).md#决策-a> "标题")\n'
                 '[证据][adr]\n\n[adr]: arch/reviews/a%20(1).md#%E5%86%B3%E7%AD%96-a\n')
        self.validate()

    def test_dead_link_in_root(self):
        self.put(CHARTER, self.charter + "[不存在](arch/missing.md)\n")
        self.validate("链接目标不存在")

    def test_nested_links_even_without_index(self):
        for line in ("[相对](missing.md)", "[adr]: ../../unknown.md", "![图](missing.png)",
                     "[错锚点](../../ARCHITECTURE.md#不存在)", "[本页](#不存在)", "[证据][undefined]"):
            with self.subTest(line=line):
                self.put("arch/lessons/a.md", "# 示例\n" + line)
                self.validate("arch/lessons/a.md:2")

    def test_ignores_examples_and_external_links(self):
        self.put("arch/notes.md", "[外链](https://example.invalid/#other)\n`[示例](not-here)`\n"
                 "<!-- [隐藏](none.md) -->\n```md\n# 示例\n[示例](file.md)\n```\n")
        self.validate()
        self.put(CHARTER, self.charter + "[不是标题](arch/notes.md#示例)")
        self.validate("锚点不存在")

    def test_no_read_outside_repository(self):
        external = self.put("../outside.md", "# 外部")
        self.put(CHARTER, self.charter + "[越界](%2e%2e/outside.md#外部)")
        self.validate("越界")
        self.put(CHARTER, self.charter + "[软链](escape.md#外部)")
        try:
            (self.root / "escape.md").symlink_to(external)
        except OSError:
            self.skipTest("当前平台不允许建立软链")
        self.validate("软链")


class Distribution(unittest.TestCase):
    def test_metadata_and_assets(self):
        skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        version = re.search(r'^  version: "([^"]+)"', skill, re.M)[1]
        for name in re.findall(r"\]\(((?:assets|scripts)/[^)]+)\)", skill):
            self.assertTrue((SKILL / name).is_file(), name)
        for platform in ("claude", "codex"):
            manifest = json.loads((PLUGIN / f".{platform}-plugin/plugin.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["name"], SKILL.name)
            self.assertEqual(manifest["version"], version)
            self.assertEqual(manifest["author"]["name"], "antu58")
            self.assertEqual(PLUGIN / manifest["skills"] / manifest["name"], SKILL)


if __name__ == "__main__":
    unittest.main()
