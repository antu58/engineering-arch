# engineering-arch · 工程架构

用户填了一个字段，谁保存它，哪一端真正用了它？这个 Agent Skill 从实际调用链核对架构，用一页 `ARCHITECTURE.md` 说明系统全景、模块分工与项目取舍，历史错题按域查阅。界面视觉规范仍归 `DESIGN.md`。

## 工程分工

| Skill | 要回答的问题 | 项目入口 |
| --- | --- | --- |
| [engineering-arch](skills/engineering-arch/SKILL.md) | 要不要做？哪一层负责？ | `ARCHITECTURE.md` |
| [engineering-test](https://github.com/antu58/engineering-test) | 哪些需求受影响？如何证明改对了？ | `TESTING.md` |

环境、发布与回退以项目的 `OPS.md` 为准。

## 七条核心铁律

1. **先查入与出的对称性**。数据有没有实际生效？配置在哪里看、改、撤回？谁能关闭、撤权、清理和恢复？从入口一路查到终点。
2. **先说不做什么**：列出 Non-Goals，对比不做、复用和新建。
3. **原生优先**：能直接用底层能力，就不加控制层或常驻提示词。
4. **边界各有归属**：在有权威信息的可信层校验，业务不重复猜测来源。
5. **单向门先审**：不可逆改动先明确失败、重试幂等、取消与新旧兼容。
6. **安静默认**：有意图再触发高成本操作，不在启动时提前索权。
7. **退役要彻底**：保住共享能力，清除旧路径，把真实代价与现行红线写入错题本。

## 快速初始化

安装到当前工具，或在本仓使用 [Codex](.codex-plugin/plugin.json) / [Claude Code](.claude-plugin/plugin.json) 插件清单。

```sh
npx skills add antu58/engineering-arch
```

在业务仓根目录打开会话，按需要选择：

```text
$engineering-arch 只读核查导出任务状态从写入到各端展示的链路，逐项给出代码位置和缺口。
$engineering-arch 获准初始化架构入口。保留已有规则，按现有决策提炼信条，未证实的历史不写入错题本。
```

获准后仅补 [AGENTS.md 的两行指引](skills/engineering-arch/assets/AGENTS.md)，按[根页模板](skills/engineering-arch/assets/ARCHITECTURE.md)整理产品目标、链路图、模块地图及 5–7 条核心信条。地图直链 `arch/lessons/<domain>.md` 或经 `arch/lessons/index.md` 导航。旧表可继续使用，新条目只写任务号、主题、红线与反例，合流才编号。无历史只留错题本标题。重大取舍链接[评审稿](skills/engineering-arch/assets/review-1pager.md)或原决策。

## 离线校验

在**业务 Git 仓库根目录**运行。需要 Git 和 Python 3.9+ 标准库。`SKILL_DIR` 指向实际安装目录（下例为 Codex 全局安装），不要复制校验脚本到业务仓。

```sh
SKILL_DIR="$HOME/.codex/skills/engineering-arch"
python3 "${SKILL_DIR:?}/scripts/validate_arch.py" --strict
```

只读检查触发指引、四块核心结构、错题跨文件重号、字段和本地链接。根页超过 5 条内联编号或 8 KiB 时建议拆分，不阻断。合流时加 `--parent <目标提交> --parent <分支提交>`（可重复），缺失、改号或改义需链接裁决，详见 [Skill](skills/engineering-arch/SKILL.md)。结构通过不能代替用例实跑。

在**本 Skill 仓库根目录**验证模板和校验器：

```sh
python3 -m unittest discover -s tests -v
```

[MIT License](LICENSE)
