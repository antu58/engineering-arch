"""在目标 Git 根目录离线校验架构入口、信条、错题和 Markdown 引用。"""

import argparse
from functools import lru_cache
from html import unescape
import os
from pathlib import Path
import re
import subprocess
import unicodedata
from urllib.parse import unquote

CHARTER = Path("ARCHITECTURE.md")
AGENTS = Path("AGENTS.md")
ARCH = Path("arch")
FIELDS = ("编号与状态", "原设计设想", "真实代价", "现行红线")
ITEM = re.compile(r"^(?:[-+*]|\d+[.)])\s+(.+)")
DECISION = re.compile(r"(AL-\d{3,})\s*·\s*(Superseded|Avoided)")
TOPIC = re.compile(r"(?:(AL-\d{3,})\s*·\s*)?(#[\w.-]+\s+\S.*)")
OBSERVE = re.compile(r"观察点[：:]\s*([^；;]+)[；;]\s*补验人[：:]\s*(.+)")
LINK = re.compile(r'\[[^\]]*\]\(\s*(<[^>]+>|(?:[^\s()]|\([^()]*\))+)'
                  r'''(?:\s+(?:"[^"]*"|'[^']*'|\([^)]*\)))?\s*\)''')
DEFINITION = re.compile(r"^\[([^]]+)\]:\s*(<[^>]+>|\S+)")
REFERENCE = re.compile(r"\[([^]]+)\]\[([^]]*)\]")


def rows(text):
    """忽略示例和注释，保留文件行号。"""
    text = re.sub(r"<!--.*?(?:-->|\Z)", lambda m: "\n" * m[0].count("\n"), text, flags=re.S)
    fence = ""
    for num, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if fence:
            if line.startswith(fence) and not line.strip(fence[0]):
                fence = ""
        elif match := re.match(r"^(`{3,}|~{3,})", line):
            fence = match[1]
        elif line:
            yield num, line


@lru_cache(maxsize=None)
def anchors(path):
    """GitHub 常用标题、显式 HTML 锚点与重名后缀。"""
    found = set()
    previous = (0, "")
    for num, line in rows(path.read_text(encoding="utf-8-sig")):
        found.update(re.findall(r'''<a\s+(?:id|name)=["']([^"']+)["']''', line, re.I))
        heading = re.match(r"^#{1,6}\s+(.+)", line)
        if heading:
            title = re.sub(r"\s+#+$", "", heading[1])
        elif re.fullmatch(r"=+|-+", line) and previous[0] == num - 1:
            title = previous[1]
        else:
            previous = (num, line)
            continue
        title = re.sub(r"!?\[([^]]*)\]\([^)]+\)", r"\1", title)
        title = re.sub(r"<[^>]+>", "", title)
        title = re.sub(r"(?<!\w)(_+)(.+?)\1(?!\w)", r"\2", title)
        base = "".join(c for c in unescape(title).strip().lower()
                       if c in " -_" or unicodedata.category(c)[0] in "LMN").replace(" ", "-")
        slug = base
        suffix = 0
        while slug in found:
            suffix += 1
            slug = f"{base}-{suffix}"
        found.add(slug)
    return found


def local(path):
    return (not path.is_absolute() and ".." not in path.parts
            and not any(p.startswith(".") for p in path.parts)
            and path.resolve() == path.absolute())


def meaningful(value):
    return value.strip(" *`。.,，；;：:—-…_？?").lower() not in {"", "待补", "待定", "todo", "tbd", "n/a"}


def plain(line):
    return re.sub(r"(`+).*?\1", "", line)


def parent_page(ref):
    """只读本地提交，缺对象不下载，不用工作树文件代替历史版本。"""
    def git(*args):
        result = subprocess.run(["git", *args], capture_output=True,
                                env=dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL=""))
        if result.returncode:
            raise ValueError(f"父版本 {ref} 或其 {CHARTER} 不可用")
        return result.stdout.decode("utf-8-sig")

    sha = git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}").strip()
    return sha[:12], git("cat-file", "blob", f"{sha}:{CHARTER}")


class Audit:
    def __init__(self):
        self.errors = []
        self.warnings = []
        self.hints = []
        self.rules = {}
        self.proofs = {}
        self.decisions = set()

    def agents(self):
        if AGENTS.is_symlink() or not AGENTS.is_file():
            self.errors.append("缺少普通文件 AGENTS.md")
            return
        text = "\n".join(line for _, line in rows(AGENTS.read_text(encoding="utf-8-sig")))
        trigger = r"架构|立项|评审|巡检|重构|生产|architecture\b|review|refactor"
        if not (re.search(r"(?<![\w-])engineering-arch(?![\w-])", text, re.ASCII)
                and re.search(r"\bARCHITECTURE\.md\b", text, re.ASCII)
                and re.search(trigger, text.replace("ARCHITECTURE.md", ""), re.I)):
            self.errors.append("AGENTS.md：请写明架构触发条件、加载 engineering-arch 并先读 ARCHITECTURE.md")

    def charter(self, lines, historical=False):
        sections = {}
        section = None
        for num, line in lines:
            if heading := re.match(r"^##\s+(.+)", line):
                title = heading[1]
                section = next((key for key in ("产品目标", "核心信条", "错题本") if key in title), None)
                if re.search(r"\bTenets\b", title, re.I):
                    section = "核心信条"
                if section:
                    sections.setdefault(section, [])
            elif line.startswith("### ") and section != "错题本":
                section = None
            elif section:
                sections[section].append((num, line))
        self.lessons(sections.get("错题本", []), historical)
        if historical:
            return
        if not any(meaningful(line) for _, line in sections.get("产品目标", [])):
            self.errors.append("ARCHITECTURE.md：缺少产品目标章节或北极星承诺正文")
        if len(sections) == 3 and list(sections) != ["产品目标", "核心信条", "错题本"]:
            self.errors.append("ARCHITECTURE.md：依次写产品目标、核心信条、架构错题本")
        tenets = [(num, item[1]) for num, line in sections.get("核心信条", []) if (item := ITEM.match(line))]
        if not tenets:
            self.errors.append("ARCHITECTURE.md：缺少核心信条章节或列表")
        elif not 5 <= len(tenets) <= 7:
            self.warnings.append("ARCHITECTURE.md：建议保留 5–7 条核心信条")
        for num, item in tenets:
            if not meaningful(item):
                self.errors.append(f"{CHARTER}:{num}：信条内容为空或仍是占位符")
            elif not re.search(r"接受|放弃|宁可|宁愿|换取|代价|即使|而非|舍弃|承担", item):
                self.hints.append(f"{CHARTER}:{num}：请确认信条写清了取舍和代价")

    def lessons(self, lines, historical):
        # 新条目一行即可。兼容旧字段表，其中 Superseded/Avoided 指旧设计，红线仍有效。
        numbers = set()
        fields = {}
        header = False
        in_table = False
        divider = re.compile(r"\|\s*:?-+:?\s*\|\s*:?-+:?\s*\|?")
        for i, (num, line) in enumerate(lines):
            if not line.startswith("|"):
                in_table = False
                continue
            if divider.fullmatch(line):
                # 旧表可能直接把第一条“编号与状态”用作表头。
                in_table = in_table or not header
                header = True
                continue
            key, _, value = line.strip("|").partition("|")
            key, value = key.strip(" *`"), value.strip()
            where = f"{CHARTER}:{num}"
            topic = TOPIC.fullmatch(key)
            if not topic and key.startswith(("AL-", "#")):
                self.errors.append(f"{where}：错题请用 #任务号 主题，合流后加 AL-NNN · 前缀")
                continue
            if topic or key == FIELDS[0]:
                in_table = True
                self.complete(fields)
                fields = {}
                if topic:
                    number, name = topic.groups()
                    name = " ".join(name.split())
                    if name in self.rules:
                        self.errors.append(f"{where}：重复主题 {name}")
                    rule = self.compact(value, where, historical)
                    self.rules[name] = (number, rule)
                else:
                    decision = DECISION.fullmatch(value.strip(" *`"))
                    number = decision[1] if decision else None
                    if not number:
                        self.errors.append(f"{where}：错题编号与状态须为 AL-NNN · Superseded 或 Avoided")
                    fields[key] = num
                if number in numbers:
                    self.errors.append(f"{where}：重复编号 {number}")
                if number:
                    numbers.add(number)
            elif not in_table or (key not in FIELDS and i + 1 < len(lines) and divider.fullmatch(lines[i + 1][1])):
                continue
            elif not fields or key not in (*FIELDS, "证据") or key in fields or not meaningful(value):
                self.errors.append(f"{where}：错题字段缺失、重复、为空或无法识别")
            else:
                fields[key] = num
                if key == "现行红线":
                    self.rules[number] = (number, value)
                elif key == "证据":
                    self.proofs[number] = value
        self.complete(fields)
        if not header:
            self.errors.append("ARCHITECTURE.md：缺少架构错题本两列速查表")

    def complete(self, fields):
        if fields:
            for key in FIELDS:
                if key not in fields:
                    self.errors.append(f"{CHARTER}:{min(fields.values())}：错题缺少{key}")

    def compact(self, value, where, historical):
        rule = LINK.sub(lambda m: "" if m[0].startswith("[反例](") else m[0], value)
        rule = OBSERVE.sub("", rule).strip()
        if not meaningful(rule):
            self.errors.append(f"{where}：错题缺少现行红线")
        if not historical:
            visible = plain(value)
            observation = OBSERVE.search(LINK.sub("", visible))
            observed = observation and all(meaningful(v) for v in observation.groups())
            if not observed and not any(self.test_file(m[1]) for m in LINK.finditer(visible)
                                        if m[0].startswith("[反例](")):
                self.errors.append(f"{where}：红线须链接本地可执行[反例]，或写清观察点与补验人")
        return rule

    @staticmethod
    def test_file(link):
        path = Path(unquote(link.strip("<>").split("#")[0]))
        if not local(path) or not path.is_file():
            return False
        code = path.suffix.lower() in {
            ".py", ".sh", ".ps1", ".rb", ".go", ".rs", ".swift", ".kt", ".java", ".cs",
            ".c", ".cc", ".cpp", ".js", ".ts", ".jsx", ".tsx", ".cjs", ".mjs", ".dart",
        }
        if not code and (path.suffix or not os.access(path, os.X_OK)):
            return False
        with path.open("rb") as source:
            prefix = source.read(4096).strip()
        return bool(prefix) and (code or prefix.startswith(b"#!"))

    def merge(self, parents):
        for key, (number, _) in self.rules.items():
            if not number:
                self.errors.append(f"合流时为 {key} 分配展示编号")
        for ref in parents:
            sha, text = parent_page(ref)
            prior = Audit()
            prior.charter(list(rows(text)), historical=True)
            if prior.errors:
                self.errors.append(f"父版本 {sha}：{prior.errors[0]}")
                continue
            for key, (number, rule) in prior.rules.items():
                source = f"{sha}:{key}"
                current = self.rules.get(key)
                if current and (not number or current[0] == number):
                    # 旧表允许把同一条证据移到红线末尾，不能顺便改掉约束。
                    body = current[1]
                    if (body == rule or body == (rule + " " + prior.proofs.get(key, "")).strip()
                            or rule == (body + " " + self.proofs.get(key, "")).strip()):
                        continue
                if source not in self.decisions:
                    self.errors.append(f"父版本红线缺失、改义或改号 {source}，请保留或链接裁决")

    def links(self, doc, lines):
        definitions = {m[1].casefold() for _, line in lines if (m := DEFINITION.match(line))}
        for num, line in lines:
            visible = plain(line)
            if doc == CHARTER:
                for match in LINK.finditer(visible):
                    decision = re.match(r"^\[裁决 ([^\]]+)\]", match[0])
                    if decision:
                        target = Path(unquote(match[1].strip("<>").split("#")[0]))
                        if (target not in (AGENTS, CHARTER) and local(target) and target.is_file()
                                and target.suffix.lower() in {".md", ".markdown"}
                                and any(meaningful(s) for _, s in rows(target.read_text(encoding="utf-8-sig"))
                                        if not s.startswith("#"))):
                            self.decisions.add(decision[1])
            for label, ref in REFERENCE.findall(visible):
                if (ref or label).casefold() not in definitions:
                    self.errors.append(f"{doc}:{num}：未定义的链接引用：{ref or label}")
            targets = LINK.findall(visible)
            if definition := DEFINITION.match(visible):
                targets.append(definition[2])
            for link in targets:
                link = unescape(link.strip("<>"))
                if re.match(r"(?:[a-zA-Z][\w+.-]*:|//)", link):
                    continue
                url, _, fragment = link.partition("#")
                name = unquote(url.partition("?")[0])
                path = Path(os.path.normpath(doc.parent / name)) if name else doc
                anchor = unquote(fragment)
                where = f"{doc}:{num}"
                if not local(path) or not (path.is_file() or path.is_dir()):
                    self.errors.append(f"{where}：链接目标不存在、越界或经过软链：{path}")
                elif anchor and path.suffix.lower() in {".md", ".markdown"} and anchor not in anchors(path):
                    self.errors.append(f"{where}：锚点不存在：{path}#{anchor}")

    def document(self, path):
        if not local(path) or not path.is_file():
            self.errors.append(f"缺少普通文件或经过软链：{path}")
            return
        text = path.read_text(encoding="utf-8-sig")
        lines = list(rows(text))
        if path == CHARTER:
            count = len(text.splitlines())
            if count > 150:
                self.hints.append(f"{path}：{count} 行，按需索引历史，保留关键证据")
            self.charter(lines)
        self.links(path, lines)

    def project(self, parents=()):
        git = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
        if git.returncode or Path(git.stdout.strip()).resolve() != Path.cwd():
            self.errors.append("请在目标 Git 仓库根目录执行")
            return
        self.agents()
        self.document(CHARTER)
        if parents:
            self.merge(parents)
        if ARCH.is_symlink() or (ARCH.exists() and not ARCH.is_dir()):
            self.errors.append("arch/ 必须是普通目录")
            return
        for path in sorted(ARCH.rglob("*")):
            if path.is_symlink():
                self.errors.append(f"不检查软链：{path}")
            elif path.suffix.lower() in {".md", ".markdown"}:
                self.document(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strict", action="store_true", help="警告也判失败")
    parser.add_argument("--parent", action="append", default=[], metavar="REV",
                        help="合流时按父提交逐个核对现行红线，可重复指定")
    args = parser.parse_args()
    audit = Audit()
    try:
        audit.project(args.parent)
    except (OSError, ValueError, RuntimeError) as exc:
        audit.errors.append(f"无法检查项目：{exc}")
    for label, messages in (("错误", audit.errors), ("警告", audit.warnings), ("提示", audit.hints)):
        for message in messages:
            print(f"{label}：{message}")
    print(f"汇总：{len(audit.errors)} 个错误，{len(audit.warnings)} 个警告")
    return int(bool(audit.errors or (args.strict and audit.warnings)))


if __name__ == "__main__":
    raise SystemExit(main())
