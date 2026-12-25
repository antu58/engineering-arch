# engineering-arch · 工程架构

用户填了一个字段，谁保存它，哪一端真正用了它？这个 Agent Skill 从实际调用链核对架构，用一页 `ARCHITECTURE.md` 记录产品目标、项目取舍和已推翻的决策。界面视觉规范仍归 `DESIGN.md`。

## 工程治理铁三角

| Skill | 要回答的问题 | 项目入口 |
| --- | --- | --- |
| [engineering-arch](skills/engineering-arch/SKILL.md) | 要不要做？哪一层负责？ | `ARCHITECTURE.md` |
| [engineering-test](https://github.com/antu58/engineering-test) | 哪些需求受影响？如何证明改对了？ | `TESTING.md` |
| [engineering-ops](https://github.com/antu58/engineering-ops) | 如何受控变更、核验与回退？ | `OPS.md` |

## 七条核心铁律

1. **生产—消费闭环**：从 UI、API、表列和提示词追到权威来源与各端实际消费者，检查写而不用、无源推断和口径冲突。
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

获准后仅补 [AGENTS.md 的两行指引](skills/engineering-arch/assets/AGENTS.md)，按[一页纸模板](skills/engineering-arch/assets/ARCHITECTURE.md)依次写产品目标（5–8 行北极星承诺）、核心信条（5–7 条带取舍的判断）和架构错题本（附评审触发条件）。具体行为归测试清单与源码，单次需求归任务项验收标准，不把架构页写成 PRD。替换示例，无历史可留空表。仅重大跨模块改动或单向门使用[评审稿](skills/engineering-arch/assets/review-1pager.md)，证据较长再拆[错题详情](skills/engineering-arch/assets/lesson-entry.md)。

## 离线校验

在**业务 Git 仓库根目录**运行。需要 Git 和 Python 3.9+ 标准库。`SKILL_DIR` 指向实际安装目录（下例为 Codex 全局安装），不要复制校验脚本到业务仓。

```sh
SKILL_DIR="$HOME/.codex/skills/engineering-arch"
python3 "${SKILL_DIR:?}/scripts/validate_arch.py" --strict
```

只读检查触发指引、产品目标、信条列表、错题字段与重号，以及 `ARCHITECTURE.md` 和 `arch/` 下 Markdown 文档的相对链接与标题锚点。沿用模板的二级标题、单行列表和两列表格。根架构页超过 150 行警告，超过 220 行报错。默认仅错误失败，`--strict` 下警告也失败。信条取舍的措辞仅作提示，不阻断严格校验。结构通过不代表取舍合理或数据真的被使用。

在**本 Skill 仓库根目录**验证模板和校验器：

```sh
python3 -m unittest discover -s tests -v
```

[MIT License](LICENSE)
