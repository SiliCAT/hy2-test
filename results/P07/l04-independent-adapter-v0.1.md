# L04.02 独立 Adapter 功能收尾 v0.1

2026-12-15；L04.02.01–.03 PASS；.04 CLOSED（功能基线冻结）。不宣称生产级稳定性。原研究目标与性能/语言选择边界保持。原 L04.01 [网络配方验收](l04-network-management-v0.1.md)。

## 冻结输入

- 原版 HY2 v2.14.0 / c2b181e0b0e72b077e4b0b7297735af14d1f9929，25170082 B，SHA256 eb4d9a6a29a04a6c6324d7e557db37f8b59a1d634df8afedf7e2ce4e2d8e587c；quic-go v0.65.1-0.20261109005002-2895f039137a。原 ZIP 缺失，实际二进制哈希匹配。
- 新 Python Adapter：commit 3f2aeaba55ce392ffc4d1c93219e00364c4f04ec，prototypes/external-tap/adapter-independent.py，136行，5815 B，Git blob 3d394ff5670ad3bafd82cc155d7a6b043fd41968，SHA256 3e39cb888249cb78ccdfc0ebd5e38c407339c1bc1b9ccc97ddfdb4e62a65bbe2。原 adapter.py blob 54a9d0faed06ec5074db2a87352ff27f1509f641 不变。
- 两独立非特权 Debian 13.8 Incus 容器，同一宿主；Underlay eth1 MTU1350，Overlay br-test/tap0 MTU1500，四份网络配置不变。实例专属 IPv4 使用 networkd drop-in，实验网段 198.18.0.0/30，未连接生产 bridge。安装路径 /usr/local/libexec/hy2-dtq/{hysteria,adapter.py}，配置 /etc/hy2-dtq/config.yaml。实验 TLS 自签名证书严格校验，截止 2026-12-22 07:33:31 UTC；过期须重新签发，私钥/密码不归档。
- 原版默认 QUIC 参数，UDP idle60s，Adapter heartbeat10s/control timeout30s，HELLO/ACK 8B，Ethernet Frame14..1514B。

## L04.02.01 — 准入

双端下载及编译 PASS，原文件及两端 SHA256 相等。每端 root（有 CAP_NET_ADMIN）与 hy2-tap（CapPrm/Eff/Amb=0）成功 TAP_ATTACHED、正常 TERM exit0；nobody 接入 EPERM；root 与 hy2-tap 指定不存在的设备均被程序拒绝，无残留；设备身份及拓扑保持。共10个身份/准入用例。只有普通用户模式具有内核强制防创建保证；特权 root 的 precheck/ioctl TOCTOU 不变。root 完整数据面未测试，OpenWrt/ARM 未测试。证据为会话直接粘贴文本，无独立附件哈希。

## L04.02.02 — 原版 HY2 独立部署

两端安装及版本/hash PASS；无 Overlay 路由冲突；networkd drop-in 设置静态地址且四文件 SHA256 不变；TLS 指纹匹配，strict TLS/auth 连接成功。独立 UDP Echo 64/512/1200/1514 B 各一次完整往返逐字节比较 PASS；原版 UDP 转发路径成立，未直接观察 QUIC 分片。临时监听端口清理通过。客户端 cert.pem owner 曾为推送者数字 UID，建议部署层统一 root:root（未确认已执行）。

## L04.02.03 — 双端完整二层功能

R0 预检仅输出标题便退出，未启动被测进程；静默依赖 Workspace01 jq 是脚本设计缺陷及推测原因，未获得缺 jq 的独立确认。R1 将解析移入容器、增加失败诊断，全部通过。原版 HY2 连接成功；两端 Adapter 以 hy2-tap 运行（UID989，CapPrm/Eff/Amb=0），TAP_ATTACHED/READY/DATA_ENABLED 自行完成，无共享激活文件。正式测试流量在两端 ready 后注入，不宣称任意启动顺序已验收。

| 用例 | 实测结果 |
|---|---|
| A→B RAW | AF_PACKET 自定义 EtherType 0x88B5 广播，1514B 全帧逐字节一致 |
| B→A RAW | 同上，接收过滤 PACKET_OUTGOING |
| ARP、DF Ping | 两端邻居解析通过，IPv4 1500B 各3/3、0%丢包；RTT avg 1.097/1.002ms（仅功能观测） |
| TCP/UDP | 两端各主动一次，1200B echo 往返内容一致 |
| 权限与拓扑 | 运行前后身份、MTU、bridge归属及配置哈希保持；停止后persistent、NO-CARRIER、disabled，端口清理 |
| 最终 | PASS: L04.02.03 BOTH INSTANCES / RC=0 |

| SUMMARY | Client | Server |
|---|---:|---:|
| tx_frames | 28 | 26 |
| rx_frames | 26 | 28 |
| tx_bytes | 16740 | 16596 |
| rx_bytes | 16596 | 16740 |
| hello / ack | 2 / 2 | 2 / 2 |
| peer_changes | 0 | 0 |
| invalid | 0 | 0 |
| unready_drop | 0 | 2 |

双向计数闭合54帧/33336B（每方向只计一次），不等于全部帧逐字节验证；专项 RAW 及 TCP/UDP payload 才直接比较。Server 学习动态回程 UDP peer，期间未变化，不宣称直接观测 SessionID。unready_drop=2 说明控制建立前合法本地帧被主动丢弃，未发送至 HY2，不属于 HY2 传输丢包；类型未记录。保留此策略，不引入缓存/重传。Carrier 只反映本地FD状态。无跨物理宿主、公网、生产 LAN、压力/性能或自动恢复结论。

## L04.02.04 — 证据与复现

- .02 控制台附件 15834 B SHA256 c44d84797a3e40de9c492f7ec63a32f3e3c21d8e7107cba7d6d142cfd1407ba5。
- .03 控制台附件 14223 B SHA256 b8d63c737d8e8747793faa42547c199c8fbb3010c561c684accd2bcab4ce8a88。
- R0 10879 B SHA256 cd66ead10ed1e6548e56f3327f254decf54dd731cf550955d409f069fb5a6cce。
- 原 R1 11545 B SHA256 1764c0733c69d59808c47050f76f6adcd634ac63004b949de610006b31295547，保留本地原文件。
- 公开仓库脚本 [R1 portable](../../scripts/p07-l04.02.03-independent-l2-r1-portable.sh) 11719 B SHA256 51799e8be4421ac61614c631229e74461cabfebc02df6b7952b2e8c1a532d614：仅将两个实例及两个实际 underlay IP 参数化；已做 bash -n，尚未独立实机复跑，不能冒充原R1实测字节。执行前设置 DTQ_CLIENT、DTQ_SERVER、DTQ_UNDERLAY_CLIENT、DTQ_UNDERLAY_SERVER；保持实验 Overlay 198.18.0.1/30、.2/30，其余环境按 L04.02 已验收配方。测试工具仍需 Python3/jq 等。
- 公开仓库不提交完整控制台日志、实际管理/underlay 地址、证书私钥或认证密码。

后续 L04.03 系统服务生命周期（自动重启、正常stop/异常退出、设备保留）；L04.04 独立启动；L04.05 自动恢复。现阶段冻结 Python 参考实现；编译型部署实现可单独讨论，不视为已批准或已验收。
