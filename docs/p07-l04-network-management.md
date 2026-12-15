# L04.01.01 系统管理 TAP / Bridge：源码及配置机制研究 v0.1

2026-12-15。状态：SRC / 配置候选，未实施、未实机验收。前置 [L04.00](../results/P07/l04-environment-qualification-v0.1.md) 基础环境 PASS。

## 路线比较

iproute2 已实测可创建/删除 Persistent TAP，适合作为通用命令基准；其本身没有跨启动配置重建。oneshot 可调用 iproute2，但需要自行实现幂等、顺序与清理。Debian 的 systemd-networkd 原生支持 TAP、Bridge、端口归属、MTU 及使用者授权，优先验证。Netplan 公开 YAML tunnel mode 不包含通用 TAP；继续保留现有 eth0/eth1 的 cloud-init/Netplan 配置，不将 gretap 当普通 TAP。OpenWrt 未来可采用不同系统管理层，不绑定 Adapter 到 networkd。

## 源码及关键参数

上游 systemd v257 src/network/netdev/tuntap.c 的 netdev_create_tuntap 使用 TUNSETIFF、可选 TUNSETOWNER/TUNSETGROUP、TUNSETPERSIST=1；KeepCarrier 控制 fd 保留，并不控制 persist。本地 257.13 Debian 补丁版本尚待运行验证。

- KeepCarrier=no：不由 networkd 占用 TAP 数据队列；保持 L02 已验收的单队列及真实本地 carrier 语义。不能用 carrier 代替端到端控制状态。
- PacketInfo=no、VNetHeader=no、MultiQueue=no：保持冻结 Adapter ABI。
- TAP MTUBytes 与 MACAddress 在 .netdev 中不受支持，应放在对应 .network 的 [Link]。
- ConfigureWithoutCarrier=yes、IgnoreCarrierLoss=yes：在 Adapter 未启动或退出时也配置/保留网络；RequiredForOnline=no：实验 Overlay 不阻塞系统 wait-online。静态 IPv4、无 DHCP、RA、IPv6 link-local。
- [Tap] User= 可授权固定本地服务用户，待 L04.01.03 实测；不要给 Adapter CAP_NET_ADMIN。非 root + 无 capability 的缺设备负向用例验证不能自行创建，不能仅凭配置宣称 attach-only 已通过。
- .netdev 创建设备，.network 配置设备。删除配置文件并 reload 不保证现存虚拟设备消失，清理须显式验证。

## 候选四文件（未部署）

在 /etc/systemd/network 下新增精确匹配实验 tap0 / br-test 的两个 .netdev、两个 .network。不覆盖 /run/systemd/network 下现有 Netplan 产物；先核查有效匹配与服务状态。两端 Bridge/TAP MTU1500，Bridge STP=no 仅限隔离单链路实验，不接入 eth0/eth1 或生产 Bridge。测试 IPv4 仅配置在 br-test，使用预先确认不冲突的独立地址，不设默认路由或转发规则。

L04.01.02 只验证设备创建、类型/MTU/persist/端口归属、管理UP、无 fd 的 carrier、原有网络未改变；L04.01.03 验证固定普通用户接入和缺设备/错误用户拒绝；L04.01.04 比较 fd 开关前后身份、carrier 与 Bridge 配置；L04.01.05 重启实例后自动重建（不要求 ifindex 跨启动不变）；L04.01.06 冻结配置。先确认 networkd 状态和现有匹配；不先改 Adapter 或启动 HY2。

参考：
- https://manpages.debian.org/trixie/systemd/systemd.netdev.5.en.html
- https://manpages.debian.org/trixie/systemd/systemd.network.5.en.html
- https://github.com/systemd/systemd/blob/v257/src/network/netdev/tuntap.c
- https://netplan.readthedocs.io/en/1.1/netplan-yaml/

## 实机结论（2026-12-15）

上述候选已在双端完成 L04.01.02–.05，.06配置冻结；见 [实测收尾](../results/P07/l04-network-management-v0.1.md)。本地 cloud-init 实际直接生成 networkd 文件，并非 Netplan 运行时产物。已验收配方无静态 Overlay IP。后续支持 root/non-root 的同一 Adapter，系统管理机制按发行版独立选用。
