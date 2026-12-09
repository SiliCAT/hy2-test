# B07 实机产物准入与 P00 结项记录

日期：2026-12-09。依据用户提交的 07:29:27Z 预检完整输出及随后宿主机只读调查。公开摘要不含实际管理地址。执行脚本 commit 8f2d750e1534e84ecc27a04a90f070e04a0f00f5。

| ID | 结论 | 证据 |
|---|---|---|
| B07.01 | PASS | 目标 amd64 容器运行中；环境身份及基础参数补录 |
| B07.02 | PASS | 第五轮 ZIP/tar/17 内部文件、两架构 hash、推送后 amd64 hash 均通过 |
| B07.03 | PASS | UID/GID 65534 version/help；Guest cleanup PASS；exit 0 |
| B07.04 | 完成（环境记录/决策） | 容器与宿主资源调查；用户确认专用测试床不设置额外资源保护 |
| B07.05 | PASS（初始功能范围确认） | 按校准研究目标冻结首轮输入；性能目标移出当前项目 |

## 环境实测

Incus 6.0.7；Debian 13.8；Linux 6.12.118+deb13-amd64；x86_64；AMD Ryzen 7 7735HS；16 可见逻辑 CPU。镜像 fingerprint 31936882c041e1996e5cc13c7705eb8273c0d6c53668c8d0c7a34a10894bf4d4。default profile；security.privileged/nesting/guestapi、linux.kernel_modules 和各 limits 字段为 null，raw.lxc_present=false（未显式设置，不将 null 等同于确定的默认值）；cloud-init done，无错误、无待重启标记。CapEff 000001ffffffffff，NoNewPrivs 0，Seccomp 2 / filters 1。server_os/version 未返回，不伪造。

宿主与容器 MemTotal 均 4012136 kB，MemAvailable 分别 3317160 / 3994518 kB；SwapTotal/Free 均 2006012 kB。宿主 load 0.00/0.00/0.00；CPU/Memory PSI some/full avg10/60/300 全 0；IO some/full 0.97/0.24/0.05。非同步快照，不代表长期压力。容器 rmem/wmem default/max 均 212992 B，udp_rmem_min/udp_wmem_min 4096 B，udp_mem unavailable；lo MTU 65536、两现有 NIC 1500/1350。E02 实验链路计划独立 veth MTU 1500，不使用现有管理网络。

| cgroup 指标 | /sys/fs/cgroup/.lxc | /sys/fs/cgroup |
|---|---:|---:|
| memory.current (B) | 7442432 | 27680768 |
| memory.peak (B) | 37761024 | 64122880 |
| cpu.stat usage_usec | 1974934 | 3617231 |
| memory.max / high / swap.max | max | max |
| cpu.max | unavailable | max 100000 |
| cpuset.cpus.effective | unavailable | 0-15 |
| pids.current | 2 | 10 |
| memory.events oom/oom_kill | 0/0 | 0/0 |

采样进程 self cgroup 0::/.lxc，PID 已在对应 cgroup.procs 验证。该层级并非自动等于实验专属 cgroup；可见祖先不包含所有宿主侧层级。历史 peak 和累计 CPU 不当作单次实验消耗。

## 产物身份

Run 48249904501 / Artifact 16258009559，research_commit c3b3d3acf1a44b91a630d28f362d40534cf20096。实机 SHA256 eb4d9a6a29a04a6c6324d7e557db37f8b59a1d634df8afedf7e2ce4e2d8e587c。version v2.14.0 / release / BuildDate 2026-12-09T07:12:20Z / Go 1.26.12 linux/amd64 / commit c2b181e0b0e72b077e4b0b7297735af14d1f9929 / quic-go v0.65.1-0.20261109005002-2895f039137a。help 正常，临时目录清理确认，无系统服务安装。ARM64 仅包内验证，非实机通过。

## 最终决策

用户明确：IncusD VM 专用于测试床，目前无其他任务计划，不需要任何额外资源保护。本项目唯一目标是二层 TAP 实现，效率及节省资源留给下一项目。不实施此前提出的 1 GiB 硬限额、768 MiB 停止水位、宿主 1 GiB 水位或 CPU 配额；保持原环境，不调整 socket buffer。该决定不是声称宿主资源无限。普通用例超时、网络隔离及清理仍保留。初始 T01/T02/T04 采用现有功能参数，见 [实验基线](../../docs/experiment-baseline.md)。T03/T09/T10 性能/压力研究延后；新增 P07 最小 TAP 实现阶段，详见 [研究计划](../../docs/research-plan.md)。

P00：PASS，准予进入 P01。此结论不是 Datagram 功能或 TAP 已实现的声明。TAP 设备访问能力及实际端到端收发仍待验证；没有调整 Incus 实例配置，也没有修改 B01–B06 构建体系或 B07 已实测脚本。
