# P07 O01–O03 接入架构对照实验 v0.1

## 1. 冻结基线与范围

* 主分支之外：`test/p07-af-packet`；V05 基线 `dc0cd984fac2c51e79465ed4d65d1657d554de18`。
* 原型源文件 SHA256：`95ffb8b11a72adc5485084692e7b92e5669c04da2a23369e87b45962bf345c3f`。
* amd64 二进制 SHA256：`34941812ff433cd832c3bd98a14e391b97b03beb6c32c30fb017517bb48189ef`。
* Ubuntu 24.04 原生 GitHub-hosted runner，观察到内核 `7.0.0-1020-azure`；隔离网络及挂载命名空间，两个独立网桥、两套 endpoint/adapter 网络命名空间、真实 UDP relay。
* 不修改生产接口、Incus 实例、HY2 配置、V05 源码及协议；实验参考侧使用同一冻结二进制。
* 共同数据：MTU 1500，20 原始 Ethernet Frame（14/42/60/64/1364/1514 bytes，双向含 ARP、未知/已知单播、广播、组播与多源 MAC），IPv4/v6 各双向 MTU UDP、UDP_SEGMENT、ICMP、TCP 32KiB（16 应用用例），8 个真实 IPv4 分片（双向单播与组播），relay 与独立接收端逐帧 SHA256/长度/多重集/校验和。
* 不声称覆盖 VLAN（V05 拒绝）、完整动态 ARP/NDP/DHCP、所有特殊控制帧、实际 Incus 或 HY2 隧道及其它内核/架构。

## 2. 证据链

| 轮次 | GitHub Actions run | 测试修订 |
|---|---|---|
| R1 | [49914518769](https://github.com/SiliCAT/hy2-test/actions/runs/49914518769) | 原始数据面通过，应用测试 logger 参数冲突；MACVTAP 组播过滤；O02 AccECN residual |
| R2 | [49915133832](https://github.com/SiliCAT/hy2-test/actions/runs/49915133832) | 修 logger、开启 MACVTAP 自身 promisc、记录声明式残余；O02 私有 mount 失败；2 组握手前丢弃 |
| R3 | [49915423111](https://github.com/SiliCAT/hy2-test/actions/runs/49915423111) | 地址配置延至握手后；O02 私有 sysfs 已挂载诊断 |
| R4 | [49915746486](https://github.com/SiliCAT/hy2-test/actions/runs/49915746486) | 私有 sysfs 重挂载；新增双向 IPv4 分片透明性验收 |

R4 commit `c58f3e525b37a556b517d2ad398b3b1a22f14246`。

## 3. O01 实测

| Profile | 应用通过/总计 | partial ingress | oversized ingress | checksum drop | truncated drop | 4 个分片对 | 数据面 |
|---|---:|---:|---:|---:|---:|---:|---|
| default | 8/16 | 8 | 2 | 6 | 2 | 4/4 exact | NOT_QUALIFIED |
| container-gro | 8/16 | 8 | 2 | 6 | 2 | 4/4 exact | NOT_QUALIFIED |
| host-tx | 16/16 | 0 | 0 | 0 | 0 | 4/4 exact | QUALIFIED |
| host-tx-container-gro | 16/16 | 0 | 0 | 0 | 0 | 4/4 exact | QUALIFIED |
| both-all | 16/16 | 0 | 0 | 0 | 0 | 4/4 exact | QUALIFIED |

全部五组 workflow job 通过：观察到的负例是实验成功而不是数据面通过。所有原始 20 帧不修改、不重复、不回环；4 个分片对 8 帧逐字节一致。正向三组 native 方向 L-R 113 帧 / R-L 112 帧，校验和及 relay/destination 多重集一致。

在该拓扑和内核最小已验证组合：`ethtool -K "$HOST_VETH" tx off tso off gso off`。不改 guest 侧、bridge 或 transport veth。并非逐位最小化证明，且不等同 Incus 实机验收。

## 4. O02 声明式方案

真实宿主 systemd-udevd add event，稳定名称的无连接临时 veth 两次创建成功：ifindex 6 → 8；ID_NET_LINK_FILE 确认同一临时 .link。隔离数据面中，两次创建 host ifindex 10 → 24，真实 systemd net_setup_link 应用手写 .link 与 Netplan 生成 .link；无任何手工 ethtool -K 调整被测左侧配置。
* 2 × 16 应用用例全部通过；2 × 20 原始帧、2 × 8 分片帧完全一致；partial/oversized 0/0，两个 Adapter 零异常丢弃。
* 两端两轮均出现 `tx-tcp-accecn-segmentation: on`，故 aggregate TSO 仍 on。普通 TCP4/TCP6、TX checksum、GSO、GRO 和 UDP segmentation 有效关闭。没有测试 AccECN 激发流量；不宣称声明式 feature bit 与 ethtool CLI 完全等价。
* runner systemd 255，内核 7.0.0-1020-azure。LRO 不支持，Netplan WakeOnLan 不支持，udev 记录并忽略。宿主真实自动事件通过，guest 只确认手工真实 builtin 应用；尚未实测 Incus guest 的自动 udev 生命周期。
* 本次同时做 host 与 guest 声明式配置；O01 的 host-only 已通过，不可将该结论无条件外推为 host-only .link 的独立验收。

## 5. O03 MACVTAP：规范化成功 / 严格透明性不合格

独立 lower veth 与 MACVTAP passthru，默认 veth offload 保留，MACVTAP 自身显式 promisc。字符设备以非 root、所有 capability set 为零且 NoNewPrivs=1 打开；无 VNET_HDR，TUNSETOFFLOAD(0)。一侧为实验 Python fixture，不是产品级 backend；参考侧为 V05 二进制。
* 普通数据面：20 原始帧、16 应用测试全过；native relay/destination L-R 114 帧 / R-L 111 帧，逐帧一致且 checksum 正确；lower ingress 实测 72 对象中 partial 68、oversized 12（分类可能重叠），捕获丢失 0。
* IPv4 分片对：L-R 单播、R-L 单播和 R-L 组播 exact；L-R 组播 **不 exact**：114 B + 98 B 两个原始帧，在 MACVLAN 接收路径转变为 178 B 一个帧。新帧 IPv4/UDP checksum 与 UDP payload 完全正确，原始帧边界却丢失。
* 源码参考：Linux [drivers/net/macvlan.c](https://github.com/torvalds/linux/blob/master/drivers/net/macvlan.c) 的 multicast receive path 调用 ip_check_defrag；本轮实际重组证据独立于源码阅读。
* PROFILE_VERDICT 的 QUALIFIED 限于原先普通数据面门槛。FRAGMENT_VERDICT exact=false 单独记录透明性缺陷，workflow success 表示实验按预期完成，不是 MACVTAP 产品准入。综合判定：O03 不能作为严格透明的通用 Ethernet 接入默认实现。

## 6. 总结与下一阶段建议

O01 是保守且最少产品变化路线；O02 作为宿主部署自动化优先方向，须进一步收敛为 host-only .link 并在真实 Incus host 对照实际 feature，判断 AccECN 子特性是否需要补充。O03 仅保留为成熟内核规范化路径的实验原型，不进入严格透明二层默认方案。不要为修复该问题直接跳转 AF_XDP/XDP；任何替代数据路径必须保留原始帧分界，先做等价验收。

V06 实机前：确认 Incus managed bridge、固定 host_name、真实内核/systemd 版本、veth 生命周期，验收 host-only 与 host-only .link 对照，按同一边界做双端回归。运行期避免 broad 规则；仅管理专用 L2 veth，不更改 UDP 传输链路。不要将不同内核、实际 Incus MAC filtering、真实 Hysteria2 或 ARMv5 dataplane 当成已验证。

## 7. R4 证据索引

R4 最终 7/7 workflow job success，父网络命名空间/链路/路由全部保持不变。机器可读摘要：`o01-o03-r4-evidence.json`（来自 GitHub 完整 job log 中的 JSON event，保留应用/分片/汇总/判定事件；逐帧完整原始日志保存在各自 artifact）。
以下七份 artifact 已确认存在、未过期；GitHub API 返回的 ZIP 摘要（不是本地重新计算），内部含 DIGESTS.sha256、冻结二进制、原始 runtime.log 与构建指纹。保留期 30 天。

| Artifact | ID | GitHub SHA256 |
|---|---|---|
| p07-O01-host-tx-container-gro-49915746486-1 | [17054690624](https://github.com/SiliCAT/hy2-test/actions/runs/49915746486/artifacts/17054690624) | `sha256:2a158adb7498581a3faf0acbc1ec2cbda16f8baf944678a9ae4cfb7b2d5871df` |
| p07-O03-macvtap-49915746486-1 | [17054030760](https://github.com/SiliCAT/hy2-test/actions/runs/49915746486/artifacts/17054030760) | `sha256:3f150f67ac75f4e5f1b85e5cc75b09f3c8c575b4b30b434f8105a9dbbd0342aa` |
| p07-O02-declarative-49915746486-1 | [17053631388](https://github.com/SiliCAT/hy2-test/actions/runs/49915746486/artifacts/17053631388) | `sha256:ce9101658821a8798cdf883c90fc9b87571ee84394d225d286a8e50342bdbdd8` |
| p07-O01-host-tx-49915746486-1 | [17053631061](https://github.com/SiliCAT/hy2-test/actions/runs/49915746486/artifacts/17053631061) | `sha256:9814c518394d43caf4e66cb7ffd4638790e30f78ddb973144b0fc72d975aae87` |
| p07-O01-container-gro-49915746486-1 | [17052144239](https://github.com/SiliCAT/hy2-test/actions/runs/49915746486/artifacts/17052144239) | `sha256:aa3aff6ca456407f4f82656e37a0da2ca22aa8a4d9247ae5912b068781a0eef0` |
| p07-O01-default-49915746486-1 | [17052074253](https://github.com/SiliCAT/hy2-test/actions/runs/49915746486/artifacts/17052074253) | `sha256:ba1b385f4309bb1669499374d37b4613c576fc51da320e742edca519429588d4` |
| p07-O01-both-all-49915746486-1 | [17051709636](https://github.com/SiliCAT/hy2-test/actions/runs/49915746486/artifacts/17051709636) | `sha256:e2324639b0744eae21e49ea7ab82d010b7b00a4111309020405430408ff26e83` |
