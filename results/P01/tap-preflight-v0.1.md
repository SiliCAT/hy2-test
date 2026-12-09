# P01.01 TAP 基础设施专项实测记录

日期：2026-12-09。测试脚本 commit ed4c03b6fc06c8f8e1c99cebf1d0755f62e9edde；来源：研究者提交的完整实机控制台输出。目标为 E00/B07 已验收的 Linux amd64 非特权 Incus 容器。脚本在容器内以 root 执行；未增加宿主设备或实例配置。

| 项目 | 实测结果 |
|---|---|
| Shell 语法 | PASS |
| Kernel | Linux 6.12.118+deb13-amd64 x86_64 |
| /dev/net/tun | 字符设备 10:200，0666，nobody:nogroup |
| TUNSETIFF IFF_TAP / IFF_NO_PI | PASS |
| Linux Bridge attachment | PASS |
| veth → bridge → TAP read | 1514 B exact PASS |
| TAP write → bridge → veth | 1514 B exact PASS |
| TAP descriptor lifecycle | PASS |
| Namespace cleanup | PASS |
| Exit code | 0 |

隔离 namespace 内通过 AF_PACKET 与真实 TAP fd 交换实验 EtherType 0x88b5 的广播 Ethernet Frame；两个方向逐字节比较。关闭非持久 TAP fd 后确认 tap0 不再存在；删除 namespace 后检查挂载路径不存在。没有接入现有管理网卡，没有配置 IP 或使用 Hysteria。

**P01.01：PASS。** 原环境足以完成该项 TAP 预检，无需新增资源限制、设备映射、nesting 或 privileged 设置。普通用户直接创建 TAP、未来实际 Adapter 运行身份、HY2 端到端帧传输仍未验收。该结论不等于 P07 通过。
