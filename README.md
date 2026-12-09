# hy2-test — HY2-DTQ

Hysteria 2 Datagram Transport Qualification（二层网络数据流承载能力研究）。

本仓库是 HY2-DTQ 正式研究工作入口：实验设计、程序、测试脚本、版本基线及可公开的实验结果统一在此维护。宿主及 Incus 容器的实际部署配置继续由基础设施仓库维护。

**研究命题**：未经修改的 Hysteria 2 Datagram Transport 能否高效、稳定地承载持续的二层网络数据流？

## 状态

- E00：实验基础设施功能性验收通过（2026-12-09），参见 [E00 摘要](docs/experiment-infrastructure.md)。
- P00：已确认两套上游源码身份及主要依赖声明；工具链、构建与实验记录基线待冻结，参见 [P00](docs/source-baseline.md)。
- P01–P06：待实施，参见 [研究计划](docs/research-plan.md)。

## 原则

上游原版优先；单变量实验；先原生 UDP，后协议对照；不引入 TAP 或生产网络；不修改上游协议栈来掩盖缺陷。实验结论区分 SPEC、SRC、TEST、HYP。每次运行应能追溯到源码、二进制、实验参数及原始证据。

本仓库为公开仓库：不提交实际管理网络地址、私钥、认证信息、含生产流量的抓包或未经审核的原始日志。
