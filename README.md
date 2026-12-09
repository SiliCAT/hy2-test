# hy2-test — HY2-DTQ

Hysteria 2 Datagram Transport Qualification（二层网络数据流承载能力研究）。

本仓库是 HY2-DTQ 正式研究工作入口：实验设计、程序、测试脚本、版本基线及可公开的实验结果统一在此维护。宿主及 Incus 容器的实际部署配置继续由基础设施仓库维护。

**唯一目标（2026-12-09 校准）**：基于 Hysteria 2 Datagram Transport 实现可运行的二层 TAP 网络接入方式。Datagram 能力研究是实现 TAP 的前置技术工作；效率、资源节省及性能优化属于后续独立项目。详见 [目标校准后的研究计划](docs/research-plan.md)。

## 状态

- E00：实验基础设施功能性验收通过（2026-12-09），参见 [E00 摘要](docs/experiment-infrastructure.md)。
- P00：B01–B06 已通过首次资格审查（Run 48247691153）；Go 1.26.12 与两套依赖基线已归档，新增跨轮次锁定校验，测试分支及 main 回归均通过（Run 48249583518 / 48249904501）。B07 实机准入、环境身份及首轮功能参数审核完成；不设置额外资源保护，P00 结项。参见 [P00](docs/source-baseline.md) 与 [构建验收记录](results/P00/build-qualification-v0.1.md)。
- P01：TAP 基础设施、A00 构建及 E01/E02 实机功能验收通过（9/9 用例、15,000 个唯一有效数据报）；见 [P01 实机验收](results/P01/a00-functional-v0.1.md)。main 构建回归 Run 48259030177 通过。
- P02–P04：面向 TAP 的必要 Datagram 功能验证待实施；A01 原版 Hysteria UDP Forwarding 实施入口见 [A01](docs/p02-a01.md)，9/9 实机功能用例通过，见 [A01 实测](results/P02/a01-functional-v0.1.md)；P05 性能/资源研究延后；P06 传输准入、P07 TAP 最小实现与端到端功能验收待实施，参见 [研究计划](docs/research-plan.md)。

## 原则

上游原版优先；单变量实验；先原生 UDP，后协议对照；前置 Datagram 实验不引入 TAP，随后实现最小 TAP Adapter；全程隔离于生产网络。不修改上游协议栈来掩盖缺陷；若能力不足，先形成证据再评审最小必要扩展。实验结论区分 SPEC、SRC、TEST、HYP。每次运行应能追溯到源码、二进制、实验参数及原始证据。

本仓库为公开仓库：不提交实际管理网络地址、私钥、认证信息、含生产流量的抓包或未经审核的原始日志。
