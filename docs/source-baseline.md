# P00 — 源码与实验基线冻结

状态：进行中。2026-12-09 已完成 Run 48247691153 的 B01–B06 资格审查，独立下载复验三份 Artifact。实际 Go 1.26.12、源码和依赖候选基线已确认并锁入仓库，跨轮次锁定机制已通过测试分支及 main 回归；B07 实机准入未执行。详见 [验收记录](../results/P00/build-qualification-v0.1.md)。

## 上游源码身份（已确认）

| 对象 | 固定 Commit | Go 声明 | QUIC 依赖声明 |
|---|---|---|---|
| Hysteria 2 app/v2.14.0 | c2b181e0b0e72b077e4b0b7297735af14d1f9929 | 1.26.0 | github.com/apernet/quic-go v0.65.1-0.20261109005002-2895f039137a |
| sing-quic | 6fa4bb84d0bd9effe171a6d93efc3470d1daf852 | 1.25.0 | github.com/sagernet/quic-go v0.61.0-sing-box-mod.15 |

- Hysteria 上游仓库现位于 [HyNetworks/hysteria](https://github.com/HyNetworks/hysteria)，原 apernet/hysteria 仓库地址重定向；Go module 路径仍为 github.com/apernet/hysteria。
- app/v2.14.0 的 annotated tag object 为 26514057c6376401599614875565e941be3ba372，解析后的 commit 为上表所列。
- [Hysteria app/go.mod](https://github.com/HyNetworks/hysteria/blob/c2b181e0b0e72b077e4b0b7297735af14d1f9929/app/go.mod)、[core/go.mod](https://github.com/HyNetworks/hysteria/blob/c2b181e0b0e72b077e4b0b7297735af14d1f9929/core/go.mod)、[extras/go.mod](https://github.com/HyNetworks/hysteria/blob/c2b181e0b0e72b077e4b0b7297735af14d1f9929/extras/go.mod)、[go.work](https://github.com/HyNetworks/hysteria/blob/c2b181e0b0e72b077e4b0b7297735af14d1f9929/go.work)：Go 1.26.0；workspace use app/core/extras。app 通过 local replace 使用同一 checkout 下的 core、extras；extras local replace core。占位版本不表示正式发布版本，不能任意替换成最新 core。
- [sing-quic/go.mod](https://github.com/SagerNet/sing-quic/blob/6fa4bb84d0bd9effe171a6d93efc3470d1daf852/go.mod)：Go 1.25.0，github.com/sagernet/sing v0.9.0-beta.4。
- Go 声明不是实际编译器版本。尤其需核对依赖传递的最低 Go 要求。两套实现独立构建，记录实际 toolchain；不合并 module graph，不升级依赖来解决未分析的构建错误。

## P00 待完成

- [x] 固定 Hysteria Tag 及完整 commit；固定 sing-quic 完整 commit。
- [x] 核查主要 go.mod、workspace 与 QUIC 依赖声明。
- [x] 对固定源码重新审核关键 UDP API、分片、队列、生命周期实现；参见 [源码审核底本 v0.1](source-audit.md)，区分 SRC 与 HYP；依赖内部路径及运行测试仍待补证。
- [x] 确认实际 Go patch 版本、构建环境及 GOOS/GOARCH、CGO、flags；归档模块版本表、checksum 差异和完整归一化 Module Graph 哈希至 [p00-locks](../configs/p00-locks/)；原始 JSON 与完整校验文件保存在经独立复验的证据 Artifact。
- [x] 构建原版 amd64 及 arm64 交叉产物、保存构建日志、go version -m 与 SHA256；sing-quic 两架构库编译通过。ARM 实机尚未执行。
- [x] main 回归：Run 48249904501，新增跨轮次依赖锁定检查和 B01–B06 全流程通过，三个 Artifact 独立下载复验通过。
- [ ] 记录实验容器镜像 fingerprint、Incus 版本、CPU、内核、资源约束及独立网络校准参数。
- [x] 建立实验记录格式设计：参见 [构建与实验记录基线](experiment-baseline.md)；机器可读 schema 与实现待 P01。
- [ ] 冻结 T01–T04 首轮参数，并完成 P00 准入审核；初始参数提案见 [构建与实验记录基线](experiment-baseline.md)。

P01 开发前完成以上必要冻结；本文件不代表任何运行时验收。
