# P07/V02 — AF_PACKET C 双后端候选准入

2026-12-16 · CLOSED（amd64 Actions 候选准入；不含 V03–V07）

## 1. 基线、修订及边界

- 仓库：SiliCAT/hy2-test；分支 test/p07-af-packet；V01 收尾 HEAD 84798f36a6025962f6fdcace88641be33d404e97。
- 原 TAP 冻结 ref：77be229bbeae0c8f9c5abcf6582852e6d4c1e240；main 冻结 ref：7c1a7fb58140a7ce19677f508f80b17eefa58bb9。
- 实现沿用单文件 `prototypes/external-tap/native/adapter.c`；原 C SHA256 dacf4f8a33e9fec89aa76079fe78a178984d8ef45dfba64881e29900bb6428e0；本轮候选 95ffb8b11a72adc5485084692e7b92e5669c04da2a23369e87b45962bf345c3f。
- 代码提交 118f93cfe07970aa03d69adfe3b2a0f299d0c33d；工作流被测 HEAD 61fd6d2c904bf631d8fceed578549668caeadaa5。
- 协议 v1.0 保持；CLI v1.3（[接口增量](../../docs/p07-adapter-cli-v1.3.md)）。不改 HY2、旧 TAP 分支、构建脚本、其他工作流、不部署实机。

| 改动 | 说明 |
|---|---|
| CLI | 原 --tap 保持显式选择；新增互斥 --interface |
| L2 backend | 一个 fd 进入原 poll，保留 TAP attach/read/write；packet open/recvmsg/sendto/close 附加独立检查 |
| 初始化 | RTM_GETLINK 验证设备，getifaddrs 查无业务口 IP，static MTU 68–1500；禁止 root 和多余初始 capability；按 fd 申请混杂接收 |
| 权限 | UDP bind、复核后 capset/prctl，capget 和 ambient 检查、NoNewPrivs、实际新建协议0 Raw Socket 应 EPERM；成功后才 PACKET_ATTACHED |
| 接收 | 完整元数据、方向检查、AUXDATA、MSG_TRUNC、MTU、VLAN、CSUMNOTREADY、条件 GSO 检查；拒绝帧不无限循环 |
| 发送 | 固定 ifindex、完整帧提交；EAGAIN/ENOBUFS 丢弃，短写及其他不可恢复错误失败退出 |
| 运行 | 1秒只读复核接口；60秒及退出读取累计 packet stats，失败 null；保留原协议计数、TAP JSON 字段（源码核对） |
| 实验 | 独立 Python 门禁、fresh netns runner、单独 V02 workflow；复用冻结 musl amd64 build 脚本 |

V02 选用周期 RTM_GETLINK + getifaddrs，而不是引入异步 Netlink 订阅线程。此选择提供简单的故障检测，非原子身份/配置保证；接口必须由部署层保持稳定。未测低资源开销。共享 UDP IO 及原 TAP 错误语义未变。业务口无 L3 地址由实现检查，详细路由、宿主 peer、过滤与 offload 准入仍归部署。

## 2. 实测身份与独立审核

| 项目 | 值 |
|---|---|
| Actions | [Run 49813516328 / attempt 1](https://github.com/SiliCAT/hy2-test/actions/runs/49813516328) |
| Job | 153476605034，所有步骤 success |
| 系统 | Ubuntu 24.04 amd64，Linux 7.0.0-1018-aws |
| 工具链 | GCC 13.3.0；musl 1.2.4-2；Linux UAPI 6.8.0-155.155；binutils 2.42 |
| 编译 | C11, -Os, -static, -Wall -Wextra -Wpedantic -Werror, strip；复用旧构建脚本 |
| ELF | amd64 ELF64、59040 B；无 INTERP/NEEDED/DYNAMIC |
| ELF SHA256 | 34941812ff433cd832c3bd98a14e391b97b03beb6c32c30fb017517bb48189ef |
| Artifact | [17006479967](https://github.com/SiliCAT/hy2-test/actions/runs/49813516328/artifacts/17006479967)，42149 B ZIP，30日保留 |
| ZIP SHA256 | 45fbd83691fc33c38ce7d96fadc4bc94443f5b2e3867c2a0195cb3cc68b16c12 |

独立下载 ZIP，CRC 全部通过（16 个成员），已核对 ZIP 长度与 SHA256、dist/SHA256SUMS、ELF 长度/类型/哈希/无动态段、ci.txt 中 commit/run/attempt、verdict 三项 success，source-SHA256SUMS 与本地及远程固定源码一致。四个短帧 SHA256 根据测试构造和记录 peer MAC 独立复算一致。不发布 Release，不替换生产二进制；原工作流 Artifact 过期后可从固定 commit 重跑，不承诺工具链环境逐字节可复现。

| 源文件 | SHA256 |
|---|---|
| adapter.c | 95ffb8b11a72adc5485084692e7b92e5669c04da2a23369e87b45962bf345c3f |
| scripts/p07-v02-af-packet.py | edc08b79d441961557554be9e75e9226040da0c720c122c2a72dfba86274277e |
| scripts/p07-v02-af-packet-run.sh | 95eee0774139a37b677b7eb5067c09d39ca4ceaab38212521b7c06c003f59f12 |
| scripts/p07-native-build-amd64.sh（未改） | 13e0f615ff93a5aa7c6a9df4b16150ee76e8fb05ffae03147c08dbf921f8f8c0 |
| .github/workflows/p07-v02-af-packet.yml | ad43a5b034ff440b2683cd753a6d4936bc652c6ea032f4e4c618825a81ce30f2 |

## 3. 证据与判定

### V02.01 — 编译及 CLI

原构建脚本 26 项 CLI 检查全部 PASS；新增 40 项检查 PASS（包含 --help、正例语法到达运行阶段 exit1、重复/非法/混合/缺项/端点不合法 exit2、两种后端及两角色原端点形式与换序）。正例缺设备或权限故意返回1，不将其宣称为启动成功。真实 packet 启动由后续独立验收。

### V02.02 — 附着、准入及初始化失败清理

隔离 netns 起始只有 lo，veth pair 两端1500，禁用本 namespace IPv6 地址自动配置；仅专用 veth 两端关 tx/tso/gso/gro。测试用户 UID999/GID986，setpriv 定向 NET_RAW，非 root；分角色使用显式独立 loopback UDP 地址 (127.0.0.2 / 127.0.0.1) 模拟 peer，不引入第二 Adapter 或 HY2。以下 11 项均 exit1、没有 PACKET_ATTACHED、混杂引用回到初始值。

| 用例 | 诊断 |
|---|---|
| 无 NET_RAW；root | Operation not permitted |
| 接口不存在 | No such device |
| lo；bridge；被桥接的 veth | Invalid argument |
| veth DOWN；peer carrier 丢失 | Network is down |
| MTU1600 | Invalid argument |
| 业务口配置 IPv4 | Address in use |
| UDP 端口占用 | bind UDP: Address in use |

被 enslave 场景的混杂初值为1，其它场景为0；均不改变初值。UDP bind 失败发生于 packet attach 后，验证已申请的 membership 随关闭回收；占用 socket 释放后可重新 bind。此阶段未覆盖 TAP 类型误传或 IPv6 地址准入的实际负例（代码检查），后续补足。

### V02.03 — 权限收缩、独立角色短帧 smoke

| 状态 | 两个角色实测 |
|---|---|
| Uid/Gid | 999/986 |
| CapEff / CapPrm / CapInh / CapAmb | 0 |
| CapBnd | 0x2000（NET_RAW，非0） |
| NoNewPrivs | 1 |
| PACKET_ATTACHED | ifindex3，MTU1500，ignore_outgoing=true，promiscuous=true |
| READY / DATA_ENABLED | 各1次；HELLO/ACK 原字节 |
| 新 Raw Socket | 候选内置失败即拒绝启动的 EPERM 实际检查通过 |
| 正向/反向 | 每角色各1帧、64B，原完整字节相等 |
| 无自回送 smoke | 各观察350ms无额外UDP业务包；退出计数仅1/1 |
| SUMMARY | tx_frames=rx_frames=1, tx_bytes=rx_bytes=64, hello=ack=1, invalid=unready_drop=0；全部新增异常丢弃计数0，kernel_rx_packets=1/kernel_rx_drops=0 |
| 退出 | server SIGTERM、client SIGINT 均0；promiscuity 1→0，UDP local endpoint 可重绑 |

在真实 veth 对端以 AF_PACKET 构造普通 0x88b5 EtherType 的64B帧；L2→UDP 为广播，UDP→L2 为已知 peer MAC 单播。不是实际 TCP、UDP 或满 MTU 业务。四项逐帧独立重算：

| 角色 | 方向 | 字节 | SHA256 |
|---|---|---:|---|
| server | L2→UDP | 64 | b7a7b14492910e094e3a5b7121cf20a8121f0b3ed0bff957c1729145511eb6c2 |
| server | UDP→L2 | 64 | fc62321408e0c283509d2bf74511b0889d6b498c3304f96f90605ad4fce18f61 |
| client | L2→UDP | 64 | 8af869e50ef132663a97ad6b7982297d7ab2bdba4765f081997e988eb5d9b24d |
| client | UDP→L2 | 64 | 47fa6302baef3539ce863bd1933473e3d6870eb42c715d9eb342f8253956963b |

### V02.04 — 运行异常与回收

分别重新启动已附着 server（权限状态同上），在尚未建立业务会话时单独改变 MTU1500→1350、关闭 peer carrier、为业务口新增 IPv4。三项均在约1秒后由 packet link recheck 失败退出1，tx/rx=0，混杂回到0，UDP 端口重新绑定成功。每次恢复原设置后下一实例重新附着成功。这不是实际 systemd 自动重启的验证。结束删除隔离 veth pair，仅余 lo；外部 namespace identity、link/MTU、main route、IPv4 ephemeral port range 不变，`PARENT_NAMESPACE_UNCHANGED rc=0`。V02.01–04 全部 PASS，`V02_VERDICT=PASS`。

## 4. 未覆盖范围及下一断点

- V02 仅判定最小 C 后端实现与 amd64 准入，不宣称 TAP 数据面回归通过。V03 先复用旧 TAP 测试，后验收 TAP↔TAP、AF_PACKET↔TAP、TAP↔AF_PACKET、AF_PACKET↔AF_PACKET 的实际控制/数据互操作、来源与会话门控。
- V04 继续尺寸/MTU/VLAN/截断/Offload/GSO/控制帧/用户态出站过滤回退等，验证有效 UAPI/内核特性（GSO_TCP 条件编译、其计数0不代表已覆盖）；内核统计60秒累积及不可用路径未实测，接口删除/重建、IPv6及 TAP 类型负例也留专项。四帧 smoke 不能推定 1514B 满帧、各种真实 TCP/UDP checksum 或高负载正确。
- V05 多架构，V06 实际 Incus 非特权容器、systemd、宿主 peer offload 及 1500 L2 验收；V07 公网 HY2 单通道与两后端对照。未开始；没有性能结论或生产准入。
- V02 未动上游 HY2、原 TAP 分支或 main。V01 的 Offload 结论不更改；尚未找到最小 offload 关闭组合。当前候选不得直接替换现网。

**V02 CLOSED；下一断点 V03 / NOT STARTED。**
