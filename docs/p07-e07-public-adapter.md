# E07 公网 Adapter/TAP 集成与研究范围校准

2026-12-15 用户确认：项目唯一研究主体为外置 TAP ↔ UDP Adapter 的设计、实现、部署与功能验收。HY2/QUIC/TLS 是外部依赖，不承担其独立协议研究、全面性能评估、实现优化或完整测试。仅当其行为直接影响 Adapter 设计决策、功能正确性、部署可行性或故障恢复，才开展必要的定向审核与实验；证据充分即返回 Adapter 主线。此决策替代此前公网归档的 E06.03.A 接续提案，不重判历史证据。

## 接续与范围
- E00–E06.02/R CLOSED；E06.03.A/B/C 原版 HY2 独立性能/持续负载计划不再实施；E06.04/05 仅在 Adapter 具体问题需要时开展定向对照，不作为 E07 前置。TF 暂停。
- 原 N07 ARM64目标、N07.05 和旧 P07 L04.03–05/F01 断点保留，不因 E07 启动宣称其已完成。
- 两个公网实验容器均 amd64 Debian 13.8，原版 HY2 v2.14.0 同一 ELF，Client 本地 UDP 19002 → Server loopback 19003；现有 ACL、CA、监听、转发规则、HY2 参数不变。旧本地实验双容器不动。
- 复用冻结 C 源码与 [CLI v1.1](p07-adapter-cli-v1.1.md)、[接口 v1](p07-adapter-interface-v1.md)。14–1514 B，不含 FCS，不扩展 VLAN/Jumbo 或控制协议。使用独立实验 TAP/bridge，不接管理或业务物理网卡，不引入生产网络或默认路由。
- amd64 候选 Actions run 49603739259 artifact 16910726477；2026-12-15 实际下载 ZIP 19191 B SHA256 c955a169b3d14223af633e377ca0873a5f80b1f143b82fce1e5eb49f06eef27b，与 API 摘要一致；解包 ELF 42656 B SHA256 69c549119dd7ea9f4e9383ca05abae4e53ddabeff8566d33a8a10b7ba5c6a97f，与冻结记录一致。file 显示静态 x86-64 ELF；本工具环境 --help 成功。candidate.json commit 13129b152a301ff5dce9dcf14186f391b9f6e328，source SHA256 c51b871a0ee2bd5ece0f7aa5e06ebcacec6207eb5f9bfb6579e9094d096dac3e。未重新编译，未部署至实际目标。原 Artifact 到期 2027-01-14；这不是 N07.05 永久交付。

## E07 分阶段
| ID | 业务 | 通过条件 |
|---|---|---|
| E07.01 | 双端目标环境准入 | amd64 候选身份及 CLI、TUN 字符设备、网络管理器、权限/设备冲突、端口状态；预检不等于附着成功 |
| E07.02 | 独立 Persistent TAP/Bridge | 复用 L04.01 四份 networkd 冻结配方；独立 hy2-tap 用户；两端 tap0/br-test MTU1500，实验地址198.18.0.1/30、198.18.0.2/30；不得桥接管理 NIC；实测 owner/attach/权限及无载波状态 |
| E07.03 | 双端 C Adapter 首次公网控制面 | Server --tap tap0 --port 19003，Client --tap tap0 --port 19002；以 hy2-tap 非 root 运行，READY/DATA_ENABLED、peer、无特权及真实进程日志；不运行 Echo 后端 |
| E07.04 | 真实 L2 数据面 | 双端 ARP、双向 ping、基本 TCP/UDP、1514 B Ethernet Frame 完整性及必要少量异步连续帧；记录 Adapter 计数与异常 |
| E07.05 | 生命周期及恢复 | 按实际部署需求验证退出、重接入、启动时序、底层连接异常、显式恢复；必要时定向研究 HY2；自动服务管理按独立验收推进 |
| E07.06 | 收尾 | 归档 Adapter 实测证据、部署约束、未完成项，评审是否达到 P07/F01 条件 |

阶段编号为此次执行计划，不表示已通过。E07.01 当前，E07.02–06 未执行。先双端只读 inventory，核对 /dev/net/tun、networkd 状态、已有 tap0/br-test、hy2-tap 用户、端口19002/19003、HY2 server/client 进程；若缺 TUN 则先按实际 Incus 设备能力评审最小补充，不预先开启 privileged/nesting 或修改系统。随后从冻结候选交付并验证 ELF hash 与 --help，尚不创建 TAP 或改 unit。现有 HY2 Client 前台进程应保持，Echo 后端已退出但需复核端口；若异常先定位与 Adapter 的直接关系。没有吞吐指标、RTT SLA 或长期压力准入要求。

## E07.D 接续调整

E07.01已实机双端通过原42656 B候选hash、CLI及TUN设备预检；未创建TAP。用户批准跨namespace部署，[CLI v1.2](p07-adapter-cli-v1.2.md)为新候选。E07.02–06暂停至D04–07阶段验收；上表同容器拓扑为历史方案。MTU与访问隔离由部署层承担。
