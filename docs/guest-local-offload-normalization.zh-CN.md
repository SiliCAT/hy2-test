# 容器自主 Offload 规范化：基于 Linux Bridge 与 veth 的二层帧规范化边界

> Guest-local Offload Normalization · P07/O02 阶段性技术成果  
> 版本：1.0 · 2026-12-16  
> 状态：隔离实验室专项验收通过；真实 Incus 部署准入待完成。

## 1. 摘要

本文研究如何让容器中的 AF_PACKET 二层应用自主获得可序列化、具有完整校验和且符合链路 MTU 的 Ethernet Frame，而无需在宿主机管理 Incus 外侧 veth 的 Offload。核心方法是在容器内增加普通 Linux bridge 和一对 veth，将软件分段及校验和补全安排在容器拥有配置权的发送边界。该方案不修改冻结的 V05 Adapter，不引入 XDP、BPF 或新的用户态分段器。双端映射用户命名空间实验、声明式配置及 AccECN 专项均已通过。此处的解耦特指 Offload 管理职责，不意味着脱离宿主内核、普通网络接线或容器安全策略。

## 2. 问题背景：为什么虚拟网卡收到的不是线缆上的帧

Linux 网络栈以 skb 表示数据包。为减少逐包处理成本，发送方可以保留 CHECKSUM_PARTIAL 状态，将传输层校验和补全推迟到后续发送路径；GSO/TSO 则允许一个 skb 表示多个待分段的报文。GRO 在接收侧可能合并报文。物理 NIC 或软件发送路径通常负责完成相应工作，但 veth 是内核内部传递机制，并不天然形成物理线缆的序列化边界。

AF_PACKET 读取的是所在接口的内核包视图，而不是保证已经完成所有 Offload 的物理线缆字节流。普通 Ethernet 隧道如果直接将该视图封装为 UDP payload，可能丢失 skb 中没有随帧字节传输的元数据。V05 的严格校验及截断保护因此会拒绝不满足边界约束的输入。这是接入层契约问题，不应通过关闭产品校验或增大读取缓冲区来掩盖。

| 机制 | 含义 | 对二层隧道的影响 |
|---|---|---|
| TX checksum | 延迟完成校验和 | 字节流可能尚不可直接发送 |
| TSO/GSO | 延迟 TCP 或通用分段 | skb 可能大于 MTU |
| GRO | 接收侧合并 | 需要关注 Adapter 前是否重新聚合 |
| IPv4 fragmentation | IP 协议本身的分片 | 已合法存在的分片应保持原样，不应混同 GSO |

注意：软件分段不是 IP 分片重组；规范化不是 NAT、路由或重写所有帧。对已经合法的原始 Ethernet Frame，目标是保持字节一致。

## 3. 设计演进与关键反例

最初的 O02 方案是在宿主机外侧 veth 上限制发送 Offload。这可以将规范化提前到容器入口，但引入宿主接口命名、配置安装及生命周期协调等依赖。新方案将同类发送边界迁入容器。

仅在原有接收接口上关闭本地 TX/RX checksum、TSO、GSO、GRO，并不能保证已经从对端送来的 skb 被重新规范化。R5 的 direct-guest-all 负例证实这一点。仅增加内部 bridge/veth 而保留默认 features 也不足够（local-default）。两者都只有 8/16 应用通过。决定性因素是让待处理 skb 真正经过一个不接受相应 Offload 的本地 TX 边界，而非简单地关闭更多开关。

## 4. 最终架构

```text
宿主机 bridge
    |
外部 veth（默认 Offload，不固定 host_name）
    |
---- 容器权限边界 -----------------------------
    |
 homenet0
    |
 brnorm (Linux bridge)
    |
 normtx0  [TX checksum / TSO / GSO off]
    |     内核软件规范化发生于发送路径
 l2uplink0 (veth peer)
    |
 AF_PACKET / V05 Adapter
    |
 UDP socket —— hy2udp0（独立传输接口）
```

homenet0 与 normtx0 是 brnorm 的端口；l2uplink0 是 normtx0 的 peer，不再加入同一 bridge。Adapter 在 l2uplink0 接收规范化后的帧，反向注入则经 peer 和 bridge 返回原网络。不能把 pair 两端同时接入同一 bridge，否则可能形成环路。UDP 传输网络不参与这个规范化桥。

内核发送路径（以 validate_xmit_skb 为关键环节）依据目标 netdev 有效 features 判断是否需要软件 GSO 分段、校验和补全。具体调用分支随内核及 skb 类型而异；这里是机制解释，不是本次实验逐函数 tracing 的结果。规范化是否成立最终以真实输入、输出及应用验收为准。

双端部署时，每个容器拥有自己的边界，不依赖另一端替自己修复 Offload。普通 bridge 转发也避免将 MACVLAN 路径中的分片重组行为引入本方案。

## 5. 职责与权限

| 层级 | 职责 |
|---|---|
| 宿主机/Incus | 提供普通 bridged NIC、网络命名空间及正常网络接线 |
| 容器网络配置 | 创建 bridge/veth、设置 MTU、端口成员关系 |
| 容器 Offload 配置 | 管理 normtx0 有效发送 features，检查接收边界 |
| 启动 gate | 验证配置真实生效；不合格禁止 Adapter 启动 |
| Adapter | 保持严格帧契约、封装与反向注入；不承担软件 GSO 实现 |

映射 UID/GID 实验中容器 root 映射为外部 100000 起始、65536 个 ID；进入父 netns 被拒绝。创建内部设备及应用规则在 guest 权限范围内完成。实验 harness 的外层 root 负责 fixture 接线、私有挂载和测量，不应被误认为生产容器需要这些外层权限。网络初始化需要 guest 内相应 CAP_NET_ADMIN；Adapter 按冻结 wrapper 使用 CAP_NET_RAW 启动后降权。实际 Incus 默认 AppArmor、能力集及 sysfs 可访问性仍需验证。

## 6. 声明式配置及启动契约

建议拓扑由 cloud-init/Netplan 生成 networkd 配置；Offload 策略使用独立 native systemd .link。实测 Ubuntu 24.04 Netplan 不接受 virtual-ethernets 下的 transmit-checksum-offload 键。

```ini
# /etc/systemd/network/01-hy2-normtx.link
[Match]
OriginalName=normtx0

[Link]
TransmitChecksumOffload=no
TCPSegmentationOffload=no
TCP6SegmentationOffload=no
GenericSegmentationOffload=no
```

以上为已验证的核心 TX 策略。不要把 .link 文件存在视为已经应用。容器无自动 udev 事件时，应显式在 guest 内应用 net_setup_link 或以本地 ethtool 实现等效策略。诊断可使用 ip -d link show、bridge link show、ethtool -k normtx0、ethtool -k l2uplink0；这些命令只读，不能替代流量验收。

建议启动顺序：创建拓扑 → 确认接口、peer、bridge membership、MTU → 应用本地策略 → 检查有效 features → 启动 Adapter。对重新创建接口的情况必须重新执行 gate；仅设置 After=network.target 不足以保证这些条件。根据实际组播需求评估 MulticastSnooping=no；根据接收边界实测评估 GRO，不应无依据地扩大 Offload 禁用范围。

预计部署目录为 cloud-init/network-config.yaml、cloud-init/user-data.yaml、etc/systemd/network/01-hy2-normtx.link、etc/systemd/system/hy2-normalizer.service、etc/systemd/system/hy2-adapter-server.service、install.sh 及原二进制。此目录与 gate 是后续部署设计，不是已交付的生产配方。

## 7. 验收方法与判定逻辑

实验不是只观察 ethtool feature bit 或 ping。每轮要求实际激发 Offload 输入，在规范化前后分别观测超长 skb 和 pending checksum；通过应用 payload、帧长度、校验和、relay/destination 帧多重集合、原始帧 SHA256、无 echo/重复、FDB 等检查建立完整证据链。负例必须真实出现 Adapter 拒绝，才能证明实验具有辨别能力。双端正例还要求两端外部 veth features 前后一致。

每轮标准应用矩阵为 IPv4/IPv6 × 双方向 × UDP-MTU、UDP_SEGMENT、ICMP-MTU、TCP-32KiB，共 16 项。原始帧 20 项、IPv4 单播/组播分片帧 8 项独立验收。MTU 为 1500；IPv4/IPv6 UDP payload 分别为 1472/1452 字节。超长和 partial 计数可能重叠，不可相加当作独立掉包数。

## 8. 实测证据与原始阶段记录

以下保留原始阶段报告的完整数据和证据索引，避免技术总结脱离可复核底本。


### 冻结与范围

V05 adapter.c SHA256 `95ffb8b11a72adc5485084692e7b92e5669c04da2a23369e87b45962bf345c3f`；
amd64 SHA256 `34941812ff433cd832c3bd98a14e391b97b03beb6c32c30fb017517bb48189ef`。
仓库 SiliCAT/hy2-test，分支 test/p07-af-packet。未修改产品源码、旧工作流或真实生产机。
GitHub-hosted Ubuntu 24.04 amd64 原生内核 7.0.0-1020-azure，完全隔离的外层 net/mount namespace，
端点、Adapter 各自 namespace；从 GitHub 读取实际工作流日志。以 prior O01/O02/O03 R4 规范为基准，
20 原始帧，8 IPv4 单播/组播分片帧，16 IPv4/v6 TCP/UDP/ICMP/UDP_SEGMENT 应用用例。
不宣称涵盖 V05 明确拒绝的 VLAN、所有保留组播控制帧、实际 Incus AppArmor/cgroup/
cloud-init/启动以及 Hysteria2 真实隧道或其它架构内核。

### 架构

```
Incus 外层 bridge -- veth (默认 offload, 无 host_name 要求) -- homenet0
|                   容器内部开始
+-- brnorm -- normtx0 (TX checksum/TSO/GSO off) -- l2uplink0 -- AF_PACKET V05
```

普通 bridge + 内部 veth pair：借内核发送路径 validate_xmit_skb 软件规范化，
并保留原始 IPv4 fragments（无 MACVLAN reassembly）。配置权在容器自己的 netns。
宿主提供普通 bridged NIC，既不要求稳定 host_name，也不在宿主安装 .link 或 ethtool hook。
传输 UDP 接口独立，不执行 Offload 配置。内部虚拟设备命名可由容器管理。

### 实际工作流

| 轮次 | Actions | 说明 |
|---|---|---|
| R1 | [49920536881](https://github.com/SiliCAT/hy2-test/actions/runs/49920536881) | 监视器额外 promisc 触发冻结断言；runner root subid 无预配置；Netplan 虚拟 veth 不认 offload 键 |
| R2 | [49920837238](https://github.com/SiliCAT/hy2-test/actions/runs/49920837238) | 修复监视器/映射；Netplan 拓扑与 native .link 分离；5/6 data-plane jobs 成功，networkd 无日志等待 |
| R3 | [49921343854](https://github.com/SiliCAT/hy2-test/actions/runs/49921343854) | 5/6 重现；networkd 创建 netdev 后等待 udev 初始化 |
| R4 | [49921768301](https://github.com/SiliCAT/hy2-test/actions/runs/49921768301) | 用 private /run 容器标识触发 networkd 的容器路径 |
| R5 | [49922126580](https://github.com/SiliCAT/hy2-test/actions/runs/49922126580) | 双端映射 guest 新增 IPv4/v6 AccECN 激发验证 |

### R2 的核心实测（R3/R4 复现）

| Profile | 应用通过/总 | 原始帧 | IPv4 分片 | ingress oversized/partial | normalized oversized/partial | 外部 DUT features |
|---|---:|---:|---:|---|---|---|
| direct-guest-all | 8/16 | 20/20 | 8/8 | 2/8 | 2/8 | unchanged |
| local-default | 8/16 | 20/20 | 8/8 | 2/8 | 2/8 | unchanged |
| local-tx | 16/16 | 20/20 | 8/8 | 12/67 | 0/0 | unchanged |
| local-declarative 两轮 | 32/32 | 40/40 | 16/16 | 12/68,12/66 | 0/0 两轮 | unchanged |
| local-duplex 两轮 | 32/32 | 40/40 | 16/16 | 左 12/68，右 12/65（各轮） | 两侧 0/0 | 双侧 unchanged |

正向 profile 参考端没有异常掉帧；双端 profile 两端 source TX/GSO/TSO 保持 on，
两端被测 outer veth 全 feature 字典前后完全一致，双端没有依赖 reference 侧规范化。
两组负例均为 6 checksum drops + 2 truncated drops，workflow 成功代表观察到真实负例。
所有原始帧及分片基线均 bit exact，无 echo/重复，内外 bridge FDB 验证。超长与 partial
计数可能重叠；不是攻击或异常重传统计。正向应用包通过是端到端验证；局部监视器
证明是真实软件规范化，而不是输入刚好已完成 checksum 或恰好无 GSO。

映射 guest UID/GID 0 -> 100000, count 65536，parent netns 进入被拒绝。
guest 权限范围内执行建 bridge/veth、调整 MTU、实际 udev net_setup_link；
测试 harness 父级 root 只负责初始 fixture 外层 NIC/UDP 接线、私有 sysfs/runtime mount
和测量。Adapter 仍由冻结测试 wrapper 以非 root、启动 CAP_NET_RAW 后降权运行，
未声称已在实际 Incus 容器内启动 systemd 服务。全套配置进真实容器时尚需
检验默认安全策略、sysfs 可读性、生命周期重启及自动化服务时序。

### R5 终验及 AccECN 专项

R5 commit `888b347c66328e2faa6b45d44178792e8ff4a07a`，Actions run [49922126580](https://github.com/SiliCAT/hy2-test/actions/runs/49922126580)：6/6 jobs success。
9 个完整 fixture cycle，验证 180/180 原始帧和 72/72 IPv4 fragments，标准应用 128/144
（两组负对照各 8 个预期不通过）。正向均为 16/16 每轮；DUT 外层 veth 全 feature
字典前后一致，父级 netns/link/route 保持一致。

| Profile | R5 应用通过/总 | ingress oversized/partial | post oversized/partial |
|---|---:|---|---|
| direct-guest-all | 8/16 | 2/8 | 2/8 |
| local-default | 8/16 | 2/8 | 2/8 |
| local-tx | 16/16 | 12/67 | 0/0 |
| local-declarative（两轮） | 32/32 | 12/68、12/67 | 0/0 两轮 |
| local-duplex（两轮） | 32/32 | 左 12/68 各轮、右 12/65、12/66 | 双侧 0/0 两轮 |
| networkd（两轮） | 32/32 | 12/67 两轮 | 0/0 两轮 |

#### AccECN

两端 normtx0 的 `tx-tcp-accecn-segmentation: on` 残余仍实测存在。
R5 在双端 mapped guest 拓扑中对两侧端点设置 tcp_ecn=3、tcp_ecn_option=3，
真实 TCP SYN AE/CWR/ECE 请求，IPv4 与 IPv6 两种连接均实际发送 AccECN Option
(kind 172/174)，双向各传输 32KiB payload，每轮、每 family 均验证 received
bytes、TCP checksum、frame length 与 relay/destination multiset。
两轮 4 个连接全部通过，8 个 32KiB 应用 payload 完全一致。

| 轮次 | 左 pre oversized/partial | 左 post | 右 pre oversized/partial | 右 post |
|---|---|---|---|---|
| 1 | 10/64 | 0/0 | 10/60 | 0/0 |
| 2 | 10/64 | 0/0 | 10/59 | 0/0 |

不是仅检查 feature bit 或仅设置 sysctl：抓包中真实出现 AccECN option，
且 pre 捕获实际超长/partial skb。标准应用和 fragments 仍合格。
参考 Linux ip-sysctl TCP ECN 配置及 RFC 9768；不能泛化为所有未来 kernel feature 兼容性保证。

#### networkd 实际生命周期

R4/R5 均完整通过两轮。Ubuntu 24.04 Netplan 拒绝 virtual-ethernets 中的
transmit-checksum-offload，因此将拓扑与 .link 分开。真实 netplan generate 产出
bridge 和 veth .netdev 及 .network；实际独立 networkd 在私有 mount/PID/net namespace、
独立 D-Bus 下创建并启用 brnorm、normtx0、l2uplink0。fixture 提供标准 private
/run/systemd/container=lxc，令 networkd 识别为 container（避免等待宿主 udev）。
明确调用 guest net_setup_link builtin 应用 native .link；
并未依赖实际 Incus 自动 udev 事件，也没有声称 .link 在没有 udev 的容器里自动应用。
networkd 过程通过的 job 是 root-owned lab netns；另两组从映射 userns 内实际
建立拓扑及应用 .link，二者互补而非一次完整 Incus 容器启动验收。

### 后续部署设计（尚未生产实施）

容器原有 homenet0 保持名称、连接及默认 offload，hy2udp0 不变。
部署文件预计为：
* guest /etc/netplan/60-hy2-normalizer.yaml：brnorm + normtx0/l2uplink0 + homenet0 slave，互连 MTU 一致；
* guest /etc/systemd/network/01-hy2-normtx.link：规范化 TX，必要时为 l2uplink0 关闭 GRO；
* guest /etc/systemd/network/10-netplan-brnorm.netdev.d/10-snooping.conf：MulticastSnooping=no；
* guest systemd 启动前本地 gate：确认内部 pair/bridge membership/MTU/有效 feature，
  容器无自动 udev 时显式本地应用规则或本地 ethtool -K；失败禁止启动 Adapter；
* 原 V05 服务 --interface l2uplink0，保留运行期 CAP_NET_RAW 启动后降权。
  仅明确 guest root 的 CAP_NET_ADMIN 等普通网络配置权限，不要求增加宿主特权、
  security.privileged 或 host namespace 权限；实机 Incus 默认安全策略需验证。

不在 Incus host 创建额外 bridge、修改宿主物理网卡/原生 NIC offload、
绑定 host_name 或安装宿主配置脚本。额外内部 bridge/veth 增加数据路径一跳，
性能/CPU 延迟、真实 MTU1350、完整 ARP/NDP/DHCP、保留 L2 group 控制帧仍待专门验证，
原 V05 VLAN 拒绝策略不变。当前测试均使用 MTU1500。
此方案实际 Incus 端到端准入需用真实 l2home 实例独立验证，
不能将隔离用户命名空间实验结论当作已部署生产。

### 证据索引

机器可读摘要 `o02-guest-normalization-r5-evidence.json`。六个完整 Artifact 已确认存在且未过期。
Artifact SHA256 来自 GitHub API，不是本地重新计算。每个内部含 DIGESTS.sha256、
冻结二进制、完整 build/runtime/setup 日志。所有 workflow job 成功并非所有配置可实际使用：
两个真实负例是实验通过。

| Artifact | ID | GitHub SHA256 |
|---|---|---|
| p07-O02-local-default-49922126580-1 | [17056456037](https://github.com/SiliCAT/hy2-test/actions/runs/49922126580/artifacts/17056456037) | `sha256:f920b3ae6267f296a6c64709d95865e34414cb7280af027cf5d425e38223e115` |
| p07-O02-networkd-49922126580-1 | [17055816747](https://github.com/SiliCAT/hy2-test/actions/runs/49922126580/artifacts/17055816747) | `sha256:27121216ce054957b68cd56c1047ddc2873762e2498dc62bceeb176d098f03a3` |
| p07-O02-direct-guest-all-49922126580-1 | [17055769094](https://github.com/SiliCAT/hy2-test/actions/runs/49922126580/artifacts/17055769094) | `sha256:a2f33dbc4cf441b795aaa88cc6f4c9864d20c9d529de83a120828d17b016383e` |
| p07-O02-local-declarative-49922126580-1 | [17055358998](https://github.com/SiliCAT/hy2-test/actions/runs/49922126580/artifacts/17055358998) | `sha256:790771e5b89e9308110ccc0f1bf8a3d9e5b317065ef800c0995619cdb00d7edf` |
| p07-O02-local-duplex-49922126580-1 | [17055319107](https://github.com/SiliCAT/hy2-test/actions/runs/49922126580/artifacts/17055319107) | `sha256:37047fa8a0fe43acb3276241cdbf28e6bfef617611a4693b074a3c81213432d0` |
| p07-O02-local-tx-49922126580-1 | [17055039487](https://github.com/SiliCAT/hy2-test/actions/runs/49922126580/artifacts/17055039487) | `sha256:d37166579b8faf6fc36ab64b9b4a333e0cf092f9771e862162cc95ca988665ea` |


## 9. 阶段结论及生产准入

本阶段可正式确认：在已测 Linux 内核及隔离拓扑中，容器自有 TX 边界足以取代宿主外部 veth 的 Offload 管理；合法原始帧和 IPv4 分片未被破坏；双端自主规范化成立。残余 AccECN feature 为 on 并不自动意味着失败，必须结合实际数据路径验证，不能据此保证未来所有 feature 兼容。

尚未确认的内容应在实际 l2home 实例中独立验收：

| 准入项 | 判据 |
|---|---|
| 默认非特权 Incus | 无新增宿主 Offload hook、固定 host_name 或 privileged 要求 |
| 冷启动及重启 | 拓扑与策略自动恢复；失败时 gate 阻止 Adapter 启动 |
| MTU 1350 | 两端实际边界无超长/partial；IPv4/IPv6 应用通过 |
| 二层业务 | ARP、NDP、DHCP、广播及组播；明确保留控制帧和 VLAN 策略 |
| 真实 Hysteria2 | 双向业务、断线恢复、长期稳定性 |
| 性能 | 与原宿主规范化方案对照测吞吐、pps、CPU、延迟及丢包 |
| 兼容性 | 目标宿主内核、架构、Incus 安全策略及发行版版本矩阵 |

本方案增加一次容器内部 bridge/veth 转发，其资源代价尚无实测量化结果。不能宣称零开销，也不能将实验室通过等同于生产上线。后续若发现不兼容，应首先定位本地发送边界及有效 features，而不是默认回退到宿主全局禁用 Offload。

## 10. 参考与复核入口

- [专项实验计划](p07-o02-guest-plan.md)
- [原始阶段报告](../results/P07/o02-guest-normalization-v0.1.md)
- [机器可读 R5 证据](../results/P07/o02-guest-normalization-r5-evidence.json)
- [Linux segmentation offloads](https://docs.kernel.org/networking/segmentation-offloads.html)
- [Linux checksum offloads](https://docs.kernel.org/networking/checksum-offloads.html)
- [systemd.link](https://www.freedesktop.org/software/systemd/man/latest/systemd.link.html)
- [RFC 9768：Accurate ECN](https://www.rfc-editor.org/rfc/rfc9768.html)

本文为阶段性设计及实测成果的技术归档，不改变 V05 源码、实验工作流或生产部署。
