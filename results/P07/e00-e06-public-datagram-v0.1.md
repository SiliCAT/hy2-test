# E00–E06.02 公网原版 HY2 部署与 Datagram 功能基线 v0.1

日期：2026-12-15（America/New_York）。状态：E00–E05 与 E06.01/E06.02/R 功能阶段 CLOSED；E06.03 未开始。本记录是用户提供的实际终端日志的脱敏转录与分析，不是自动化 CI 结果。原始日志未上传仓库；实际公网/管理地址、CA 指纹、证书文件、认证密码及私人部署目录均不入库。随机测试 Payload 本身未保留；逐包摘要见 [CSV](e06-datagram-samples-v0.1.csv)。TF 流量特征研究暂停；既有 [N07 暂停断点](../../docs/p07-n07-experiment-checkpoint.md) 不变。

## 1. 部署与功能证据

| 阶段 | 实际证据及范围 |
|---|---|
| E00/E01 | 独立公网 VPS 内非特权 Incus Debian 13.8 amd64 容器；独立 UDP/8443，内部管理网卡与公网出口分离。官方安装脚本生成服务，初始 disabled。 |
| E02/E02.R | C02 私有 Root CA + Server leaf；pki.sh v0.1 实机生成、验证、导出通过；v0.2 清空重建实机无口令、无交互通过，形成新的 CA，非旧 CA 迁移。ECDSA P-256，CA 3650d，leaf 365d，IP SAN 对应公网地址。CA 私钥留在管理端，server.crt/key 交付服务端，ca.crt 交付客户端。管理目录0700、文件0600；无口令私钥依赖存储与备份权限。 |
| E03.01 | TLS 目录 root:hysteria 0750；cert 0644；key 0640；证书身份与公钥摘要匹配；UID/GID989 实测可读不可写。 |
| E03.02 | config root:hysteria 0640；仅允许 UDP 127.0.0.1:19003，默认 reject；静态 ACL test 及真实非授权 TCP 拒绝有证据。 |
| E03.03/P | 官方 unit 启动；独立 drop-in 清空 CapabilityBoundingSet 与 AmbientCapabilities，重启后 CapInh/Prm/Eff/Bnd/Amb 均为0；NoNewPrivs=0（LXC 运行时覆盖）。正常监听及后续实际 UDP 转发通过。尚未验收开机启动与完整重建。 |
| E04 | Incus Network Forward UDP/8443 DNAT；IPv4 forwarding=1，路由经 incusbr0。宿主 INPUT 对 WAN 有末尾 drop；未改 nftables。云防火墙允许 UDP/8443，容器 tcpdump 实收20 B 标记且保留公网来源；E05/E06 验证回程。多份云防火墙合并语义仍未独立证实。 |
| E05 | 新建 Debian 13.8 amd64 Client 容器，公网走默认出口；原 P07 两实例不动。固定版本 binary、CA 指纹一致；前台 UID/GID989 执行，lazy=false、insecure=false、udpEnabled=true；服务端记录 client connected。未做错误 CA/密码反向用例。 |
| E06.01–02/R | 原版 UDP Forwarding loopback 19002 → 公网 QUIC → loopback 19003 Echo，实际双向 byte-for-byte 成功；见下。 |

部署文件职责：install.sh 实例化/配置/权限 drop-in，pki/pki.sh 管理 CA 与叶证书，pki.import 交付服务端两文件，ports.forward 管理 DNAT；这些属于私人部署目录，不在本次提交。pki.import 两文件顺序推送非原子；完整重建及开机启动未实测。服务端配置不放宽 ACL。Client 首次连接伴随 api.hy2.io:443 TCP 请求被拒绝（此前源码分析归因为版本检查）；本轮连接仍成功，无须放开 ACL。后续可单独评审实验固定版本的更新检查开关，不在此轮修改。

## 2. 固定二进制与配置基线

两端实测相同 SHA256：`fc25edff9948708cb00a4ff01f3bccde677660aca050133bb1ad46c6860362d2`。版本 v2.14.0；BuildDate 2026-11-15T01:05:56Z；release；go1.26.11 linux/amd64；Commit c2b181e0b0e72b077e4b0b7297735af14d1f9929；quic-go v0.65.1-0.20261109005002-2895f039137a。以实际版本输出为证据，并非重新下载验证供应链。Client 本地监听 127.0.0.1:19002，remote 127.0.0.1:19003，timeout 60s；Server 默认 QUIC 参数。未引入 Adapter、TAP、SOCKS、反向代理或修改上游源码。

服务端资源快照（KiB；不同采样时机，不作因果比较）：

| 项 | 原官方 unit | 清零 capability 后（约5s） |
|---|---:|---:|
| VmSize | 1284564 | 1285140 |
| VmRSS / VmHWM | 28336 | 28844 |
| RssAnon | 9672 | 10308 |
| RssFile | 18664 | 18536 |
| RssShmem / VmSwap | 0 / 0 | 0 / 0 |
| Threads | 10 | 10 |
| MemoryCurrent (B) | 12840960 | 10964992 |
| MemoryPeak (B) | 13086720 | 11444224 |
| CPUUsageNSec | 481437000 | 267056000 |

cgroup 内存与进程 RSS 统计不同；CPU 为累计时间。无稳定空闲或负载资源结论。

## 3. 方法与逐组实测

Python UDP Echo 仅监听服务端 loopback 19003。Client 单一 AF_INET/SOCK_DGRAM socket 连接本地19002，逐包 os.urandom(N)、send、recv，比较原始字节，monotonic 测 RTT；E06.01 timeout=5s，后两轮=3s，Echo 起始120s、后两轮收到首包后30s。每轮独立测试 socket，组内不重建、不重启 HY2。服务器后端来源端口在各轮内分别稳定为44084、34567、54764（轮间变化）。样本摘要来自双方日志相同的 SHA256；无原始 payload 或 pcap，不能独立重算 payload 哈希。

| 实验 | 尝试 | 成功往返 | 超时且后端未见 | 成功单向 Payload B |
|---|---:|---:|---:|---:|
| E06.01 | 5 | 5 | 0 | 3310 |
| E06.02 | 36 | 33 | 3 | 40437 |
| E06.02.R | 24 | 18 | 6 | 56331 |
| 合计 | 65 | 56 | 9 | 100078 |

成功样本往返 Payload 200156 B，不含失败尝试与协议开销。56份成功样本长度与内容一致。超限样本不能计入正常尺寸丢包率，也不能将56/65当作链路可靠性估计。

| 实验 | Payload B | 成功/尝试 | min RTT ms | mean RTT ms | max RTT ms |
|---|---:|---:|---:|---:|---:|
| E06.01 | 20 | 1/1 | 120.825 | 120.825 | 120.825 |
| E06.01 | 64 | 1/1 | 108.228 | 108.228 | 108.228 |
| E06.01 | 512 | 1/1 | 108.666 | 108.666 | 108.666 |
| E06.01 | 1200 | 1/1 | 108.578 | 108.578 | 108.578 |
| E06.01 | 1514 | 1/1 | 106.950 | 106.950 | 106.950 |
| E06.02 | 14 | 3/3 | 106.116 | 107.036 | 108.152 |
| E06.02 | 64 | 3/3 | 106.743 | 107.306 | 108.020 |
| E06.02 | 1200 | 3/3 | 107.640 | 109.483 | 112.608 |
| E06.02 | 1280 | 3/3 | 106.376 | 106.823 | 107.193 |
| E06.02 | 1350 | 3/3 | 106.620 | 106.937 | 107.323 |
| E06.02 | 1472 | 3/3 | 106.230 | 106.761 | 107.093 |
| E06.02 | 1500 | 3/3 | 105.293 | 107.322 | 109.242 |
| E06.02 | 1514 | 3/3 | 106.048 | 106.654 | 107.091 |
| E06.02 | 1515 | 3/3 | 106.165 | 108.101 | 111.282 |
| E06.02 | 1522 | 3/3 | 105.851 | 106.564 | 107.033 |
| E06.02 | 2048 | 3/3 | 105.147 | 105.598 | 106.108 |
| E06.02 | 4096 | 0/3 | — | — | — |
| E06.02.R | 2048 | 3/3 | 107.077 | 108.997 | 111.966 |
| E06.02.R | 3072 | 3/3 | 144.023 | 184.657 | 207.369 |
| E06.02.R | 4000 | 3/3 | 107.846 | 109.601 | 111.403 |
| E06.02.R | 4071 | 3/3 | 106.223 | 131.767 | 170.998 |
| E06.02.R | 4072 | 3/3 | 107.284 | 138.693 | 169.140 |
| E06.02.R | 4073 | 0/3 | — | — | — |
| E06.02.R | 4096 | 0/3 | — | — | — |
| E06.02.R | 1514 | 3/3 | 105.473 | 106.261 | 107.307 |

E06.01 首包120.825ms，高于后续均值约108.106ms；不能归因为初始化。E06.02/R 按长度顺序执行且每组仅3次，3072、4071、4072 B 出现较大 RTT 波动，不支持因果结论。1514 B 各轮总计7/7，精确边界轮超限连续6次超时后，1514 B 3/3且后端源端口不变。说明该次超限未破坏后续正常转发，不代表所有异常均可恢复。

## 4. 固定源码与4072/4073 B边界

以下为前序讨论对上游固定 commit 的源码分析记录。归档时尝试通过 GitHub 连接重新读取该 commit 的上游文件未成功，因此不将本次归档表述为独立源码回读验证；实测 4072/4073 B 边界仍为直接证据：

- [protocol/proxy.go](https://github.com/apernet/hysteria/blob/c2b181e0b0e72b077e4b0b7297735af14d1f9929/core/internal/protocol/proxy.go)：MaxUDPSize=4096，MaxDatagramFrameSize=1200；UDPMessage 头为4+2+1+1+varint(len(addr))+len(addr)，Serialize 检查总长，空间不足返回 -1。
- [client/udp.go](https://github.com/apernet/hysteria/blob/c2b181e0b0e72b077e4b0b7297735af14d1f9929/core/client/udp.go)：NewUDP 为 SendBuf 分配 MaxUDPSize；Send 先尝试未分片消息，仅遇 DatagramTooLargeError 才按返回上限分片。
- [client/client.go](https://github.com/apernet/hysteria/blob/c2b181e0b0e72b077e4b0b7297735af14d1f9929/core/client/client.go)：udpIOImpl.SendMessage 序列化失败返回 nil，不调用 QUIC SendDatagram。
- [server/udp.go](https://github.com/apernet/hysteria/blob/c2b181e0b0e72b077e4b0b7297735af14d1f9929/core/server/udp.go)：receiveLoop 也分配 MaxUDPSize 的 UDP 读取及消息缓冲；本轮不单独断言所有反向超长输入的语义。

本实验地址字符串 127.0.0.1:19003 长15 B，QUIC varint 长1 B，消息头24 B。发送端完整消息必须满足 Payload + 8 + V(A) + A <= 4096。对本地址上限4072 B，4073 B 超出1 B。这里是 v2.14.0 当前实现的客户端序列化限制，不是 QUIC 协议或路径 MTU 的普遍上限；不同地址长度可改变边界。实测4072 B 3/3，4073/4096 B各0/3且后端无相应消息，和源码的静默丢弃路径一致。未在运行进程内插桩或采集 QUIC 分片/外层 IP 分片，不能据此声称已观察到每个内部执行分支。超限不应视为成功发送确认；应用需自行约束长度。

## 5. 结论与恢复点

原版 HY2 在该公网路径上具有普通 Ethernet Frame（1514 B，不含 FCS）尺度的双向透明承载功能，零 Capability Server 的当前配置可实际转发。保持冻结 C Adapter 14–1514 B、TAP MTU1500，不扩大帧范围，不修改 HY2，不将本轮结果视为公网 TAP 验收。长度余量不等于路径 MTU 余量。

E06.03.A 下一步提案：1514 B，10/50/100 pps，各约20s，分别200/1000/2000个 Datagram，允许多个在途；记录序号/完整性/往返丢失、乱序、重复、RTT分位数和两端资源。尚未编写或执行 runner；这是必要连续功能研究的低速探索，完整饱和、长期压力和性能优化依然遵循 research-plan 的独立后续项目边界，不新增性能准入门槛。E06.04 会话生命周期、E06.05 异常恢复、E07 公网 Adapter/TAP 集成待实施。无证据证明已完成 P07/F01 或 N07 ARM64目标验收。TF 仍暂停。

2026-12-15 后续范围校准：本报告 E06.03.A 提案不再独立实施，现直接进入 [E07](../../docs/p07-e07-public-adapter.md)。历史数据和结论保留；HY2 专项仅由 Adapter 直接需求触发。
