# P07-L R02 实测验收记录 v0.1

2026-12-09。Harness 0d8309edcdb17932c532d8b8fa8d6abf4cb4900f；runner SHA256 e8fd4c13784d0ce3570140b11d1796ad94e8cecd543764f83288f59d9fd5824b；冻结 Adapter SHA256 77f5edea27d39a9bcafc7117e91151ae87d165179600e82e9c4a081bdfcd440b；固定原版 HY2 SHA256 eb4d9a6a29a04a6c6324d7e557db37f8b59a1d634df8afedf7e2ce4e2d8e587c。依据用户提交控制台文本副本 57552 B，SHA256 ce9f752c55b1a8af1933e8070647b837b227cea4b07bf953e69697d598e5dd41（非三个 tee 日志各自的 hash）。全部语法、ZIP/二进制及冻结源码校验通过；X01/X02、双向基线 RAW 均通过。12 namespace、3 次 guest delivery cleanup 全部 PASS。三组 HY2 与观察器正常退出；主动关闭阶段 EOF 不视为运行期异常。

| 用例 | 主要实测 | 判定 |
|---|---|---|
| L01 | 75.000116s，HELLO/ACK 各7，DATA=2；同一Session存活 | 未满足严格空闲条件，后置验证未执行，exit 1 |
| L02.01 | B自然control timeout，A恢复后control timeout；两Adapter exit 1，TAP销毁；原HY2 Session仍开 | PASS，runner/delivery 0 |
| L02.02 | 暂停15.006710s，Session 1关闭、2建立，B peer 38066→55881；保持原Adapter及TAP，双向RAW/Ping恢复 | PASS，runner/delivery 0 |

## L01：保活证据与未完成项目

观察起点 monotonic 14533.441106833，结束 14608.441222871；普通DATA 14533.548244145 (A→B,54B)、14533.548397022 (B→A,54B)，相对起点0.107137/0.107290s。此后74.892826s无普通DATA（按该观察器证据），期间7对周期HELLO/ACK；首次及周期合计各8，两Adapter summary均 TX/RX各3帧1622 B，invalid/unready_drop/peer_changes均0。服务端UDP request至主动清理关闭约76.484s，仅SessionID 1；未发生额外连接或会话重建。强支持现有心跳跨越60s idle，但原75s DATA=0断言明确失败、后置RAW/Ping未运行，不改判PASS。54 B帧协议未知，不能仅凭长度确定。R03引入有界3s静默确认及观察字段，75s正式窗口与严格判据不变。

## L02.01：控制超时 PASS

仅A SIGSTOP（PID 1739）；B于暂停后29.327443s自然退出（计时相对上次HELLO，而非SIGSTOP），A至少31s后恢复并检测超时。两Adapter traceback均明确RuntimeError: control timeout，exit 1；两侧SUMMARY tx/rx各3帧1622B，hello/ack各1，invalid/unready_drop/peer_changes=0。runner确认两非持久TAP消失，单QUIC/旧UDP Session仍存活；HY2在主动清理阶段退出0。此为预期失败语义，不是自动重启恢复。

## L02.02：UDP Session 重建 PASS

两侧HY2 idle=12s；A/B SIGSTOP确认（PID1850/1849），15.006710s后旧UDP Session已关闭，期间探针计数不变。客户端也记录UDP forwarding closed；恢复原Adapter后HELLO/ACK成功，SessionID 1→2，QUIC连接只建立一次。服务端原始时间差（首个UDP request起算）：旧Session关闭12.863874s，新Session建立16.023497s，最终主动关闭19.170517s。B记录PEER_CHANGED 127.0.0.1:38066→127.0.0.1:55881；A peer不变。runner确认原TAP ifindex不变；B先发1514B RAW exact PASS，A反向RAW exact PASS，双向DF 1472B ICMP payload均2/2、0%丢包。两Adapter TX/RX各9帧9234B，HELLO/ACK各2，invalid/unready_drop=0；A peer_changes=0、B=1，两Adapter exit 0。真实L2恢复，不要求了解HY2 SessionID或Core API。

边界：本次缩短idle=12s以使Session先于Adapter 30s控制超时；默认60s不是同一场景。未测试QUIC断开重连、超过30s后的自动重启/拓扑恢复、持续业务中断期间无损、跨实例启动。保留冻结Adapter；仅重跑L01，不重复已正式PASS的L02.01/L02.02。