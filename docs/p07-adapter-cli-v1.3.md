# Adapter CLI v1.3 — TAP / AF_PACKET 可选后端

2026-12-16 · P07 V02 amd64 工作流候选；协议仍为 v1.0。本规范是 [v1.2](p07-adapter-cli-v1.2.md) 的最小增量，仅适用于 AF_PACKET 实验分支。原 TAP 分支和已交付候选不变。详见 [设计 v0.1](p07-af-packet-design-v0.1.md) 和 [V02 实测记录](../results/P07/v02-af-packet-candidate-v0.1.md)。

## CLI

保持全部原参数形式，不新增隐式默认设备。必须显式指定且只能指定一个 L2 后端。

| 参数 | 后端 | 设备责任 |
|---|---|---|
| `--tap NAME` | 持久 TAP | 部署层预建并赋予所有者，与 v1.2 相同 |
| `--interface NAME` | AF_PACKET / SOCK_RAW | 部署层提供独立、已 UP 且有 carrier 的未编号 veth |

```bash
hy2-adapter client --tap tap0 --port 19002
hy2-adapter server --tap tap0 --port 19003
hy2-adapter client --interface l2uplink0 --port 19002
hy2-adapter server --interface l2uplink0 --port 19003

# RFC 5737 示例：不同 namespace/容器的 UDP 专用互联地址
hy2-adapter client --interface l2uplink0 --bind 192.0.2.12:0 --peer 192.0.2.10:19002
hy2-adapter server --interface l2uplink0 --bind 198.51.100.12:19003 --allow-source 198.51.100.10
```

同样支持原 TAP 显式地址形式。参数互斥、重复、角色、IPv4/端口语法和退出码保持 v1.2，`--help` 增加三行说明。语法错误 2，系统错误 1，正常信号退出 0。无设备不自动创建；不猜测接口类型、不回退到另一个后端。

## packet 后端行为

- 启动用户为非 root，初始有效能力必须含 CAP_NET_RAW，effective/permitted/inheritable 不得含其他能力。通过只读 RTM_GETLINK 确认 veth、ARPHRD_ETHER、无 master、UP、有 carrier、MTU 68–1500。通过 getifaddrs 核对无 IPv4/IPv6；部署层另核对路由、传输口和有效 offload。禁止用业务 veth 承担 UDP 传输。IPv6业务还有最小MTU要求。
- 一个非阻塞/CLOEXEC 的 AF_PACKET socket，协议0创建，启用 AUXDATA、IGNORE_OUTGOING，绑定目标 ifindex+ETH_P_ALL，socket 专有 PROMISC membership。旧内核明确不支持 IGNORE_OUTGOING 时采用逐包方向过滤；任意模式都丢弃 PACKET_OUTGOING。其他设置失败时退出。没有全局 promisc 写入。
- UDP bind 成功且接口复核后清空 CapEff/CapPrm/CapInh/CapAmb，设置并检查 NoNewPrivs，实际再创建协议0 Raw Socket 必须被 EPERM 拒绝才发布 PACKET_ATTACHED。不清空 bounding set，也不将已打开的 socket 视作强隔离沙箱。
- RX 获得 sockaddr_ll、辅助信息和完整字节；拒绝无效方向或元数据、截断、未完成校验和、可识别的 GSO（取决于编译头文件和运行内核）、VLAN、过长；短于14B使用原 invalid 语义。TX 固定 ifindex、拒绝超 MTU/带 tag 帧，不补写或修复校验和。veth 闲时或发送拥塞按设计处理；共享 UDP 路径不改为非阻塞。
- 定期约1秒只读复核名称、ifindex、MTU、carrier、设备种类/master、IP配置。运行变化导致失败退出；无热切换。getifaddrs/netlink 的查询和 libc 分配开销尚未在低资源架构测定，非实时硬截止探针。部署责任仍是保持接口稳定、禁用已知不兼容 offload。
- JSON 事件 READY、DATA_ENABLED、PEER_CHANGED 与原角色/协议语义相同；TAP 继续 TAP_ATTACHED 和原 SUMMARY 字段。packet 使用 PACKET_ATTACHED（interface、ifindex、mtu、ignore_outgoing、promiscuous、capabilities_dropped、no_new_privs、bind）。SUMMARY 新增 l2_outgoing_drop、l2_metadata_drop、l2_truncated_drop、l2_oversize_drop、l2_checksum_drop、l2_gso_drop、l2_vlan_drop、l2_tx_congestion_drop、l2_kernel_rx_packets、l2_kernel_rx_drops。内核统计每60秒及退出读取，64位累加，读取异常为 null 而非虚假的0。退出前关闭 socket，释放 membership。
- 原 DTQTAP01 / DTQACK01、控制心跳10s/超时30s、UDP帧14–1514B及来源/会话门控不变。packet 额外限制本地静态MTU+14，首版未标记帧，不新增协议或协商。

V02 已在 amd64 Actions 以单候选+模拟 UDP peer 验证 CLI、附着/权限、短帧双向、正常信号和异常退出；TAP 数据面及四种组合属于 V03，完整 MTU/Offload/异常边界属于 V04，多架构 V05，实际 Incus/Systemd V06，公网单通道 V07。不能把 V02 的候选用于未验证的生产二层拓扑。
