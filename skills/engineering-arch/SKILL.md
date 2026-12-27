---
name: engineering-arch
description: Maintain ARCHITECTURE.md, project tenets, producer-consumer closure checks and superseded architecture lessons across web, backend, desktop, mobile and AI agent systems. Use before non-trivial features or refactors, during architecture/code audits, for periodic subtraction reviews, and when retiring flawed designs.
license: MIT
metadata:
  version: "1.1.1"
  display_name: "工程架构"
  publisher: antu58
---

# 工程架构

减法巡检和评审只读。先读项目约束与根 `ARCHITECTURE.md`，沿实际调用核产品目标和现行红线。实施另获授权。

## 七条核心铁律

1. **先查入与出的对称性。** 写入后谁读、何时生效？配置在哪看、改、撤？任务与权限怎么停、恢复、拒绝晚到结果？例如切换设备后看实际派发和撤权后的旧请求。只有存库、响应或提示词就列缺口。
2. **先算不做的代价。** 讲不清哪个用户场景受损，就别新增开关、转发层或台账。
3. **原生优先。** 复用系统、数据库和运行时。模型只收本轮契约。
4. **分清边界。** 入口验身份，掌握对象的一层验归属。提示和字符串过滤不能替代权限控制。
5. **难回退的决策先审。** 持久化、协议和不可逆写删先定兼容、幂等、取消和恢复。旧请求不能触发新危险动作。
6. **安静默认。** 未获意图不扫描、索权或唤醒额外链路。未知不等于拒绝。
7. **拆旧要收尾。** 解耦共用能力，约定退出条件。到期清掉旧调用、配置、夹具和说明，保留真实反例。

## 一页入口与合流交接

- 获准初始化时只补缺少的[触发指引](assets/AGENTS.md)。[根页](assets/ARCHITECTURE.md)保留产品目标、取舍和错题本。重大跨模块或不可逆决策才用[一页评审](assets/review-1pager.md)，已有决策直接链接。遇相反规则只停争议项，产品在原任务给出同一输入应发生和绝不能发生的结果。
- **一条红线一行。** 只记能改变下次决策的教训，重复事故加强原反例。用 `#任务号 主题` 加约束、`[反例](tests/test_export.py)` 或 `观察点：重放旧通知结果不变；补验人：导出负责人`。历史为空就留标题。保留旧表、旧号和[必要依据](assets/lesson-entry.md)。
- **合流核对所有父版本。** 作者交行为、父版本与已验范围。合流人补 `AL-031 ·` 前缀，核对同号异义和同题改义，按共享状态重跑组合反例。父版本缺失不下集成结论。商业差异只在衍生仓映射。回归用 `engineering-test`，变更回退用 `engineering-ops`。

## 离线结构校验

初始化、改信条、错题、评审稿或合并前，在目标 Git 根用 Python 3.9+ 调用已安装的[校验器](scripts/validate_arch.py)。`SKILL_DIR` 为本文件所在绝对目录，禁止复制脚本到业务仓。

```sh
python3 "${SKILL_DIR:?}/scripts/validate_arch.py" --strict
```

校验入口、编号、反例文件与链接。文件存在不能证明反例会触发，须核对实际调用与失败原因。

合流时追加 `--parent <父提交>`，每个父版本一次。工具只读本地提交，逐条比较编号、主题与红线正文。需要变更时，从根页链接已有决策，例如 `[裁决 abcdef123456:AL-029](arch/reviews/merge.md)`，照抄报错中的来源标识即可。合流人复核裁决范围和新旧用例，不能凭一个链接判定通过。
