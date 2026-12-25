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

    def validate(self, fail=None, strict=True, cwd=None):
        command = [sys.executable, SCRIPT] + (["--strict"] if strict else [])
        result = subprocess.run(command, cwd=cwd or self.root, env=self.env, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        output = result.stdout
        self.assertNotIn("Traceback", output)
        self.assertEqual(result.returncode, int(fail is not None), output)
        if fail:
            self.assertIn(fail, output)
        return output

    def test_templates_read_only(self):
        self.assertIn("0 个错误，0 个警告", self.validate())
        for source, folder in [("review-1pager.md", "reviews"), ("lesson-entry.md", "lessons")]:
            self.put(f"arch/{folder}/example.md", (ASSETS / source).read_text(encoding="utf-8"))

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

    def test_line_budget(self):
        for count in (150, 151, 220, 221):
            with self.subTest(count=count):
                self.put(CHARTER, self.charter + "\n" * (count - len(self.charter.splitlines())))
                if count == 150:
                    self.validate()
                elif count <= 220:
                    self.assertIn("1 个警告", self.validate(strict=False))
                    self.validate("150 行")
                else:
                    self.validate("220 行", strict=False)

    def test_product_goal_required(self):
        for goal in ("", "## 产品目标\n", "## 产品目标\n<!-- 待定 -->\n", "## 产品目标\n```\n示例\n```\n"):
            with self.subTest(goal=goal):
                self.put(CHARTER, re.sub(r"## 产品目标.*?(?=## 核心信条)", goal, self.charter, flags=re.S))
                self.validate("缺少产品目标", strict=False)

    def test_product_goal_before_tenets(self):
        self.put(CHARTER, self.charter.replace("## 产品目标", "## Tenets").replace("## 核心信条", "## 产品目标"))
        self.validate("依次写产品目标")

    def test_tenets_section_required(self):
        self.put(CHARTER, self.charter.replace("## 核心信条", "## 口号"))
        self.validate("缺少核心信条")

    def test_tenet_wording_is_not_a_gate(self):
        for item in ("宁可延迟展示，也不猜测结果。", "放弃本地推断，换取各端一致。", "结果只认服务端，断网时显示上次快照。"):
            with self.subTest(item=item):
                self.put(CHARTER, re.sub(r"^3\. .*", f"3. {item}", self.charter, flags=re.M))
                self.assertIn("0 个错误，0 个警告", self.validate())
        self.put(CHARTER, re.sub(r"^3\. .*", "3. 保证质量", self.charter, flags=re.M))
        self.assertIn("取舍", self.validate())
        self.put(CHARTER, re.sub(r"^3\. .*", "3. TODO", self.charter, flags=re.M))
        self.validate("信条内容", strict=False)

    def test_empty_history_is_valid_but_table_required(self):
        empty = re.sub(r"^\| (编号与状态|原设计设想|真实代价|现行红线) .*\n", "", self.charter, flags=re.M)
        self.put(CHARTER, empty)
        self.validate()
        self.put(CHARTER, empty.replace("## 架构错题本", "## 记录"))
        self.validate("错题本")

    def test_lesson_fields_required_for_each_entry(self):
        for key in ("编号与状态", "原设计设想", "真实代价", "现行红线"):
            row = next(line for line in self.charter.splitlines() if line.startswith(f"| {key} |"))
            for replacement in ("", f"| {key} |   |", f"| {key} | TODO |"):
                with self.subTest(key=key, replacement=replacement):
                    self.put(CHARTER, self.charter.replace(row, replacement))
                    self.validate("错题", strict=False)

    def test_last_entry_and_duplicates(self):
        self.put(CHARTER, self.charter.replace("AL-002", "AL-001"))
        self.validate("重复编号 AL-001")
        self.put(CHARTER, self.charter.replace("### 评审触发条件", "| 编号与状态 | AL-003 · Avoided |\n### 评审触发条件"))
        self.validate("缺少原设计设想")

    def test_lesson_id_and_status(self):
        for value in ("AL-002", "Avoided", "AL-002 · Proposed", "AL-X · Superseded", "AL-002 · Avoided?"):
            with self.subTest(value=value):
                self.put(CHARTER, self.charter.replace("AL-002 · Avoided", value))
                self.validate("错题编号与状态")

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
        self.assertIn('version: "1.0.1"', skill)
        self.assertIn("publisher: antu58", skill)
        self.assertTrue(70 <= len(skill.splitlines()) <= 95)
        charter = (ASSETS / CHARTER).read_text(encoding="utf-8")
        self.assertTrue(60 <= len(charter.splitlines()) <= 150)
        goal = charter.split("## 产品目标")[1].split("## 核心信条")[0].strip()
        self.assertTrue(5 <= len(goal.splitlines()) <= 8)
        self.assertNotRegex(goal, r"按钮|接口|API")
        self.assertIn(len((ASSETS / AGENTS).read_text(encoding="utf-8").splitlines()), (2, 3))
        for name in re.findall(r"\]\(((?:assets|scripts)/[^)]+)\)", skill):
            self.assertTrue((SKILL / name).is_file(), name)
        for platform in ("claude", "codex"):
            manifest = json.loads((PLUGIN / f".{platform}-plugin/plugin.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["name"], SKILL.name)
            self.assertEqual(manifest["version"], "1.0.1")
            self.assertEqual(manifest["author"]["name"], "antu58")
            self.assertEqual(PLUGIN / manifest["skills"] / manifest["name"], SKILL)


if __name__ == "__main__":
    unittest.main()
