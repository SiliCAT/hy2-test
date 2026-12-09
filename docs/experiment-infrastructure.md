# E00 网络实验基础设施验收（公开摘要）

依据《HY2-DTQ 网络实验基础设施规范与实测验收底本 v0.1》，实测日期 2026-12-09。原底本由研究者保留；此处不包含实际管理网络配置和主机标识。

## 基线

Debian 13.8 amd64 非特权 Incus 容器，宿主 Linux 6.12.118+deb13-amd64，原生安全配置，不启用 nesting，不设置 raw.lxc 或额外设备。独立 veth 两端分别位于两个 Network Namespace，MTU 1500，无默认路由。实验网络使用 10.200.0.0/24。故障注入仅针对临时实验链路。

| E00 | 判定 |
|---|---|
| A | PASS：USER_NS、NET_NS、PACKET、NET_SCHED 内建；veth、sch_netem、sch_tbf 模块存在且已加载 |
| B | PASS：部署及重启后 cloud-init done，实验软件包齐全 |
| C | PASS：veth、MTU、netem、TBF 配置 |
| D | PASS（替代方案）：ip netns add/del + nsenter --net |
| E | PASS：独立 veth 双端点 UDP 512 B 各方向完整交付、ICMP 延迟校准 |
| F | PASS：pidstat、/proc、ss、loopback tcpdump、cgroup 指标可读 |

ip netns exec 与 ip -n 均实测失败：mount of /sys failed: Operation not permitted。统一使用 nsenter --net=/run/netns/<name> -- <command>，保留原 Mount Namespace；网络统计优先 Netlink，不依赖 /sys/class/net 的目标视图。

原生 veth RTT A→B 0.045 ms、B→A 0.038 ms；单端 netem 10 ms 时 10.060 ms；双端各 10 ms 时 20.083/20.065 ms（每组五次，低负载）。扣除基准后偏差低于 0.2%，不可外推至高负载。

Python UDP loopback 约 10 秒完成 88,200 次完整性校验，程序主动 sleep；三次 pidstat 平均 CPU 11.67%，RSS 10,428 KiB；不是正式 A00 性能上限。tcpdump 捕获 4 个 512 B 数据报，抓包内核丢弃 0。cgroup 指标范围仍需核实；历史 memory.peak 不作为该负载峰值。

待专项校准：TBF 实际限速、随机丢包、乱序、Path MTU、独立 namespace veth 抓包、高 PPS 双向持续流量。宿主冷启动模块加载、镜像 fingerprint、Incus 版本及资源保护水位待补录。

E00 准入只覆盖基础设施功能，不构成 Hysteria 2、sing-quic 或 ARM 性能通过。通用 cloud-init 生命周期研究另行维护；初始化阶段禁止自动重启，外部控制端检查重启需求后管理生命周期。
