# HY2-DTQ 二层隧道工作原理与架构决策 v0.1

2026-12-09 用户确认：原理与功能研究项目以 Python 参考实现及可重复验收为交付，不选择下一代语言，不以吞吐、CPU、内存、资源优化为目标。选择持久 TAP 作为目标使用模式，后续可研究 veth。Adapter 仅负责本地网络接入和 Session 适配，Linux 系统负责设备生命周期；先验证已有原型，按实际缺口修订。

## 原版 Hysteria 的 UDP Session 软状态

原版 Hysteria 采用通用 UDP 代理模式，而不是专门用于长期存在的二层隧道，因此 UDP Session 采用类似 NAT 的软状态管理机制：**有活动就保留，没有活动达到一定时间就回收。**

UDP Socket 本身不会仅因空闲而关闭。默认 server Outbound 在 session 需要实际出站通信时使用 net.ListenUDP("udp",nil)，由操作系统动态分配端口；绑定端口在该 socket 存续时保持。HY2 的 UDP Session 管理器周期检查活动时间，空闲超时后关闭对应出站 socket。后续 session 建立时可能取得不同端口，并非每发一包必然改变，也不保证新端口必然不同。固定 v2.14.0 源码： [server/config.go](https://github.com/HyNetworks/hysteria/blob/c2b181e0b0e72b077e4b0b7297735af14d1f9929/core/server/config.go)、[server/udp.go](https://github.com/HyNetworks/hysteria/blob/c2b181e0b0e72b077e4b0b7297735af14d1f9929/core/server/udp.go)、[app/internal/forwarding/udp.go](https://github.com/HyNetworks/hysteria/blob/c2b181e0b0e72b077e4b0b7297735af14d1f9929/app/internal/forwarding/udp.go)。服务端与客户端转发默认空闲60s；服务端允许2..600s，0使用默认而非永久保留。两向活动刷新相应计时。QUIC keepalive 默认10s，[client/config.go](https://github.com/HyNetworks/hysteria/blob/c2b181e0b0e72b077e4b0b7297735af14d1f9929/core/client/config.go)，与特定UDP session保活是不同层次。

本地 A Adapter 127.0.0.1:19001、HY2 Client Forwarding :19002、B Adapter :19003 为固定配置；只有 B 观察到的 HY2 outbound 回程端口随 socket 生命周期可能变化。对长期二层隧道，Adapter 用 HELLO/ACK（每10s）建立/维持会话并学习回程端点；30s 未收到有效控制消息明确失败。正常运行不需要反复发现端点。L01 R03 75s无普通帧、同一Session；L02.02 临时12s idle + 15s暂停导致SessionID 1→2、peer 38066→55881、原TAP及进程保留。默认30s控制超时早于60s session idle，不能将缩短参数的结果外推为任意断线自动恢复。详见 P07 实测记录。HELLO/ACK 仅适用于隔离单peer本地实验，没有独立本地认证，不修改 HY2 协议，不保证可靠重传。

## 目标职责边界

- Linux：Persistent TAP、Bridge、MTU、地址、权限、未来可选veth拓扑；设备独立于Adapter进程。veth不能直接用TUNSETIFF接入，若直接适配需另研究AF_PACKET等接口。
- Python Adapter：打开已有 TAP fd、Ethernet Frame↔UDP Datagram、HELLO/ACK、回程学习、控制失效。设备存续不等于carrier或数据面可用。当前冻结程序仍具有create-if-missing语义，不能称为attach-only；L02.03先验证原样接入持久设备，按缺口决定后续接口。
- 原版 HY2：UDP Session、Datagram及分片重组、QUIC、认证加密。外部服务管理可在后续研究启动/停止/恢复，但不假定已经验证。
- 当前文件屏障只用于共享文件系统的隔离实验；独立实例协调需L04验证。L03研究QUIC/进程中断，L04独立部署，F01原理与功能结项。新语言、效率、资源、吞吐优化留给下一个项目。

## uBridge 选型审核结论

固定 GNS3/ubridge v1.3.3，提交 a0ceba278173a629f299fd48424310d2b27c51a3（2026-11-30）。源码审核：nio_tap.c 支持接入既有 TAP、保留外部MTU；hypervisor_tap.c 有独立TUNSETPERSIST管理；nio_udp.c 使用connect固定peer、send/recvfrom不取发送者地址，无本项目HELLO/ACK、保活及动态peer机制；nio.h/nio.c 提供send/recv/free编译期抽象；ubridge.c 双向relay线程与pthread_cancel/join，新增NIO需要并发状态与取消安全；hypervisor_bridge.c 可停/换NIO/启动；parse.c/Makefile可扩展配置及构建。nio_unix.c 支持UNIX datagram，可以分离自研session适配，但引入额外组件与启动/停止耦合。原版也有持久TAP、carrier、swap、relay测试，未在本测试床编译/运行或核查该提交CI结果。源码基线：[上游固定版本](https://github.com/GNS3/ubridge/tree/a0ceba278173a629f299fd48424310d2b27c51a3)。

用户决定不引入 uBridge 或其他额外隧道组件，不进行衍生开发：所需适配业务已少且有Python实测参考，优先保持最小自研边界。这不意味着其他协议普遍缺乏成熟endpoint roaming，只是与HY2本地适配边界并不直接匹配。此次选型研究结束，除明确功能缺口外不再扩展对照组。
## L02.03 已验证的原理

R02 10/10 PASS，外部创建的持久 TAP 在三代原 Adapter 正常/超时退出及重新接入间保持身份和 Bridge 归属，原 HY2 Session/Endpoint/QUIC 不变。无 fd 时管理 UP、NO-CARRIER、operstate DOWN、bridge port disabled；有 fd 时 LOWER_UP、UP、forwarding（本实验 STP 关闭）。SIGSTOP 的 Adapter 仍持 fd，故即使不能工作也可能 LOWER_UP/forwarding。应区分设备存在、局部接入、控制面可达、数据面可达四层健康状态；不需要自研 carrier/bridge 重配业务，但不能用 carrier 代替 HELLO/ACK。持久性仅指 fd 关闭后设备保留，非重启后自动配置。参见 [L02.03 R02](../results/P07/external-tap-persistent-r02-v0.1.md)。

## QUIC 失效检测与按需重连

固定 v2.14.0 源码：[core/client/client.go](https://github.com/HyNetworks/hysteria/blob/c2b181e0b0e72b077e4b0b7297735af14d1f9929/core/client/client.go)、[core/client/udp.go](https://github.com/HyNetworks/hysteria/blob/c2b181e0b0e72b077e4b0b7297735af14d1f9929/core/client/udp.go)、[app/internal/forwarding/udp.go](https://github.com/HyNetworks/hysteria/blob/c2b181e0b0e72b077e4b0b7297735af14d1f9929/app/internal/forwarding/udp.go)、[core/client/reconnect.go](https://github.com/HyNetworks/hysteria/blob/c2b181e0b0e72b077e4b0b7297735af14d1f9929/core/client/reconnect.go)。QUIC ReceiveDatagram出错→UDP manager run退出/closeCleanup（关闭session channel、closed=true）→Receive返回EOF→Forwarding ReceiveLoop退出、删除source tuple映射→新本地请求调用UDP()→旧manager返回ClosedError→wrapper设client=nil、返回本次错误→后续新请求触发reconnect()。现存entry.Feed更新Last并发送，调用方忽略发送错误，不直接触发wrapper重连。非后台定时重连，不自动恢复旧HyUDPConn，也不保证第一新请求必然失败（其他请求可能已使wrapper失效）。L03.01.02已实测上述两步；L03.03原Adapter在Client重启后更新B peer。L03.02 Server重启原25s窗口未恢复，具体失效检测原因仍未验证。默认QUIC idle30s、keepalive10s，不等同Adapter控制30s与UDP idle60s。Server未配置外部key时随机StatelessResetKey，重启后有效reset token可能不匹配；仅源码假设，不认定为实测原因。后续先观察运行期EOF与新请求，再按需做timeout对照。[L03 R01](../results/P07/external-tap-quic-r01-v0.1.md)。

### Server 重启的实测边界与超时原理

L03.02.01/02 均通过：Server约24ms完成重启（runner观测），Adapter约30s先自然退出，原Client仍运行时EOF约40s（两次wall delta39.9865200/39.9841169s）。保留原Client、原Persistent TAP，3s无请求无重连，显式启动新Adapter后第一次HELLO connection closed、第二次HELLO count2+新ACK；双向RAW/Ping恢复。无需自行管理QUIC或修改Adapter，服务自动重启留L04。依据 [RFC9000 §10.1](https://datatracker.ietf.org/doc/html/rfc9000#section-10.1)，QUIC idle使用双方较小非零值，成功接收包或自最后成功接收后首次ack-eliciting发送可刷新计时（PTO下限另计）。约40s与10s后首次发送+30s idle吻合但尚未观测精确计时器。L03.02.03仅改Client maxIdleTimeout20s，观察EOF差异；不作恢复时延优化或凭空认定reset token原因。[专项实测](../results/P07/external-tap-server-restart-r01-v0.1.md)。

### 配置值与最终有效 QUIC 参数：ChromeParrot

L03.02.03 Client配置idle20s、Server默认30s，运行期EOF仍39.974069s。固定依赖源码核查发现HY2默认ChromeParrot启用，quic-go config.go 将idleTimeout覆盖为chromeMaxIdleTimeout=30s。配置层允许20s不等于最终实际生效20s；依据源码原协商仍30s，与实测吻合。ChromeParrot还固定若干stream/data window、stream count、initial packet size与通告参数，不能把通告值等同应用payload上限。固定quic-go提交2895f039137a405a34cffbcb27510ad31717d89a，详见 [实测记录及源码链接](../results/P07/external-tap-quic-idle-r01-v0.1.md)。该版本实际计时 deadline=max(last received,first ack-eliciting send after last receive)+max(negotiated idle,3*PTO)，keepAliveInterval=min(config KeepAlivePeriod,idle/2)，发送时另有PTO下限。约40s与首次后续发送约10s+30s吻合；尚无内部timer/握手捕获。L03.02.04仅改变Server idle20s，保持Client默认ChromeParrot，检验协商较小值的时间效应，不涉及优化。前述L03.02.03有效20s预测已被源码纠正。

### L03 最终验证（2026-12-09）

L03.02.04 Server idle20s使EOF从前三次约39.98s提前至29.971830s，支持固定源码的有效idle协商及首次后续ack-eliciting发送计时机制；约10s的额外间隔不是协议固定值，未直接测得内部timer、PTO、握手参数或reset原因。两种30s失效观测几乎同时出现，不断言精确先后。L03.02.03的ChromeParrot覆盖与本轮Server单变量结果互相支持。实验变量20s不作为部署默认。至此L03收尾，不再增加专项；[最终实测](../results/P07/external-tap-quic-idle-r02-v0.1.md)、[阶段收尾底本](p07-l03-closeout.md)、[换页断点](p07-l04-resume.md)。系统管理Persistent TAP、Adapter极简、HY2原生恢复与外部服务生命周期管理职责不变；自动重启、无共享文件启动及独立部署仍未验证。

## L04.01 收尾及运行身份原则（2026-12-15）

[实机收尾](../results/P07/l04-network-management-v0.1.md)：Debian networkd 四文件、hy2-tap Owner、零 capability 接入、拒绝未授权/缺设备、双代FD生命周期、独立容器重启重建均PASS。冻结配方见 prototypes/external-tap/deploy/networkd/。用户确认 Adapter 同时支持 root 与 non-root，不强制UID，不主动升降权，不绑定systemd/procd。部署层负责身份及权限；Debian推荐普通用户，OpenWrt可选root（未实测）。特权root的TUNSETIFF具备create-if-missing语义，后续衍生版须检查设备存在并验证接入，仍须明确TOCTOU竞态；只有部署层剥离相关权限才有内核强制防创建保证。原冻结代码保持原样。L04.02起处理共享屏障及设备准入缺口。

## L04.02 功能冻结（2026-12-15）

[独立实例功能验收](../results/P07/l04-independent-adapter-v0.1.md) CLOSED：新136行Python Adapter 无共享文件，root/non-root 准入通过，非root零capability完整双向1514B RAW、ARP、MTU1500 DF ping、TCP/UDP均通过；54帧33336B双向计数闭合，Server unready_drop=2、两端invalid=0。保留启动未ready帧丢弃、不缓存重传。正式服务管理尚待L04.03；参考实现语言不规定未来部署产物语言，编译版须独立等价验收。

## R01–R03 编译前验收冻结（2026-12-15）

官方同版本HY2可独立替换；Adapter控制/数据面接口已脱离HY2专项验收。TAP MTU由系统部署层决定，14..1514B为可变帧准入范围；1280/1400/1500及非对称共同MTU已实测通过，推荐两端一致。非对称大侧DF ping成功不证明无分片。参见[接口规范v1.0](p07-adapter-interface-v1.md)。Python参考冻结，后续musl静态独立产物须等价验收；不规定语言，不增加协议、MTU协商或自动重启逻辑。
