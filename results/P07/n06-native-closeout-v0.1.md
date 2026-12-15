# N06 原生功能等价性综合收尾与 amd64 业务基线冻结

2026-12-15；N06 CLOSED（已规定功能及边界用例）。冻结的是当前研究范围的业务实现与已验收amd64 ELF，不宣称P07/F01结项、生产准入、所有系统调用异常或所有平台等价。

## 证据索引

| 阶段 | 已验收范围 | 记录 |
|---|---|---|
| N04 | amd64 musl 静态ELF、ABI、CLI | [N04](n04-native-amd64-v0.1.md) |
| N05 | C/Python、Python/C、C/C端到端互通 | [N05](n05-interoperability-v0.1.md) |
| N06.I | 双角色本地UDP/TAP边界、控制超时、信号、peer | [N06.I](n06-interface-v0.1.md) |
| N06.S | 五组启动、超时与显式恢复、仅HY2 Client重启 | [N06.S](n06-startup-v0.1.md) |
| N06.M | 四组MTU、原配置恢复 | [N06.M](n06-mtu-v0.1.md) |
| N06.D | 双通道交错隔离及各自收发闭合 | [N06.D](n06-dual-v0.1.md) |
| W01 | Actions真实Linux网络实验环境 | [W01](w01-network-lab-v0.1.md) |
| W02/N06.E | 双向长度边界补充、端口碰撞、延迟listener | [N06.E](n06-edge-v0.1.md) |

N05及N06.I/S/M/D/E采用同一42,656B ELF，N04后无C源码业务变更；保留首次musl编译类型转换修订与W02首次交付失败历史。N05、N06.S/M/D的集成正常路径合计728帧466232B（158+239+215+116帧、99724+164466+146074+55968B，收发端不重复计，含背景流量；非独立逐字节核对所有帧或性能指标）。N06.I/E本地用例单独归档，不混入集成计数。

## 冻结身份

- 源码：prototypes/external-tap/native/adapter.c，blob a7da7f6eb34e27a6e6c4a6dfacb4a97953d16aa5，构建commit2527457b2eab0bb547384ca6ca85fc223056653e。
- 原参考：adapter-independent.py blob 3d394ff5670ad3bafd82cc155d7a6b043fd41968；adapter-ports.py blob ce0a02343b2055ffba2976fe8d98a4f1bd97e1e8；不改。
- 协议v1.0、CLI v1.1，14..1514B标准帧、不带FCS；三要素role/tap/port，固定loopback，Client动态端口、Server固定端口/peer学习，10s/30s控制，1515B缓冲区。MTU、持久设备和服务管理由部署层承担。
- ELF amd64 musl，42656B，SHA256 69c549119dd7ea9f4e9383ca05abae4e53ddabeff8566d33a8a10b7ba5c6a97f。构建Run49509725742/Artifact16862224379；原ZIP SHA256 633fcae5f829b158d6ee614e55c7de72ec2c0b6e2f436ce8d1c46e9b9d4b4d77。Artifact到期2027-01-14，需另行永久归档；本次不发布Release、不提交二进制、不宣称已永久保存。
- N06.E 实机环境为Actions Linux；其他N06实机使用原两独立Incus容器。后者部署保持不变。

## 剩余范围

W03将已有N06.I接入自动化并建立可复用的回归入口；当前W02只接受固定候选、并非任意新构建自动验收。N07多架构工具链/ABI及实际运行（arm64、ARMv5软浮点目标）待实施。L04.03–05正式服务生命周期、实际HY2延迟启动、自动恢复与故障注入待验收。原生阻塞I/O、持续饱和、信号竞态、特权attach-only竞态、跨通道尚未监听端口冲突、非对称MTU分片、完整VLAN/IPv6、长期/资源/性能均未作通过声明；按既定范围与实际需求归后续研究，不为此重启N06已通过专项。F01未结项。下一步建议W03后N07，具体方案另评审。
