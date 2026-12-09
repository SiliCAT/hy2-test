# L03.02.01 / L03.02.02 Server 重启专项 R01 实测 v0.1

2026-12-09；harness 0f841dd2d7fa38c5dbd0b1b4e27c73681daa0a8b；runner SHA256 44d4ba572fa7d8fda5d9ed808be83a999d747eedd0c61ae190245bf9da195865；冻结 Adapter SHA256 77f5edea27d39a9bcafc7117e91151ae87d165179600e82e9c4a081bdfcd440b；HY2 SHA256 eb4d9a6a29a04a6c6324d7e557db37f8b59a1d634df8afedf7e2ce4e2d8e587c。用户控制台文本副本 76571 B，SHA256 4df57f3653b6715cce6aec0916bdd7803425e76fe892ba2561e87934c24fd5c6（含末尾重复 grep，非各 tee 原文件 hash）。语法、ZIP、二进制与 Adapter 校验 PASS。

两项正式 PASS，8 namespace 与2 guest cleanup PASS，runner/delivery 均 exit0。原 L03.02 R01 25s 等待 FAIL 不改判。两次用例均旧Server优雅退出、约24ms后新Server ready被观测，原Client保持。原Adapter发送2次故障后HELLO无ACK，自然 control timeout exit1；未强制终止。两次均在原Client仍运行时观察到EOF，之后3s无本地UDP请求/无新QUIC连接。

| 项 | L03.02.01 | L03.02.02 |
|---|---|---|
| 故障 anchor mono | 21114.129163997 | 21169.400996310 |
| 故障 anchor wall ms | 1796814145895.5764 | 1796814201167.4087 |
| Server PID | 2976→3064 | 3123→3212 |
| Client PID | 2985不变 | 3133不变 |
| Server ready 观测 elapsed s | 0.024389931 | 0.024343347 |
| A timeout 观测 elapsed s | 30.026226052 | 30.067089835 |
| B timeout 观测 elapsed s | 30.026403975 | 30.067351977 |
| 运行期 EOF wall ms | 1796814185882.0964 | 1796814241151.5256 |
| EOF wall delta s | 39.9865200 | 39.9841169 |
| EOF 观测 elapsed s | 40.025266224 | 40.015566712 |
| 无请求窗口 s | 3.000930428 | 3.001145062 |

wall delta 来自单次 wall anchor 与 HY2 log 的差；monotonic elapsed 包括 runner 轮询延迟。二者不混用，不将 UDP EOF 等同精确 QUIC close event。两轮 EOF wall delta 相差约2.4ms，证实该条件下高度重复。原 Server 关闭日志 error: accepting stream failed: quic: transport closed；新Server在检测用例没有client connected/UDP request。

## 按需重连 (L03.02.02)

故障后原Adapter A/B 3181/3180退出1，保留原TAP与原Client3133；harness在EOF+被动窗口之后显式启动新Adapter A/B 3229/3228，不是自动恢复。第一HELLO mono21212.474058187（故障后43.073061877s），UDP forwarding connect wall1796814244240.4653，connection closed wall1796814244240.4883；第二HELLO mono21222.486716053（间隔10.012657866s），第二UDP forwarding connect wall1796814254253.1506；connected to server count2 wall1796814254257.4526；新Server UDP request wall1796814254257.539，SessionID1；ACK mono21222.491497741（第二HELLO后4.781688ms、故障后53.090501431s）。QUIC client源41947→59398，B回程49015→58071（新进程首次学习，非原进程PEER_CHANGED）。与 L03.01.02 两步按需重连一致：旧manager关闭后首新请求返回ClosedError并使wrapper client=nil，后续请求重连。不宣称任意请求均必须两步（其他请求可能已使wrapper失效）。

恢复后双向1514 B RAW exact、双向1472B DF ping共4/4，均PASS。原两Adapter各tx/rx2帧1568B，hello/ack A4/2 B2/2；新两Adapter各tx/rx7帧7654B，hello/ack A2/1 B1/1。所有peer_changes/invalid/unready_drop=0。监控18普通帧18444B与累计收发一致。新Adapter正常exit0，HY2/monitor exit0；清理EOF单列不作运行期证据。两用例共18份TAP快照，分别保持各自ifindex/MAC/MTU/master/bridge/ports/persist等身份字段；脱离NO-CARRIER/DOWN/disabled、接入LOWER_UP/UP/forwarding；显式删除后无tap。

## 结论与原理边界

默认 QUIC idle30s/keepalive10s、Adapter heartbeat10s/timeout30s、HY2 UDP idle60s。功能上已验证 Server 重启后的运行期检测及保留原HY2 Client的恢复路径，无需修改Adapter/原HY2。没有请求时短窗口无重连，与源码一致，但不外推无限时间或自动服务管理。RFC9000 §10.1：协商双方较小的非零idle timeout；成功处理接收包、或自上次成功接收以来首次发送ack-eliciting包可重置计时，且受PTO最小值规则约束。约40s可能来自故障后首次发包约10s再计30s；当前只观测应用EOF，未直接记录QUIC timer或reset token，不能视为已验证因果。下一L03.02.03改变Client maxIdleTimeout=20s，其余不变，检验EOF是否相应提前；不作为性能验收。固定quic-go内部源码本阶段未核实。