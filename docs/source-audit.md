# HY2 Datagram Transport 源码审核底本 v0.1

阶段：P00.01；审核日期 2026-12-09。状态：SRC 静态审核完成（本次核心 UDP 路径范围）；未运行上游单元测试或网络实验。上游源码未修改。

## 1. 固定来源

- Hysteria 2: [app/v2.14.0 / c2b181e0b0e72b077e4b0b7297735af14d1f9929](https://github.com/HyNetworks/hysteria/tree/c2b181e0b0e72b077e4b0b7297735af14d1f9929)。
- sing-quic: [6fa4bb84d0bd9effe171a6d93efc3470d1daf852](https://github.com/SagerNet/sing-quic/tree/6fa4bb84d0bd9effe171a6d93efc3470d1daf852)。
- sing-quic 声明依赖 [sing v0.9.0-beta.4 的 LRU 实现](https://github.com/SagerNet/sing/blob/v0.9.0-beta.4/common/cache/lrucache.go)；其最终模块解析与校验值待构建阶段确认。

术语：SRC 为固定源码证据；HYP 为待验证推断；TEST 只能由实际运行产生。本文件不将预期实验结果标成 TEST。

## 2. Hysteria 2 原版 UDP 路径

| 层 | SRC 行为 | 来源 |
|---|---|---|
| App forwarding | 本地 UDP 源地址/端口映射 Session；4096 B 接收缓冲；默认 60 s timeout，每秒清理；独立反向 goroutine；Feed 错误不向本地 UDP 调用者返回 | [udp.go](https://github.com/HyNetworks/hysteria/blob/c2b181e0b0e72b077e4b0b7297735af14d1f9929/app/internal/forwarding/udp.go) |
| Core Client | Client.UDP() 返回 HyUDPConn，Send(data,addr)、Receive()、Close()；单 Session Send 使用共享 SendBuf/SendMsg，明确非线程安全 | [client.go](https://github.com/HyNetworks/hysteria/blob/c2b181e0b0e72b077e4b0b7297735af14d1f9929/core/client/client.go), [udp.go](https://github.com/HyNetworks/hysteria/blob/c2b181e0b0e72b077e4b0b7297735af14d1f9929/core/client/udp.go) |
| Client RX | 每个 Session 1024 个 UDPMessage（重组之前）；满时非阻塞丢弃；未知 Session 忽略；Receive 内部串行重组 | 同上 |
| Server | 每 QUIC 连接一个 UDP Session Manager；按 SessionID 惰性创建；首个完整消息及 Hook 完成后创建 outbound UDP；每 Session 一个反向接收 loop；Feed 错误被忽略 | [server/udp.go](https://github.com/HyNetworks/hysteria/blob/c2b181e0b0e72b077e4b0b7297735af14d1f9929/core/server/udp.go) |
| Server idle | 默认 60 s，配置范围 2–600 s，每秒扫描一次；收到片段和从 outbound UDP 读到数据均刷新 Last；客户端本地对象与服务端回收状态并非同一状态机 | [server/config.go](https://github.com/HyNetworks/hysteria/blob/c2b181e0b0e72b077e4b0b7297735af14d1f9929/core/server/config.go), server/udp.go |
| Reconnect | NewReconnectableClient 包装 TCP()/UDP() 新建调用；遇 ClosedError 将底层 client 置空，下一次调用再连接；既有 HyUDPConn 不被自动替换 | [reconnect.go](https://github.com/HyNetworks/hysteria/blob/c2b181e0b0e72b077e4b0b7297735af14d1f9929/core/client/reconnect.go) |

App forwarding 与 Core API 的测量边界不同，不可把 App socket 或转发层错误归为 Core 错误。固定同一个本地源 socket，避免无意创建多个 Session。服务端地址以实际合成实验端点为准。

### 2.1 分片与边界

协议头 H = 8 + QUIC varint(length(addr)) 的字节数 + addr 的字节数，之后才是数据。详见 [protocol/proxy.go](https://github.com/HyNetworks/hysteria/blob/c2b181e0b0e72b077e4b0b7297735af14d1f9929/core/internal/protocol/proxy.go)。

- SRC-H01：客户端及服务端先试整包发送；收到 DatagramTooLargeError 后，用其 MaxDatagramPayloadSize 做分片；分片 PacketID 在 1..65535 随机选择。未分片使用 PacketID=0。
- SRC-H02：每个 Session 的 Defragger 仅有一个 pktID 状态。不同 PacketID 或 FragCount 使旧状态清空；同一 PacketID 内允许分片乱序，已有 FragID 不重复计数；未分片直接返回，不清空当前分片状态。依据 [frag.go](https://github.com/HyNetworks/hysteria/blob/c2b181e0b0e72b077e4b0b7297735af14d1f9929/core/internal/frag/frag.go)。
- SRC-H03：MaxUDPSize=4096 是这里序列化缓冲区长度，含头部；Serialize 返回 -1 时 client/server 的 SendMessage 返回 nil（silent drop），不进入 QUIC 发送。因此 API 返回 nil 不等于发出，更不等于交付。固定地址字符串 10.200.0.2:19000 的 H=25 B，4096-H=4071 B 是此方向序列化缓冲边界的计算值，不是已经实测的可交付上限。反向按实际地址另算。
- SRC-H04：ParseUDPMessageReuseAddr 要求地址后至少一字节数据；零长度数据报属于独立边界实验，不计入标准帧准入。
- SRC-H05：client/server QUIC 配置均使用 MaxDatagramFrameSize=1200；客户端 OmitMaxDatagramFrameSize、服务端 AssumePeerMaxDatagramFrameSize 同时存在。1200 不是用户 payload 上限，实际可用 QUIC Datagram 长度依赖底层实现和路径。
- SRC-H06：上游 [frag_test.go](https://github.com/HyNetworks/hysteria/blob/c2b181e0b0e72b077e4b0b7297735af14d1f9929/core/internal/frag/frag_test.go) 已包含基本分片及 PacketID 切换案例；尚未运行。

## 3. sing-quic 固定版本 UDP 路径

| 层 | SRC 行为 | 来源 |
|---|---|---|
| Client | ListenPacket(ctx) 返回 net.PacketConn；每 Session 绑定当前 QUIC 连接 | [client.go](https://github.com/SagerNet/sing-quic/blob/6fa4bb84d0bd9effe171a6d93efc3470d1daf852/hysteria2/client.go) |
| Server | NewService[U] / Start(net.PacketConn)；新 Session 回调 NewPacketConnectionEx；应用层提供 handler；使用 canceler.NewPacketConn 与配置 UDPTimeout | [service.go](https://github.com/SagerNet/sing-quic/blob/6fa4bb84d0bd9effe171a6d93efc3470d1daf852/hysteria2/service.go), [service_packet.go](https://github.com/SagerNet/sing-quic/blob/6fa4bb84d0bd9effe171a6d93efc3470d1daf852/hysteria2/service_packet.go) |
| Client RX | 每个 QUIC Datagram 启动一个处理 goroutine；错误可触发连接关闭 | [client_packet.go](https://github.com/SagerNet/sing-quic/blob/6fa4bb84d0bd9effe171a6d93efc3470d1daf852/hysteria2/client_packet.go) |
| Server RX | 主接收 loop 直接处理 Datagram，新 Session 单独启动 handler goroutine | service_packet.go |
| Session RX | 64 个消息的 channel，重组后入队，满时释放并丢弃；ReadFrom 以 copy 返回数据，调用方必须提供足够缓冲 | [packet.go](https://github.com/SagerNet/sing-quic/blob/6fa4bb84d0bd9effe171a6d93efc3470d1daf852/hysteria2/packet.go) |
| Close | 客户端连接 closeWithError 清空 Session map 并取消旧 Session；服务端同类错误路径清空 map；不能据此推定既有 PacketConn 自动迁移到新 QUIC 连接 | client.go, service.go |

### 3.1 分片与缓存

- SRC-S01：WriteTo/WritePacket 显式拒绝超过 4096 B 的用户数据；初始 udpMTU=1197（1200-3），根据地址头计算预分片；TooLarge 后以 MaxDatagramPayloadSize-3 重新分片。不能把 4096 B API 允许值等同于交付能力。
- SRC-S02：PacketID 按 atomic.Uint32 增加后模 math.MaxUint16，产生 0..65534；未分片也分配 PacketID。不是 Hysteria 随机 ID 机制。
- SRC-S03：每个 udpDefragger 以 uint16 PacketID 为键保存多组 packetItem，每项独立 mutex；重组按 fragmentID 顺序，完成后清空 messages，缓存项本身不立即删除。目的地址取 fragment 0。
- SRC-S04：缓存使用 WithAge(10)、WithUpdateAgeOnGet()、WithEvict(...)，没有传入 WithSize。声明依赖 sing v0.9.0-beta.4 的 lrucache.go 使用 Unix 秒；已有项访问刷新到期时间，LoadOrStore 插入时可清理过期项。未见独立周期清理器，不等于每个残留项一定在 10 秒后释放。每个 Session 的键空间有限，但不是显式的容量/内存配额。
- SRC-S05：客户端每 Datagram goroutine 使处理顺序可能不同于 QUIC ReceiveDatagram 返回顺序；每 Session 的重组项锁保护同一 PacketID 的处理，但不能据此推出整体顺序或实际开销。
- SRC-S06：客户端和服务端的 decodeUDPMessage 错误路径关闭连接，而原版 Hysteria 的 ReceiveMessage 对解析失败继续等待。仅记录路径差异，不展开异常报文试验；本课题使用正常合成数据。

## 4. 两套实现直接比较

| 项 | Hysteria | sing-quic |
|---|---|---|
| 重组状态 | 单 PacketID / Session | 多 PacketID / Session |
| ID | 分片随机 1..65535 | 递增模 65535 |
| 应用接收队列 | 客户端 1024，重组前 | 64，重组后 |
| Client 分派 | 单 manager loop | 每 Datagram goroutine |
| Server 分派 | 单 manager loop，Session outbound 回读独立 | 单 receive loop，Session handler 独立 |
| 尺寸限制 | 4096 B 序列化缓冲含头 | 4096 B 用户 payload 显式检查 |
| 错误归因 | 可能 nil/silent drop | 显式 TooLarge 或其它层丢弃 |

64 与 1024 的单位/位置不同，不能直接计算成 16 倍实际可承受吞吐。API、QUIC fork、拥塞控制、线程调度、socket 缓冲及实验工具都会影响结果。

## 5. 实验派生项（HYP，不是实测结论）

| ID | 需验证 |
|---|---|
| T01/T04 | Send/WriteTo 成功却未送达；逐字节内容与长度校验；原版 4071 附近以及两套 4096 边界 |
| T02 | Session 先发一个建立报文，再让两端独立发送；禁止用 echo-only 代替双向异步 |
| T05.01 | A0 B0 A1 B1 两个完整数据报各两片，源代码推导原版单状态无法完成；多状态方案预期完成两份。另设 A0 A1 B0 B1 阳性对照和单包逆序、重复、缺片、混入未分片对照 |
| T05.02 | ID 重用/回绕与残留分片可能混合，须校验独立数据报序号与内容；不是已经确认的损坏 |
| T05.03 | 不完整分片缓存、年龄刷新、空闲后与下一次访问后的内存；区分存活对象与 GC/RSS |
| T05.04 | 同一合成负载下 I01–I04 分别验证；不要仅凭 wire header 相似推定互操作 |
| T06/T07 | 空闲/中断后旧对象与新对象分别试验；每次记录会话代数、首个有效双向数据、错误和人工动作 |
| T08.01 | 在接收端可控暂停读，观测队列前后及 drain；不把所有序号缺口自动归因到 channel |
| T09.01/.02 | client/server 分别测 CPU/RSS/goroutine、方向不对称性；默认和单变量对照分开 |

确定性重组测试仅在独立的固定源码工作副本加入测试文件（不修改生产 .go 代码，不将测试注入正式产物）；每个 case 新建 defragger，记录输入序列、实际输出序列、长度、hash 和断言。高负载与 netem 试验随后进行，不能以弱网随机结果取代确定性单元测试。

## 6. 对 P01 的约束

1. 同一 Session 单发送者、单接收者，两者并行。缓冲所有权明确；不在 Send/WriteTo 未结束时复用输入，不让 ReadFrom 截断混入协议结果。
2. 不依赖返回值证明交付；维护发送意图、API 成功/失败、接收唯一有效、重复、乱序、损坏、超时的分层计数。测试数据的序号与协议 PacketID 独立。
3. 用明确的会话建立、停止发送、接收 drain、截止时间和清理阶段。A01 源 UDP socket 固定，A02 明确 HyUDPConn 生命周期，A06 明确 PacketConn 生命周期。
4. 默认不加自动重试或自动重连到负载层；恢复专项另行打开并记录重试，避免掩盖丢包或状态失效。
5. 正式原版构建不打补丁；两套 API adapter 各自编译，不共享 Go module graph，不因预期结论改上游。
6. 暂不涉及 TAP、桥接、生产网络或远程真实线路。

本次审核覆盖上述关键 UDP 代码路径，不是完整安全审计；QUIC fork 内部的队列、PMTU、GSO/拥塞控制、sing canceler 具体行为及构建后实际依赖仍需补充。未执行任何单元或网络测试，不给出技术准入结论。
