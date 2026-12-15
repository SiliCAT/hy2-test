# DTQ Adapter 接口与行为规范 v1.0（Python 参考基线）

2026-12-15，R01–R03 已验收，冻结现有行为。版本1表示现有控制标识与帧业务契约，不代表新程序发布，不改变线上字节。参考源码 prototypes/external-tap/adapter-independent.py，Git blob 3d394ff5670ad3bafd82cc155d7a6b043fd41968，136行/5815B，SHA256 3e39cb888249cb78ccdfc0ebd5e38c407339c1bc1b9ccc97ddfdb4e62a65bbe2。编译型实现尚未批准具体语言、尚未实现。

## 1. 职责边界
- 系统部署层创建和拥有Persistent TAP/Bridge、MTU、地址、权限和服务管理；Adapter仅接入已有设备并在退出时关闭FD，不创建、删除、改MTU、改carrier、改路由或管理HY2。
- 参考 CLI: adapter client|server --tap NAME（默认tap0，ASCII 1..15字节）。先检查名称、ifindex、admin UP，再TUNSETIFF(IFF_TAP|IFF_NO_PI)、TUNGETIFF检查实际名称、ifindex、TAP类型、persistent、非multi_queue、非vnet_hdr。采用目标Linux UAPI结构体及常量移植，不沿用amd64硬编码ifreq/ioctl布局。NO_PI通过请求约束，不能把重叠的TUNGETIFF flag单独当作证明。
- 支持root/non-root；非root依靠系统设置的TAP owner及设备访问权限，不需要CAP_NET_ADMIN。特权root在precheck/ioctl之间存在竞态，并非绝对原子attach-only。root完整数据面和OpenWrt/ARM仍待验收。
- FD附着与控制READY不同；本地carrier不是远端存活指示。正式服务重启策略由systemd/procd实现，Adapter不自带守护/重启。

## 2. 本地UDP与控制协议
- IPv4 loopback 127.0.0.1；Client bind19001，固定peer19002；Server bind19003，初始peer未知。官方HY2 UDP forwarding listen127.0.0.1:19002 remote127.0.0.1:19003 timeout60s，Server实际回程源端口动态。Adapter不调用HY2私有API、不链接HY2、不处理QUIC/TLS。官方v2.14.0双端与同版本自编译混合已验证；不承诺任意上游版本。
- 单UDP数据报承载单完整无FCS Ethernet Frame或8字节控制标记。HELLO ASCII DTQTAP01，ACK ASCII DTQACK01；无额外头部、MTU协商、会话编号、重传、重排或缓存。长度14..1514B为候选数据帧，按长度准入，不校验EtherType或帧内容。非控制的短报文拒绝。
- Client启动后立即尝试HELLO，后续间隔10s（单调时钟，非精确实时周期）；只接受固定peer的ACK并刷新last_control。Server接受127.0.0.1来源HELLO，学习/更新完整IP:port、记录PEER_CHANGED（已有peer且变化时），回复ACK并刷新last_control。首次合法控制后记录READY、DATA_ENABLED。Server没有主动HELLO定时器。
- 已ready后只接受当前peer的合法长度数据。控制未建立的入站、非当前peer数据、错误控制、超限/过短数据归invalid；未ready时本地合法帧主动丢弃归unready_drop，不缓存、不重放。本地长度不合法也归invalid。业务数据不能刷新控制计时。
- last_control初始化于成功bind后；30s没有有效控制即退出非零（参考正常超时exit1）；SIGTERM/SIGINT正常退出0，关闭FD。参考select周期.25s；33s是R03.I测试轮询观测，不是阈值。短写及系统调用失败不可假装成功。控制源信任仅loopback/peer策略，没有进程级认证、防重放或加密；由部署隔离与HY2承担外部安全。
- MTU由系统部署层决定，推荐两端及拓扑一致。14..1514B是固定长度准入范围而非固定帧长；无完整1500 MTU VLAN/QinQ/Jumbo承诺。已测1280、1400、1500及非对称共同MTU，不承诺非对称大帧或运行时调整无中断。

## 3. 运行日志和计数
JSON line event、role；TAP_ATTACHED(tap,ifindex,bind)、READY(peer)、DATA_ENABLED、PEER_CHANGED(old,new)、SUMMARY。peer/bind数组为IP字符串与端口数字。SUMMARY包含tx_frames/rx_frames/tx_bytes/rx_bytes、hello/ack、peer_changes、invalid、unready_drop。tx计TAP→UDP成功send，rx计UDP→TAP成功write；控制消息不计业务帧，Client hello发送/ack接收，Server hello接收/ack发送。正常退出和控制超时均应输出SUMMARY（参考在FD成功打开后finally输出；早期参数/设备失败不保证SUMMARY）。未来移植须兼容验收所需事件与计数，不要求复刻Python traceback。计数建议uint64；系统调用中断与异常处置须专项审查，不改变已验收正常语义。

## 4. 验收证据与边界
- L04.01/02 网络设备/权限/独立完整L2，R01官方替换，R02独立启动和显式恢复，R03.I脱离HY2的接口测试，R03.M部署MTU。
- 详见 results/P07/{l04-network-management-v0.1,l04-independent-adapter-v0.1,r01-official-hy2-v0.1,r02-startup-v0.1,r03-interface-v0.1,r03-mtu-v0.1}.md。
- R03.I 完整入站13/14/64/1514/1515边界；出站64/1514；已ready无控制时仍有9帧通过后自然exit1；错误peer及Server定向peer更新。没有证明所有边界的出站注入、所有故障/任意时序。
- 现有Python验收工具尚硬编码参考程序及哈希，编译阶段应参数化被测产物及启动命令，保留原验收证据。计划混合Python/native两方向、native/native、完整MTU/状态/权限回归。日志格式和退出状态是可观测契约。
- 编译型交付要求单一musl静态ELF，无Python/外部语言运行时或动态共享库，不依赖自编译HY2，不绑定systemd/procd；先amd64功能等价，再评估arm64/armv5交叉构建及真实OpenWrt目标。目标ABI、静态链接、设备支持、资源占用须实际审核。不扩大为性能优化或协议新增功能。L04.03–05正式服务生命周期、独立部署启动和自动恢复仍待完成。
