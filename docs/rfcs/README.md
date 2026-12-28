# SessionBench RFCs · 研究与协议提案

Use an RFC when a change affects what a score means, which evidence a solver may see, the unit of comparison, or a contract shared by multiple runners. A new task following existing rules uses the [task process](../../CONTRIBUTING.md). Corrections to wording and isolated implementation changes can use an ordinary PR.

改变成绩含义、可见证据、比较单位或多个运行器共用的约定时，先写提案。遵循既有规则的新题走出题流程。文字修正和局部实现可直接提 PR。

| Proposal / 提案 | Status / 状态 | Related protocol / 相关协议 |
| --- | --- | --- |
| [One decision, three measurements](one-decision-three-measurements.md) · [同一决策，三种测量](one-decision-three-measurements.zh-CN.md) | Proposed / 提议中 | [Metrics](../METRICS.md), [execution](../EXECUTION.md) |
| [Build a session retriever](../AGENTIC_RETRIEVAL_RFC.md) · [开发历史检索工具](../AGENTIC_RETRIEVAL_RFC.zh-CN.md) | Proposed, public pilot / 提议中，已有公开试验 | [Builder](../BUILD_RETRIEVER.md) |

## Open and review a proposal · 提交与评审

1. Check this index and open PRs. Use a stable descriptive slug under this directory. Add English and Simplified Chinese siblings in one PR, link both here and retain existing permalinks. The proposing PR records the author and discussion. A related pilot may ship separately with a link back.
2. Describe the decision and current behavior, hypothesis and counterexample, affected contracts and alternatives, experimental unit, controls, budgets, privacy, verification, adoption criteria and rollback. Mark missing evidence. Include one concrete example and a way to reproduce or falsify the claim.
3. A reviewer independent of the author checks both languages against the same example. Check for label leakage, duplicated families, changed denominators, metric gaming, unsupported claims and effects on older submissions. Record disagreements and the resolution in the PR.

先查索引和在途 PR。文件名用稳定的英文短名，中文加 `.zh-CN`，同一 PR 更新双语正文与索引，旧链接保留。写明现状、假设与反例、影响和备选、比较单位、对照、预算、隐私、验证、采纳与回退。给出可复核的例子，注明缺证。一名独立评审者核对双语语义，检查泄题、同源重复、分母变化、刷分空间、过度推断和旧提交兼容性。在 PR 留下分歧与处理结果。

## Status and compatibility · 状态与兼容

- **Proposed** opens discussion. Merging a proposal only makes it discoverable. Published scoring rules remain in force.
- **Accepted** requires a maintainer decision with the independent review and evidence linked in the index. Record the affected protocol revision and migration plan. Track implementation and validation separately. Activate scoring only through the owning protocol and runner with replay evidence.
- **Withdrawn** records why the work stopped. **Superseded** links both directions to the replacement. Keep historical versions readable. A material change to an accepted comparison requires a new proposal. Never silently combine scores across protocol versions.

合入提案只表示可以查阅。采纳需维护者明确决定，在索引关联独立评审、证据、协议版本和迁移方案。实现与验证单独记录，计分规则通过协议与运行器的回放验证后生效。撤回说明原因，替代时双向链接。改变已采纳的比较方法另提新案。旧版可追溯，跨版本成绩分列。
