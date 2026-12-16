# HY2 Adapter · veth / AF_PACKET 后端设计案 v0.1

2026-12-16 · V00 设计基线，尚未实施

仓库归档说明：源《HY2-Adapter-AF_PACKET-design-v0.1》保留于私人设计档案。本版将部署示例替换为 RFC 5737 文档地址和通用 remote 名称，省略私人现网拓扑细节，技术设计与约束保持一致。

## 1. 目标与范围

在现有外置 C Adapter 中增加基于 Linux AF_PACKET / SOCK_RAW 的以太网帧接入方式，使 Incus 容器直接使用 bridged NIC（veth），取消该模式中的容器内 TAP 和 Bridge。保留现有 TAP 后端及 CLI，允许两端独立选择后端。

本案以 `SiliCAT/hy2-test` 的 `test/p07-external-tap` 归档提交 `77be229bbeae0c8f9c5abcf6582852e6d4c1e240` 为源码设计基线。已读取其中 `prototypes/external-tap/native/adapter.c`。E07.D06 的双 LP64 CI 及既有单通道实机成果保持原验收范围。V00 已复核原实验分支 HEAD 仍为该归档提交，并由此派生 test/p07-af-packet。

veth 后端的首要预期收益是 Incus 部署结构收敛，性能收益尚属假设。第一版继续使用小型单进程 C 程序，不增加运行库依赖，不修改 Hysteria 2、QUIC 或现有 UDP 协议。暂不引入 PACKET_MMAP、AF_XDP、线程池、VLAN Trunk、多客户端交换、自动 MTU 协商、额外认证及广播风暴治理。后续是否开展这些工作，取决于独立实验结果。

V00–V07 为本轮实施序列。CLI v1.3 为候选命名，日志扩展和具体实验判据在相应阶段验证与细化。协议版本仍为 v1.0。V00 只建立实验分支并归档设计、计划及基线，不修改 Adapter 源码、部署文件、冻结二进制或运行实例。

## 2. 网络拓扑与边界

```mermaid
flowchart TD
    subgraph HOST["VPS 宿主"]
        A["l2home · Linux Bridge · 1500"]
        B["宿主端 veth · 1500"]
        G["hy2br0 · 1600"]
        H["server:hysteria2 · hy2udp0"]
        A <--> B
        G <--> H
    end
    subgraph CT["server:l2home · Adapter 容器"]
        C["l2uplink0 · veth · 1500"]
        D["AF_PACKET / SOCK_RAW"]
        E["HY2 Adapter"]
        F["hy2udp0 · 1600"]
        C <--> D
        D <--> E
        E <--> F
    end
    B <--> C
    F <--> G
```

| 接口或对象 | 职责 | MTU | IPv4 |
|---|---|---:|---|
| server:l2home（Incus Network） | VPS 业务二层接入 | 1500 | 无地址、无 Incus DHCP/NAT |
| 宿主 veth peer | 宿主桥端口 | 1500 | 无 |
| server:l2home/l2uplink0 | Adapter 直接接入业务帧 | 1500 | 无 |
| server:l2home/hy2udp0 | 本机 UDP 互联 | 1600 | 198.51.100.12/24（文档示例） |
| server:hy2br0 | HY2 与 Adapter 的专用内部网络 | 1600 | 专用网络配置 |
| server:hysteria2/hy2udp0 | UDP 转发的出口 | 1600 | 198.51.100.10/24（文档示例） |

客户侧同理。树莓派上的业务端 veth 可在未来接入 MTU1500 的家庭网桥，初始实验使用隔离网桥，不直接接入生产 LAN。示例客户端 Adapter 地址为 192.0.2.12/24，HY2 Client 地址为 192.0.2.10/24。所有示例地址仅用于文档和隔离实验，需要按实际环境规划。若与原实验共存，应分别核对 UDP 监听端点、远端目的地址、ACL 和独立 L2 网络。禁止将新 l2home 直接桥入既有 MTU1350 VXLAN 路径。现有网络间的二层连接需要纳入全局环路审查。

veth 成对工作，容器端的 TX 成为宿主端的 RX，反之亦然。

| 方向 | 路径 |
|---|---|
| 本地 L2 → 隧道 | 宿主 bridge → 宿主 veth TX → 容器 veth RX → AF_PACKET recvmsg → UDP sendto |
| 隧道 → 本地 L2 | UDP recvfrom → AF_PACKET sendto → 容器 veth TX → 宿主 veth RX → 宿主 bridge |

宿主 Linux Bridge 负责 MAC 学习及交换。Adapter 不维护 FDB、不重写 MAC、不做 IP 转发、不参与 STP、不管理 DHCP。单一 Adapter 通道提供一个二层端口。AF_PACKET 接收到的是已被内核送入容器端口的帧，不能截获宿主 Bridge 原本没有转发给该端口的帧。

## 3. 接口、CLI 与代码结构

### 3.1 建议 CLI

沿用原 `--tap NAME`，增加 `--interface NAME`（第一版仅接受 veth 类型）。采用互斥参数，默认行为保持现行规则，不自动猜测设备类型或切换后端。保留旧 loopback 简写和显式 IPv4 端点两种形式。

```bash
# 同容器 loopback 形式
hy2-adapter server --interface l2uplink0 --port 19003
hy2-adapter client --interface l2uplink0 --port 19002

# 跨容器形式（文档示例地址）
hy2-adapter server --interface l2uplink0 \
    --bind 198.51.100.12:19003 \
    --allow-source 198.51.100.10

hy2-adapter client --interface l2uplink0 \
    --bind 192.0.2.12:0 \
    --peer 192.0.2.10:19002
```

原 `--tap tap0` 的两种形式全部保持兼容。只允许一个 L2 接口，重复出现、同时给出两种参数、空名称、错误类型、缺少端点、混用两种 UDP 参数形式，均应拒绝。CLI 语法错误返回2，设备或运行期失败返回1，正常 SIGTERM/SIGINT 退出返回0。

### 3.2 现行源码与最小改动点

| 当前符号 | 建议处理 |
|---|---|
| struct options / parse_args / usage | 增加后端类型和接口名称，保持地址解析及参数约束 |
| attach_tap | 原行为保留 |
| bind_udp / same_peer | 保留 |
| forward | UDP 发送语义保留；局部 L2 收发提取成接口 |
| run | 以 l2.fd 参加现有 poll，数据交给选定后端 |
| ready / summary | TAP 模式原有 schema 保留；veth 附加独立诊断 |

建议先在现有 adapter.c 内完成轻量抽象和 AF_PACKET 后端，保持当前单源文件编译方式。若审核后确实需要拆分，再增加独立源文件。此次不直接改动源码。

抽象只需覆盖 open、recv、send、close 和 veth 独有的状态检查、统计。recv 区分收到一个帧、已明确丢弃一个帧、EAGAIN、系统错误四种结果。send 区分本地提交成功、暂时拥塞丢弃和致命错误。backend 内部保存 fd、ifindex、MTU、接口名称及诊断状态。现行 TAP 读写行为及错误处理在这一轮保持不变。无需创建通用插件框架。

### 3.3 UDP 协议冻结

| 项目 | 保持值 |
|---|---|
| 数据 | 一个 UDP Datagram 对应一个完整 Ethernet Frame，14–1514 B，无 FCS |
| HELLO | DTQTAP01，8 B |
| ACK | DTQACK01，8 B |
| 心跳 | 10 秒 |
| 控制超时 | 30 秒，数据帧不刷新控制计时 |
| poll | 250 ms |
| Client | peer 固定，完整源端点匹配 |
| Server | allow-source 校验来源 IPv4，合法 HELLO 学习完整动态端点 |
| 会话数 | 每进程一个有效 peer |
| 超时恢复 | 返回失败，由 systemd 管理 |

控制字 DTQTAP01 名称虽含 TAP，仍是冻结的协议字节，veth 模式同样使用。没有新增帧头、后端协商或协议版本字段。TAP↔veth 和 veth↔TAP 应能直接互操作。HY2 认证、ACL 和部署隔离保持原责任划分。

## 4. AF_PACKET 后端实现规格

### 4.1 初始化

1. 确认名称有效，取得非零 ifindex。
2. 通过 RTM_GETLINK（或已有等价只读设备检查）确认 IFLA_INFO_KIND=veth、硬件类型 ARPHRD_ETHER、IFF_UP 和实际 carrier、MTU 合法。首轮部署规定业务 MTU1500。候选后端可支持 68–1500 的静态 MTU，1350 可作为回归用例，IPv6 场景另须满足其最小 MTU。没有自动调 MTU、创建接口或改路由。
3. 部署预检确认业务口不含 IPv4/IPv6 地址和默认路由、没有加入容器内 bridge。UDP 本地 bind 必须属于独立的传输口。接口不得同时承担 UDP 传输和 L2 业务。可由只读 netlink/部署脚本分别验证。
4. 创建一个双向 packet socket，使用 `socket(AF_PACKET, SOCK_RAW | SOCK_CLOEXEC | SOCK_NONBLOCK, 0)`。先用协议0避免初始化期间捕获其它设备流量。
5. 配置 SOL_PACKET / PACKET_AUXDATA=1。若失败，veth 后端初始化失败。配置 PACKET_IGNORE_OUTGOING=1，旧内核明确不支持时降级到逐包方向检查，记录降级；其他意外错误应失败。
6. 用 sockaddr_ll 绑定指定 ifindex 和 htons(ETH_P_ALL)。通过 PACKET_ADD_MEMBERSHIP / PACKET_MR_PROMISC 在该 fd 上申请混杂接收。若失败，拒绝启动；不要使用全局 ip link set promisc on，也不要修改其他网口。
7. 绑定 UDP socket。复核接口名称、ifindex 和配置是否仍匹配，初始化非阻塞 IO 与诊断。
8. 完成权限收缩，确认无有效、许可、继承和 ambient capability 后输出附着事件，进入原会话循环。任何一步失败均关闭已打开的 fd。

选择一个双向 fd 是为复用现有 poll 结构。不要设置 PACKET_VNET_HDR、PACKET_QDISC_BYPASS、PACKET_FANOUT 或 mmap ring。正常关闭 fd 会释放该 socket 申请的混杂成员资格，不需要停掉 veth 或修改设备全局 flags。

### 4.2 从 veth 向 UDP 转发

使用 recvmsg 获得三部分信息，原始帧、sockaddr_ll、PACKET_AUXDATA 控制消息。缓冲区至少 MAX_FRAME+1，控制缓冲区以 CMSG_SPACE 分配并正确对齐，每次调用重置 msg_namelen、msg_controllen 与相关字段。

| 判定内容 | 处理 |
|---|---|
| sll_ifindex 不等于绑定 ifindex 或元数据无效 | 丢弃并记录 |
| sll_pkttype=PACKET_OUTGOING | 丢弃，绝不再次封装 |
| HOST / BROADCAST / MULTICAST / OTHERHOST | 继续帧校验 |
| 其他未知方向类型 | 丢弃并记录 |
| MSG_TRUNC 或返回真实长度超过缓冲区，MSG_CTRUNC | 丢弃整个帧 |
| 缺少有效 AUXDATA 或捕获长度不完整 | 丢弃，禁止猜测 |
| TP_STATUS_CSUMNOTREADY | 丢弃，计入未完成校验和 |
| TP_STATUS_GSO_TCP（编译及内核支持时） | 丢弃，计入分段/聚合异常 |
| TP_STATUS_VLAN_VALID 或线上含 802.1Q/802.1ad tag | v0.1 未标记业务口不支持，明确丢弃 |
| 长度小于14或大于 min(1514, 接口实际MTU+14) | 丢弃 |
| HELLO/ACK 会话尚未建立 | 现行 unready_drop |
| 其余帧 | 完整原字节送 UDP，保留源/目的 MAC、EtherType 和 payload |

recvmsg 建议带 MSG_TRUNC 与 MSG_DONTWAIT。MSG_TRUNC 使超出缓冲区的真实长度可判定，不将截断帧误认为1514B。辅助信息不发送到 UDP。PACKET_IGNORE_OUTGOING 是内核第一层过滤，逐包检查是兼容及防御层，不能按源 MAC 排除，因为隧道本来就要承载任意远端 MAC。

不只捕获 PACKET_HOST。宿主网桥为远端 MAC 转发的已学习单播会以 OTHERHOST 等形式到达，必须接收。不要使用按自身 MAC 限定的过滤器。

### 4.3 从 UDP 向 veth 注入

现行 UDP 的来源检查、控制字处理、会话门控及长度检查先执行。合法业务帧再检查 veth MTU 与未标记帧范围。用 AF_PACKET sendto（或等价 sendmsg），sockaddr_ll 指向固定 ifindex，sll_family=AF_PACKET，sll_halen=ETH_ALEN，目的 MAC 来自帧前6字节，sll_protocol 使用 ETH_P_ALL 的网络字节序并通过目标内核的 EtherType / 802.3 测试明确其解析。完整帧由调用者提供。禁止逐帧从报文元数据决定输出接口。

不添加 VLAN、PI、FCS 或 virtio 头，也不自己计算/补齐 L3/L4 校验和、修改 Ethernet header 或执行分片。链路最小帧的 padding 行为由目标内核实测确认，不应靠猜测修改字节。原始协议14B边界、真实 ARP 42B 和60/64B短帧均须测试。

成功返回完整长度仅表示内核接收了本地发送请求，不能证明宿主网桥或远端设备已经收到。失败或短写不会将部分帧再发一次。

### 4.4 非阻塞与运行生命周期

- 一个 poll 周期至多处理现有 UDP 和 L2 各一个事件，控制心跳和超时持续由单调时钟驱动。veth 接收拒绝帧也不能无限内循环，避免广播负载饿死控制面。保留 TAP 基线行为。
- veth IO 的 EAGAIN/EWOULDBLOCK 为暂不可用，发包拥塞 ENOBUFS 可记数丢弃。此类丢弃符合现有不可靠 Datagram 业务，不建立无界重试队列。EINTR 遵循原退出约定。
- ENODEV、ENETDOWN、不可恢复的 socket 错误、poll 错误、接口被删除或替换，视为运行失败。通过定期（建议1秒）只读设备核查，验证名称、ifindex、UP、carrier 和 MTU 仍与启动一致，避免在变化后继续绑定旧端口。首版不热切换接口，由服务重新初始化。
- 共享 UDP IO 的错误/会话语义保持基线。若压力测试发现共享阻塞或调度问题，单独记录并评估通用修订，不与本次后端功能修改混为一体。
- 退出前采集 packet socket 统计、关闭两个 fd，输出 SUMMARY。系统控制信号退出与失败退出保持原约定。初始化失败后也必须回收已申请资源。

## 5. Offload 与真实 Ethernet Frame

这是 veth 后端必须先解决的正确性问题。

Linux 虚拟网卡即使没有物理硬件，也可以传递带 CHECKSUM_PARTIAL、GSO 或 VLAN metadata 的 skb。AF_PACKET 暴露给用户空间的字节有可能仍依赖 skb 元数据完成校验和或分段。本项目只传输原始 Ethernet 字节，因此不能把这类字节按普通完整帧转发。

第一版选择在部署层控制 offload，在运行层检查 AUXDATA 与长度。暂不在 Adapter 内实现 checksum 修复、TCP/UDP 分段或 VLAN metadata 重构。

| 环节 | 验证重点 |
|---|---|
| 宿主端 veth 发送到容器 | TX checksum offload、TSO/GSO、USO 等导致未完成帧的功能 |
| 容器端 veth 接收 | GRO/LRO 等聚合功能 |
| 反向路径 | 两端 veth 的实际有效特性及外部网桥的后续转发 |
| 运行层 | AUXDATA 的 CSUMNOTREADY/GSO_TCP/VLAN_VALID、超长及截断计数 |
| 对照测量 | ARP、IPv4/IPv6、TCP、UDP、不同帧尺寸及真实应用数据的正确性 |

隔离实验中的建议操作由管理员在所在 namespace 内分别执行并核查输出。以下为目标接口的示例，不代表所有驱动均支持这些选项。

```bash
# 宿主 peer
ethtool -k "$HOST_VETH"
ethtool -K "$HOST_VETH" tx off tso off gso off gro off
ethtool -k "$HOST_VETH"

# 容器内
ethtool -k l2uplink0
ethtool -K l2uplink0 tx off tso off gso off gro off
ethtool -k l2uplink0
```

如有独立的 UDP segmentation、LRO、VLAN offload 等可变功能，再逐项核对其实际影响。不可关闭的固定特性应记录，以抓包、AUXDATA 和端到端校验判定是否可准入。不要以命令执行成功代替实际特性核验，不需要全局关闭物理网口或 hy2udp0 的 offload。宿主侧动态 veth 会随容器重建而变化，部署层需要在创建/重建后确定真实 peer 并重施已验证设置，且在启动 Adapter 前完成。具体 Incus 生命周期整合留到部署实施阶段。

对于正常业务流量，CSUMNOTREADY、聚合及截断等异常丢弃应为零。如存在持续异常，则视为部署或后端不合格，不能把大量丢帧当作正常运行。

## 6. MTU 与帧类型边界

| 项目 | IP MTU | 最大未标记 Ethernet Frame |
|---|---:|---:|
| 现有 VXLAN 业务测试 | 1350 | 1364 B |
| 新的 l2home 业务 | 1500 | 1514 B |
| 独立内部 UDP 网络 | 1600 | 不承载为业务 L2 |

普通 IPv4 下，1514B UDP payload + 8B UDP header + 20B IPv4 header = 1542B IP packet。内部 MTU1600 留58B余量。若检查完整1600 IP MTU，IPv4 ICMP payload 可用1572B；检查最大 Adapter payload 所需的1542 IP MTU，可用1514B。两者均须 DF。公网 PMTU 与 HY2 内部分片仍遵循现有上游处理，不能用本地 MTU1600推断公网1514B单包送达或1514B持续吞吐结果。

对于静态 MTU1350 与1500 不一致的两个业务端，不进行自动适配。低 MTU 端拒绝超出自身容量的帧，真实生产 l2home 要求全程1500。无需 MSS Clamping 来弥补 l2home 内部 MTU 问题。

v0.1 仅验收普通未标记 Ethernet 业务，包括未知普通 EtherType、广播、组播及任意合法源/目的 MAC。VLAN tag 和已剥离 VLAN metadata 明确排除在新后端的首版范围内，TAP 历史帧长度校验不变。

### 二层控制帧与环路

旧 br-l2 具有 Linux Bridge 的保留组地址转发行为，移除它会改变控制帧路径。尤其是 01:80:C2:00:00:00–0F 范围的链路本地协议，如 STP、LLDP、LACP。宿主 Linux Bridge 本身仍有 group_fwd_mask 和 STP 行为。

建议首版由部署层将 Adapter 接入专用的单一数据端口，并明确两端宿主桥的链路本地控制帧处理策略。隔离实验应专门验证 BPDU 不因移除 br-l2 而被意外注入生产桥。若需强制阻断，可由部署层在实验/业务端口按保留目的 MAC 做精确 ingress/egress 约束，单独审核策略。Adapter 不新增可配置 ACL 或 STP 引擎。

PACKET_OUTGOING 过滤只能解决自身发送帧被重复封装的问题。它不能消除两个宿主桥之间存在多条二层路径形成的真实环路。本案不依赖 STP 穿越 HY2 隧道，不允许在未验收控制面前构成第二条 L2 路径，也不把广播风暴监控业务作为本轮开发前置。

## 7. 最小权限模型

TAP 仍由部署层预建并分配所有者，附着时和运行时均不需要 capability。

AF_PACKET 创建 socket 需要管理本网络 namespace 的 user namespace 中 CAP_NET_RAW。初始服务只授予此项 capability，普通用户启动，不授予 NET_ADMIN、SYS_ADMIN、SETPCAP，不要求特权容器或 security.nesting。

建议使用 systemd service 的 AmbientCapabilities 和 CapabilityBoundingSet 定向授权。不在二进制上设置全局 file capability。初始化后使用 prctl(PR_CAP_AMBIENT, PR_CAP_AMBIENT_CLEAR_ALL, …) 以及 Linux capset 系统调用清空 effective、permitted、inheritable，复核清空结果及 NoNewPrivs。此方式可继续操作已打开的 packet socket，必须通过实际目标验证。capset 失败时不得进入转发循环。无需引入 libcap 运行库。由于未授予 SETPCAP，bounding set 可以仍包含 NET_RAW，不能声称全部 capability 集合为零。

注意 privilege drop 缩短了可创建新 raw socket 的权限窗口，已经打开的 raw socket 依然能注入二层帧。AF_PACKET 的 bind 主要约束接收范围，不能将其当作对任意 sendto 目标的安全沙箱。代码固定 ifindex，容器保持只有业务口和专用 UDP 口，无管理口、无路由业务，HY2 ACL 仍严格限制。此模式授权高于 TAP 模式。后续若实测需要更强的 fd 隔离，可以研究独立的受控 fd 交付机制，首版不引入该复杂度。

### systemd 示例（服务端，待实现后验证）

```ini
[Unit]
Description=HY2 Adapter veth Server
Wants=network-online.target
After=network-online.target

[Service]
Type=exec
User=hy2-tap
Group=hy2-tap
ExecStart=/usr/local/bin/hy2-adapter server --interface l2uplink0 --bind 198.51.100.12:19003 --allow-source 198.51.100.10
CapabilityBoundingSet=CAP_NET_RAW
AmbientCapabilities=CAP_NET_RAW
NoNewPrivileges=yes
Restart=on-failure
RestartSec=5s

[Install]
WantedBy=multi-user.target
```

部署层可使用只读 ExecStartPre 检查实际 interface、地址、route 及已完成的 offload 配置，不能在非特权 Adapter 中执行 ethtool -K。network-online 只是启动排序，不能保证远端 HY2 READY。必须核对实际 service drop-in、Incus/LXC 覆盖、容器 namespace 的 capability 和 NoNewPrivs。若默认非特权容器无法授予 NET_RAW，先定位真实限制，不能直接改成 privileged 容器。

验收时读取 /proc/<pid>/status 中的 Uid、CapInh、CapPrm、CapEff、CapAmb、CapBnd、NoNewPrivs，并验证运行过程中无法创建新的 raw socket。后者需要专门的进程内或受控测试钩子，不能通过普通 shell 的 capability 状态代替。

## 8. Incus 容器部署结构收敛

隔离的 VPS 侧示例（未执行，server 为示意 Incus remote 名称）。

```bash
incus network create server:l2home \
    ipv4.address=none ipv6.address=none bridge.mtu=1500

incus network attach server:hy2br0 l2home hy2udp0 hy2udp0
incus network attach server:l2home l2home l2uplink0 l2uplink0
```

已有网络、实例不要重复创建。先确认父桥、双侧 veth MTU、实际地址和设备身份。通过 incus config show --expanded 核对设备及安全过滤的有效值，必要时核对 volatile.l2uplink0.host_name 与实际 peer ifindex。业务端口需要允许多个远端源 MAC，Incus security.mac_filtering、security.ipv4_filtering、security.ipv6_filtering 不能阻止合法跨隧道帧。只针对专用业务端口核对或配置，不改变其他容器的策略。普通 Linux Bridge 的多 MAC 学习、未知单播/广播/组播转发和 IGMP/MLD snooping 行为需分别验收。

建议的 network-config.yaml（Ubuntu Netplan 已在现有实验中确认，Debian 的直接 networkd renderer 仍需核查生成的文件和实际地址）。

```yaml
version: 2
renderer: networkd

ethernets:
  hy2udp0:
    dhcp4: false
    dhcp6: false
    accept-ra: false
    link-local: []
    mtu: 1600
    addresses:
      - 198.51.100.12/24

  l2uplink0:
    dhcp4: false
    dhcp6: false
    accept-ra: false
    link-local: []
    mtu: 1500
    optional: true
```

Debian trixie 原实测 cloud-init 直接 networkd 渲染曾遗漏 bridges 与 link-local 的完整语义。veth 方案使用简单 ethernets，网桥生成障碍消失，但不得假定 link-local: [] 生效。实际无 IPv4/IPv6 地址是预检要求，如仍产生 IPv6LL，应由部署层通过正确的 networkd/系统配置禁止本机业务口 L3 地址。IPv6 Ethernet Frame 是否可透明转发应独立实测。

user-data.yaml 保留现有 locale、timezone、非 root 系统用户及按需软件配置。veth 模式可以删除 30-hy2-tap.netdev、其 write_files 与 networkctl reload，不需容器内 br-l2，也不需访问 /dev/net/tun。无需公网才能配置本地 NIC。ethtool 工具可由宿主或离线部署提供。

部署文件建议如下。

| 文件 | 职责 |
|---|---|
| cloud-init/network-config.yaml | 两个 NIC 的地址与 MTU，L2 口纯二层 |
| cloud-init/user-data.yaml | 系统用户及基础配置 |
| install.sh | 实例、Incus NIC、二进制校验与 service 安装 |
| systemd/hy2-adapter-server.service | 普通用户启动、初始 CAP_NET_RAW、systemd 恢复 |
| systemd/check-l2home（可复用既有预检脚本） | 实际接口、MTU、地址、路由的只读核验 |
| 宿主侧 veth 配置逻辑（待实机研究） | 识别 host peer、施加并验证 offload 策略 |

客户端 service 只改变角色和 UDP 端点。保留现行 Hysteria Client systemd 管理方式。官方 Hysteria 安装流程的变动继续留到以后讨论。系统级预检及 host peer 配置须在每次实例重建后正确执行，故配置文件数量减少不等于全部部署工作已经简化。

## 9. 日志、计数与故障诊断

保留 TAP_ATTACHED、READY、DATA_ENABLED、PEER_CHANGED、SUMMARY 原语义。veth 使用独立 PACKET_ATTACHED 事件，包含 interface、ifindex、mtu、bind、ignore_outgoing 状态和 promiscuous membership 成功状态；初始化权限收缩成功后才输出。

原 tx_frames/tx_bytes 继续统计 L2→UDP 提交成功，rx_frames/rx_bytes 统计 UDP→L2 提交成功，均不代表端到端送达。invalid 继续保留原协议无效帧/来源分类。建议 veth-only 附加计数，TAP 模式不增加现有 JSON 字段，避免破坏旧解析器。

| 新计数（建议） | 含义 |
|---|---|
| l2_outgoing_drop | 用户态收到的出站帧，已过滤（内核提前过滤的数量不一定可见） |
| l2_metadata_drop | 接口/方向/AUXDATA 异常 |
| l2_truncated_drop | 数据或控制消息截断，或捕获长度不完整 |
| l2_oversize_drop | 超出实际接口或协议尺寸 |
| l2_checksum_drop | CSUMNOTREADY |
| l2_gso_drop | 已识别的 GSO 帧 |
| l2_vlan_drop | 不支持的 tagged frame / VLAN metadata |
| l2_tx_congestion_drop | packet socket 发包拥塞 |
| l2_kernel_rx_packets / l2_kernel_rx_drops | PACKET_STATISTICS 统计累计 |

各分类定义一次主要丢弃原因，避免总数重复计算。协议 invalid 与后端丢弃分别统计。对低于14B的帧沿用 invalid 或按明确规范独立计数。PACKET_STATISTICS 读取会重置内核计数，单线程定期读取（建议60秒）与退出前读取，应使用64位累计值。取不到统计时标为不可用，不能填写0冒充无丢包。SIGHUP 动态配置、Prometheus exporter、广播风暴监控均不在本轮范围。

建议故障处理先核对 systemd journal、两端 ip -s link、bridge fdb、实际 packet stats、offload 和 HY2 UDP listener。周期诊断不能输出每个广播帧或密码。

## 10. 分阶段实施与验收提案

在 test/p07-af-packet 上执行独立的 veth 后端实验序列 V00–V07，不覆盖 E07.D06/D07 归档，不要求重做已延期的多通道验收。每一步只验证其所需能力。

| 步骤 | 工作 | 通过条件 |
|---|---|---|
| V00 | 建立独立分支，归档设计与固定基线 | 文档变更范围及父基线核验，原分支、源码与工作流保持不变 |
| V01 | 隔离 namespace/veth 原型，直接 UDP echo，不使用 HY2 | 真实双向原始帧、MAC 保真、OTHERHOST、广播、无自回送、offload 可观测 |
| V02 | 在现行 C 源码中加入可选择后端、权限收缩、日志 | 编译通过，CLI 正反例，错误恢复与资源清理通过 |
| V03 | 原 TAP 回归及四组合互操作 | 基线测试保持，通过固定/动态端点、来源拒绝、HELLO/ACK、超时、peer 切换 |
| V04 | 数据面边界及异常验收 | 逐帧 hash、真实 TCP/UDP checksum、MTU1500、VLAN、truncation、控制帧边界 |
| V05 | amd64/arm64 CI 与 ARMv5 编译/ABI 审核 | 独立记录 arch、binary SHA256、源码 SHA 与 verdict；沿用原构建方式 |
| V06 | Incus 非特权容器，隔离 1500 网络 | 实机 CAP 缩权、宿主 veth offload 生命周期、FDB、DHCP/ARP、IPv4/IPv6、满 MTU |
| V07 | VPS/树莓派的单通道 HY2 与 TAP 对照，分开验收 | 满 MTU 数据正确，重启可恢复；同样业务测 CPU、RSS、吞吐、丢包、延迟，形成部署选择 |

### 四组合互操作

| Client L2 后端 | Server L2 后端 | 用途 |
|---|---|---|
| TAP | TAP | 现有回归 |
| AF_PACKET | TAP | Client 独立迁移 |
| TAP | AF_PACKET | Server 独立迁移 |
| AF_PACKET | AF_PACKET | 新目标拓扑 |

V01 用独立 namespace、两个 veth pair 与隔离 UDP 网络即可实现，不必先提交 Adapter 改动。测试执行器可复用现有 scripts/p07-e07-address.py 的 namespace 与逐帧验证思路。使用明确的测试源/目的 MAC、序号和 SHA256，避免把无关背景帧计入业务正例。

### 最低测试矩阵（详细判定）

| 用例 | 预期 |
|---|---|
| 14、42、60、64、1364、1514 B | 逐帧边界验证，不发生截断；如设备自身对极小帧有限制，明确实际契约 |
| 13、1515 B 与大于缓冲区的帧 | 拒绝，不把部分内容转发 |
| 1350 模式 1364/1365 B | 前者正常，后者拒绝 |
| 已学习单播及未知单播 | 保持原 MAC，宿主 FDB 指向正确 veth；不得仅通过广播验证 |
| 广播、IPv4/IPv6 组播、ARP、隔离 DHCP DORA | 双向业务成功，MAC 和 payload 保真 |
| 单个远端注入帧和本机独立发出帧 | 不重新送 UDP，无自回送；分别覆盖内核过滤与用户态降级 |
| 普通业务 EtherType、多源 MAC | 不进行 IP/MAC 白名单过滤；宿主安全配置允许该端口的合法 MAC |
| 带 VLAN 及剥离 tag 的 metadata | 新后端明确拒绝，不误当未标记帧 |
| 开关 offload 对照 | 可识别异常 metadata/长度；正常配置下真实完整 TCP/UDP checksum，业务异常丢弃为零 |
| BPDU/LLDP 等链路本地帧 | 记录两端桥行为并核对部署策略，禁止未审核的控制面影响生产 |
| 无 NET_RAW、错误 iface、TAP 当 veth、lo、DOWN、过大 MTU | 退出失败，无资源泄漏 |
| veth 删除/重建、UP 或 MTU 改变、SIGTERM/SIGINT | 可检测失败或正常退出，socket 成员资格释放、不重建接口 |
| UDP 源地址错误、旧端口、无有效 HELLO、控制超时 | 保持现行控制和数据门槛 |
| 双向压力及广播突发 | 无控制饥饿，报告 socket/drop 计数；不要求 UDP 无条件零丢包 |
| 满 MTU IPv4/IPv6 ICMP | IPv4 DF payload1472，IPv6 echo payload1452（无扩展头条件），完整1500B IP 包可业务往返 |

实际性能实验固定同一目标架构、相同端口、业务 MTU、HY2 版本与网络、方向、负载、帧尺寸、持续时间及可比的 offload 条件。额外记录两模式所需的实际部署特性和 CPU 分布，不预设 AF_PACKET 更快。原1350 实机单通道结果不能直接作为1500生产数据面的验收结果。

## 11. 设计依据与下一断点

- [固定 Adapter 源码](https://github.com/SiliCAT/hy2-test/blob/77be229bbeae0c8f9c5abcf6582852e6d4c1e240/prototypes/external-tap/native/adapter.c)
- [现行 CLI 文档](https://github.com/SiliCAT/hy2-test/blob/77be229bbeae0c8f9c5abcf6582852e6d4c1e240/docs/p07-adapter-cli-v1.2.md)
- [Linux packet(7)](https://man7.org/linux/man-pages/man7/packet.7.html) 及 [veth(4)](https://man7.org/linux/man-pages/man4/veth.4.html)
- [Linux AF_PACKET 实现](https://github.com/torvalds/linux/blob/master/net/packet/af_packet.c)（检查 PACKET_AUXDATA、PACKET_IGNORE_OUTGOING、PACKET_STATISTICS 等实现；滚动源码不能代替目标内核版本实测）
- [Checksum Offloads](https://docs.kernel.org/networking/checksum-offloads.html) 与 [Segmentation Offloads](https://docs.kernel.org/networking/segmentation-offloads.html)
- [Linux Ethernet Bridging](https://docs.kernel.org/networking/bridge.html)
- [Incus NIC 配置](https://linuxcontainers.org/incus/docs/main/reference/devices_nic/)
- [systemd.exec](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html) 与 [capabilities(7)](https://man7.org/linux/man-pages/man7/capabilities.7.html)
- [PACKET_MMAP](https://docs.kernel.org/networking/packet_mmap.html)（后续候选优化）

已经有源码和 Linux 接口依据支持 AF_PACKET 直接接入 veth 的可行性。其关键前置仍是 V01 本地隔离实验，特别是多 MAC 单播、双向收发方向、完整帧校验和、实际 Linux/Incus 权限以及 host peer 的 offload 行为。

V00 仅完成派生与设计归档。下一断点 V01，独立于现行 Adapter 和 HY2 验证 AF_PACKET 原语；保留现有 v1.2 TAP 归档。尚未执行新的网络实验、构建或真实部署，不宣称 veth 功能已经通过验收。
