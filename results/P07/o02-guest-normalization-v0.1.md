# P07 O02 专项：容器自主 Ethernet Frame 规范化

## 冻结与范围

V05 adapter.c SHA256 `95ffb8b11a72adc5485084692e7b92e5669c04da2a23369e87b45962bf345c3f`；
amd64 SHA256 `34941812ff433cd832c3bd98a14e391b97b03beb6c32c30fb017517bb48189ef`。
仓库 SiliCAT/hy2-test，分支 test/p07-af-packet。未修改产品源码、旧工作流或真实生产机。
GitHub-hosted Ubuntu 24.04 amd64 原生内核 7.0.0-1020-azure，完全隔离的外层 net/mount namespace，
端点、Adapter 各自 namespace；从 GitHub 读取实际工作流日志。以 prior O01/O02/O03 R4 规范为基准，
20 原始帧，8 IPv4 单播/组播分片帧，16 IPv4/v6 TCP/UDP/ICMP/UDP_SEGMENT 应用用例。
不宣称涵盖 V05 明确拒绝的 VLAN、所有保留组播控制帧、实际 Incus AppArmor/cgroup/
cloud-init/启动以及 Hysteria2 真实隧道或其它架构内核。

## 架构

```
Incus 外层 bridge -- veth (默认 offload, 无 host_name 要求) -- homenet0
|                   容器内部开始
+-- brnorm -- normtx0 (TX checksum/TSO/GSO off) -- l2uplink0 -- AF_PACKET V05
```

普通 bridge + 内部 veth pair：借内核发送路径 validate_xmit_skb 软件规范化，
并保留原始 IPv4 fragments（无 MACVLAN reassembly）。配置权在容器自己的 netns。
宿主提供普通 bridged NIC，既不要求稳定 host_name，也不在宿主安装 .link 或 ethtool hook。
传输 UDP 接口独立，不执行 Offload 配置。内部虚拟设备命名可由容器管理。

## 实际工作流

| 轮次 | Actions | 说明 |
|---|---|---|
| R1 | [49920536881](https://github.com/SiliCAT/hy2-test/actions/runs/49920536881) | 监视器额外 promisc 触发冻结断言；runner root subid 无预配置；Netplan 虚拟 veth 不认 offload 键 |
| R2 | [49920837238](https://github.com/SiliCAT/hy2-test/actions/runs/49920837238) | 修复监视器/映射；Netplan 拓扑与 native .link 分离；5/6 data-plane jobs 成功，networkd 无日志等待 |
| R3 | [49921343854](https://github.com/SiliCAT/hy2-test/actions/runs/49921343854) | 5/6 重现；networkd 创建 netdev 后等待 udev 初始化 |
| R4 | [49921768301](https://github.com/SiliCAT/hy2-test/actions/runs/49921768301) | 用 private /run 容器标识触发 networkd 的容器路径 |
| R5 | [49922126580](https://github.com/SiliCAT/hy2-test/actions/runs/49922126580) | 双端映射 guest 新增 IPv4/v6 AccECN 激发验证 |

## R2 的核心实测（R3/R4 复现）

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

## R5 终验及 AccECN 专项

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

### AccECN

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

### networkd 实际生命周期

R4/R5 均完整通过两轮。Ubuntu 24.04 Netplan 拒绝 virtual-ethernets 中的
transmit-checksum-offload，因此将拓扑与 .link 分开。真实 netplan generate 产出
bridge 和 veth .netdev 及 .network；实际独立 networkd 在私有 mount/PID/net namespace、
独立 D-Bus 下创建并启用 brnorm、normtx0、l2uplink0。fixture 提供标准 private
/run/systemd/container=lxc，令 networkd 识别为 container（避免等待宿主 udev）。
明确调用 guest net_setup_link builtin 应用 native .link；
并未依赖实际 Incus 自动 udev 事件，也没有声称 .link 在没有 udev 的容器里自动应用。
networkd 过程通过的 job 是 root-owned lab netns；另两组从映射 userns 内实际
建立拓扑及应用 .link，二者互补而非一次完整 Incus 容器启动验收。

## 后续部署设计（尚未生产实施）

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

## 证据索引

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
