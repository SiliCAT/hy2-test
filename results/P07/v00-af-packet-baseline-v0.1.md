# P07.V00 AF_PACKET 后端实验基线 v0.1

2026-12-16，**V00 CLOSED（分支、设计、实验计划归档范围）**。V01 NOT STARTED。没有新的 C 构建或网络实测。

## 1. 分支与冻结输入

| 项目 | 固定值 |
|---|---|
| 仓库 | SiliCAT/hy2-test |
| 原实验分支 | test/p07-external-tap |
| 新实验分支 | test/p07-af-packet |
| 精确基线 | [77be229bbeae0c8f9c5abcf6582852e6d4c1e240](https://github.com/SiliCAT/hy2-test/commit/77be229bbeae0c8f9c5abcf6582852e6d4c1e240) |
| main | 7c1a7fb58140a7ce19677f508f80b17eefa58bb9 |
| C 源码 | prototypes/external-tap/native/adapter.c |
| Git blob | 029129682bb66848df527aa251ab17ab15e52200 |
| adapter.c SHA256 | dacf4f8a33e9fec89aa76079fe78a178984d8ef45dfba64881e29900bb6428e0 |
| 原协议 | v1.0 |
| 原 CLI | v1.2 |
| 上游依赖 | 原版 Hysteria 2 v2.14.0 |

实际核验原分支 HEAD 与精确基线 identical，创建新分支后再次比较 independent branch 与该基线 identical（0 ahead / 0 behind）。回读基线 C 文件复算 SHA256，与 E07.D06 归档一致。设计与计划提交后，新分支 C 文件内容和 blob 均与基线一致，main 与原实验分支仍处于原提交。

## 2. V00 归档文件

- [AF_PACKET / veth 设计案 v0.1](../../docs/p07-af-packet-design-v0.1.md)，commit `90592c1ebef5ad55de841a340fc48a14b7f82a4e`，归档文件 SHA256 `84046783a5455c82664d7074e9c7b9608bc946402d9032296621dc2d0e49ebbb`，Git blob `78450330edf86a8c51ec30c35774841c19eab0fe`。回读内容与提交输入完全一致。
- [研究计划](../../docs/research-plan.md)，commit `377744d9d64c9900c90729cf34ef6086858d0d33`，追加 V00–V07 序列及 V01 接续断点，原历史记录保留。回读完全一致。
- 本记录，固定 V00 的基线、验收边界和下一步。

公开仓库版设计根据原设计案编制，部署示例使用 RFC 5737 文档地址、通用 Incus remote 名称，省略私人现网拓扑细节，技术设计约束不变。原私有设计档案保持原样。

V00 不修改 C、原 Python 参考实现、实验脚本、CI 工作流或真实部署配置。不会因为新分支建立而重新判定旧实验，也不自动替换任何已冻结的 Artifact、合并 main 或发布 Release。

## 3. 既有候选身份（引用历史独立审核）

依据 [E07.D06 双 LP64 CI 归档](e07-d06-address-v0.1.md)，保留以下候选身份作为 TAP 回归对照。V00 未下载这些 Artifact 或重新执行其验收。

| 架构 | ELF SHA256 | Candidate Artifact |
|---|---|---|
| amd64 | 1ddb2b0f5a7df6452e6049abffb12d5b89ae796758fd0071e7c586665644fdbb | [16938799473](https://github.com/SiliCAT/hy2-test/actions/runs/49669297567/artifacts/16938799473) |
| arm64 | 9067b63531632670dddae8e22d7b2a5759b409053e49fe6f7e66b1136873f5b8 | [16940072282](https://github.com/SiliCAT/hy2-test/actions/runs/49669297567/artifacts/16940072282) |

双 LP64 CI 已归档，ARMv5 v1.2 实机回归及正式交付等原待办不变。Artifact 保留期有限，后续使用须核对身份，不静默替换。用户会话中的单通道实机实验与延期项目保留原范围，本记录不将讨论日志等同于新仓库验收。

## 4. 下一断点 V01

在独立 Linux network namespace 内使用 veth pair 和隔离网桥验证 AF_PACKET。业务网络 MTU1500，原生 UDP 对照网络按需 MTU1600，无公网、HY2 实例或生产 LAN 依赖。可复用 [W01](../../docs/workflow-network-lab.md) 及 `scripts/p07-e07-address.py` 的隔离和逐帧验证经验。

| 子项（建议） | 内容 | 证据 |
|---|---|---|
| V01.01 | 环境准入与独立拓扑 | kernel、iproute2、接口类型/ifindex、MTU、namespace、父环境不变 |
| V01.02 | 单 Socket 双向 L2 原语、多 MAC | 标记广播/组播/已学习及未知单播、OTHERHOST、逐帧字节与 SHA256、双向正常 |
| V01.03 | 出站过滤和 offload 可观测性 | 内核与用户态过滤、AUXDATA/截断、真实 TCP/UDP 校验和对照、无重复封装 |
| V01.04 | 权限及生命周期 | 初始化 NET_RAW、权限收缩后继续收发、不能新建 Raw Socket、混杂成员释放、异常/正常清理 |

以上只确定 V01 的工作方向，具体实验步骤和执行器在 V01 实施时细化。V01 通过之后才进入现行 C Adapter 的增量修订 V02；不提前宣称 AF_PACKET 支持已完成。

V00 与 V01–V07 的工作状态以 [研究计划](../../docs/research-plan.md) 为索引。原 E07.D06、D07 及 N07 的独立验收记录不改判。
