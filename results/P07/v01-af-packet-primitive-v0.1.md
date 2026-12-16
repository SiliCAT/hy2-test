# P07.V01 AF_PACKET / veth 隔离原语实验 v0.1

2026-12-16，**V01 CLOSED（amd64 GitHub Actions 隔离 namespace 原语范围）**。V02 NOT STARTED。首轮失败证据保留，第二轮 V01.01–V01.04 全部 PASS。

## 1. 范围、执行器与身份

- 分支 test/p07-af-packet，V00 原冻结 TAP 基线 `77be229bbeae0c8f9c5abcf6582852e6d4c1e240`。
- 新增 [独立 Python 3.12 原语执行器](../../scripts/p07-v01-af-packet.py)、[隔离 runner](../../scripts/p07-v01-af-packet-run.sh) 及 [专用 Actions 工作流](../../.github/workflows/p07-v01-af-packet.yml)。Python 直接调用 Linux AF_PACKET/recvmsg/sendto，利用 ctypes 调用 prctl/capset 执行真实权限收缩。没有修改 Adapter C 或 Python 参考实现，没有编译新的 Adapter。
- 主试验提交 [52dc6176aa3ab73cfc0f2dcbbc7bf1f0650c2905](https://github.com/SiliCAT/hy2-test/commit/52dc6176aa3ab73cfc0f2dcbbc7bf1f0650c2905)。
- Ubuntu 24.04 Actions amd64，Linux 7.0.0-1020-azure，iproute2 6.1.0，ethtool 6.7，Python 3.12.3。
- 原 C 文件 SHA256 始终为 `dacf4f8a33e9fec89aa76079fe78a178984d8ef45dfba64881e29900bb6428e0`。R2 实验执行器 `5f785c9fa92a5d0a9a2864f370b629845fafba5c252bdb4d6f44903e4f68c685`，runner `81f8c191946aea37d215a1b0448b84347623da1a81bc826369dc3998e0d544f6`，工作流 `b18fd2b808952078d841954582f244279a359a115f83fc57ce8714e5fd58a09e`。
- 外层 runner 先进入新的 network namespace，业务 bridge 及三组 veth 业务端口在隔离范围内。hostp 对端 l2uplink0 进入独立 adapter namespace，无 IP、无内部 bridge，MTU1500；gen0 是本地测试站，spy0 观察桥端口泛洪；传输 veth labudp/udp0 MTU1600，192.0.2.1/29 与 .2/29，独立于业务桥。没有默认 IPv4 路由或 HY2。STP、实验桥组播 snooping 关闭以便确定性测试。

## 2. 两轮记录与独立证据审核

| 轮次 | Commit | Run / Job | 结论 |
|---|---|---|---|
| R1 | b12962caeff1f6fb3d888a6df9439af5930fb3a3 | [49810845240](https://github.com/SiliCAT/hy2-test/actions/runs/49810845240) / 153467168885 | FAIL，V01.01 PASS，非 root 权限与首帧注入成功，FDB 断言失败 |
| R2 | 52dc6176aa3ab73cfc0f2dcbbc7bf1f0650c2905 | [49811125349](https://github.com/SiliCAT/hy2-test/actions/runs/49811125349) / 153468157976 | SUCCESS，所有步骤 success，V01.01–04 PASS |

R1 检查 bridge JSON 设备字段只读 dev，R2 实际记录 iproute2 使用 ifname，两个远端 MAC 均已学习到 hostp。只修改 FDB 检查以兼容 ifname/dev、记录实际条目和短时等待，其他业务断言保持。R1 未保存原 FDB JSON，字段错配由源码与 R2 实际格式支持，不能反向证明 R1 的原始 FDB 内容。R1/R2 都完成外层资源清理、keeper 回收和父 namespace 不变检查。

| Artifact | ID | Bytes | SHA256 |
|---|---:|---:|---|
| R1 evidence | [17007420719](https://github.com/SiliCAT/hy2-test/actions/runs/49810845240/artifacts/17007420719) | 5174 | fbfbdd010863de047c65a50ba0eb110d51d017f22316c97ed4f62e2e3ac116fa |
| R2 evidence | [17006317831](https://github.com/SiliCAT/hy2-test/actions/runs/49811125349/artifacts/17006317831) | 6928 | 61fbe1be4d8040e7c78ebbacf6616680db4534107ffc0f51947b02c258a6fd29 |

两份 ZIP 实际下载，大小/SHA256 与 API 一致，ZIP CRC 全部通过。成员均为 SHA256SUMS、ci.txt、setup.log、v01.log、verdict.txt。核对 commit/run attempt/原 C hash/实际 verdict，R2 两脚本 hash 独立复算一致。R1 日志 13271 B，SHA256 7a4d1f8620d7134c9f747d1a577a0a8a60f4b3151809fa93a94ba3cdac268562；R2 日志 28551 B，SHA256 8a7af1bb3eab705a1cba93a7dca9035a493a774741a4677646a131b0da1655b2。原始 ZIP 不提交 git，Actions 保留期约30天，按 API 到期时间为准。

## 3. V01.01–V01.04 实测

### V01.01 环境和隔离

- 外层、子 namespace 不同，子端 veth 类型、ifindex 3、LOWER_UP、MTU1500、没有 L3 地址及 bridge master。独立 UDP 口 MTU1600，宿主三业务端口归 br-test，传输口不入桥。
- 结束后只剩 lo，keeper 回收；父 namespace、接口身份/MTU、主路由表、ip_local_port_range 逐项一致，runner rc=0。
- 该实验没有涉及 Incus、systemd 实际容器限制或生产拓扑。

### V01.02 双向原语和多 MAC

- 一个双向 AF_PACKET SOCK_RAW socket，使用 ETH_P_ALL，固定接口绑定，PACKET_MR_PROMISC。远端 MAC 02:00:00:00:01:01 与 02:00:00:00:01:02 分别注入64/1514 B，实际 bridge FDB 均指向 hostp。
- 已学习单播两条仅向目标端口转发，spy 无相应标记帧；未知单播同时到达 l2uplink0 和 spy0。OTHERHOST（3）、广播（1）、组播（2）均接收。
- 1514 B 原始帧通过独立 UDP 传输往返 echo，返回字节及来源端点精确匹配。该用例验证原始 UDP 负载完整性，回送帧未再注入 L2；反向 raw 注入有独立断言。
- 下表为实际 R2 日志，生成端 MAC 96:27:ac:d8:cc:7e。根据试验帧的原 MAC/EtherType/确定性 SHAKE256 token 独立重建，12 条 SHA256 全部复算一致，共3668 B 捕获观察（unknown_flood 与 local_rx_5 是同一帧的两端口观察），不能当作12条独立业务帧或吞吐/丢包率统计。

| Case | 接收接口 | Packet type | Bytes | SHA256 |
|---|---|---:|---:|---|
| remote_tx_1 | gen0 | 0 | 64 | `86a52bb12f5bda6780e01c9df92ad3865ac3255398b80a2f25b2470d4b741946` |
| remote_tx_2 | gen0 | 0 | 1514 | `b7760fe0dfbe63ef8dc564454d5b0fa44ba986c978da0c8753f3c7c139a2d459` |
| local_rx_3 | l2uplink0 | 3 | 64 | `f84d32637c46425c38c909bd8abb9bf9b09790fdf824df658944848a180bb079` |
| local_rx_4 | l2uplink0 | 3 | 1514 | `1cac8c4c820495452e5231510902a09da2a0317ebe63e50946e7ebd56b94ed9e` |
| local_rx_5 | l2uplink0 | 3 | 64 | `81f63e9797d58c996a31b2c8ea4a07d8c4240ec78a34017cbcadd0a909a40e40` |
| unknown_flood | spy0 | 3 | 64 | `81f63e9797d58c996a31b2c8ea4a07d8c4240ec78a34017cbcadd0a909a40e40` |
| local_rx_6 | l2uplink0 | 1 | 64 | `a597e4b9fe0605c096f1b7e57c56d1369292ebe2d3dbb2af54d4edb45c9162f4` |
| local_rx_7 | l2uplink0 | 2 | 64 | `a187770c7c1e415fe419f3d6cff274decff75c1b26405228141079b5fee6e2cd` |
| ignore_outgoing_peer_delivery | gen0 | 0 | 64 | `70fced471de65501bda843b9828dba5172af1c5c64c6bdfdd855137291e78c9a` |
| fallback_observed | l2uplink0 | 4 | 64 | `d11f25be4921fad48cbe59ae7850857f3fa496139e6cb55db57d9a8d997b3628` |
| post_drop_rx | l2uplink0 | 3 | 64 | `7ec7f001110a31e906959820d016761259bfd41c34b9f1c02cdac7cebc395c31` |
| post_drop_tx | gen0 | 0 | 64 | `d009bcb9accc74ae7b59df90acdf50686052e7cefe5b4c1bd5ecb0c0891e0df9` |

### V01.03 出站方向与 Offload

| 子项 | 实际结果 |
|---|---|
| PACKET_IGNORE_OUTGOING=1 | 独立本地 Raw Socket 发出的帧未进入 worker 捕获，gen0 完整收到 |
| 关闭内核过滤的对照 | 实际收到 PACKET_OUTGOING=4 |
| 用户态降级过滤 | 另一条独立出站标记帧被丢弃，计数1，无回送 |
| MSG_TRUNC | 1514 B 帧在64 B 接收缓冲区返回真实长度1514，flags=32，前64 B 完整，AUXDATA 原始及捕获长度均1514 |
| PACKET_STATISTICS | 首个 worker 读得 packets=10/drops=0，立即重复读取为0/0，验证读取重置行为 |

**Offload 实测是 V01 的主要发现。** 源发包程序使用真实 IPv4 UDP socket（1472 B 应用 payload，完整 Ethernet Frame 1514 B）和真实非阻塞 TCP connect（74 B SYN）。在默认 veth 特性下，AF_PACKET 看见的传输层校验和仍待完成；独立重算 IPv4 和 TCP/UDP pseudo-header checksum 佐证 AUXDATA。

| 流量 | 配置 | Frame | AUXDATA status | CSUMNOTREADY | IPv4 checksum | TCP/UDP checksum |
|---|---|---:|---:|---|---|---|
| UDP 数据 | 默认 | 1514 | 9 | yes | 正确 | 未完成 |
| TCP SYN | 默认 | 74 | 9 | yes | 正确 | 未完成 |
| UDP 数据 | 专用 veth 两侧 offload 关闭 | 1514 | 1 | no | 正确 | 正确 |
| TCP SYN | 专用 veth 两侧 offload 关闭 | 74 | 1 | no | 正确 | 正确 |

仅在 hostp/l2uplink0（配对的专用业务 veth 两端）逐项执行 tx/tso/gso/gro off，实际 ethtool 返回全部0；前后特性均记录，tx-checksum-ip-generic、tx-tcp-segmentation、generic-segmentation-offload、tx-udp-segmentation 实际变为 off，gro 原本为 off。gen0 保留默认 TX checksum/GSO 开启，未修改物理或传输网络。此次验证支持在专用 veth egress 边界完成软件校验和的设计。由于两端同时关闭多项特性，不能由本轮推出最小必要开关集合。没有实测超 MTU GSO 帧或 GRO 聚合数据、不涉及 TCP 应用 payload、IPv6 checksum、VLAN metadata 或链路本地控制帧，这些留 V04；不能据此宣称所有 Offload 风险已消除。

### V01.04 非 root 权限及生命周期

两次独立 worker（内核过滤开启/关闭）均实际使用 UID999/GID986。通过 root 测试执行器 setns 后 setuid/setgid、keepcaps 与 capset，将初始化阶段的有效/许可集合清至仅 NET_RAW（0000000000002000），创建固定 packet/UDP Socket 后清除 capability。

| 字段 | Socket 初始化前 | 完成权限收缩后 |
|---|---|---|
| CapEff | 0000000000002000 | 0 |
| CapPrm | 0000000000002000 | 0 |
| CapInh | 0 | 0 |
| CapAmb | 0 | 0 |
| NoNewPrivs | 1 | 1 |
| CapBnd | 000001ffffffffff | 000001ffffffffff |

收缩后尝试新建 AF_PACKET Raw Socket 实际 EPERM（errno 1），原 fd 继续完成 raw 收、发及原生 UDP echo。两次混杂成员资格增加1，正常退出和 SIGTERM 终止后均恢复原 promiscuity=0，接口由部署/测试层管理。实验使用普通用户实际有效/许可 capability 收缩，bounding set 未缩小；systemd AmbientCapabilities/CapabilityBoundingSet 和 Incus 的真实部署授权仍须 V06 实机验证。

## 4. 收尾与下一断点

V01.01–V01.04 在本次 amd64 Actions 环境全部 PASS，允许转入 V02 最小双后端 C 实现。V02 应复用上述原语与证据，保持 TAP v1.2 行为及线上协议 v1.0，按设计处理 AUXDATA、MSG_TRUNC、出站方向、普通未标记帧及初始化权限收缩。V01 脚本是实验执行器，不作为 Adapter 生产实现。

V01 未进行 arm64/ARMv5、新 Adapter 构建、生产 Incus 系统服务、HY2 或多通道验收，也未开展性能测试。V03–V07 仍 NOT STARTED；既有 D06/D07、N07 及其他延期实验保留独立范围。未改变冻结 TAP 产物/main/原实验分支，未发布 Release。
