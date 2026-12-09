# P07 L03 收尾：原版 HY2 生命周期与超时原理验收底本 v0.1

日期：2026-12-09。状态：**L03 CLOSED / L04 NOT STARTED**。适用固定源码、二进制、Linux测试床与已执行用例；非生产级准入、性能认证或整个P07结项。用户要求在此收尾、归档、换页后再继续。

## 1. 已验收成果索引

| 项目 | 判定 | 关键实测证据 | 详细归档 |
|---|---|---|---|
| P07-X | PASS 8/8 | 真TAP双向1514B RAW、DF ping、TCP/UDP、单QUIC/Session、清理 | [功能底本](../results/P07/external-tap-functional-v0.1.md) |
| L01 | PASS R03 | 75.000137s无普通帧，HELLO/ACK各7，同一UDP Session，空闲后L2恢复 | [R03](../results/P07/external-tap-lifecycle-r03-v0.1.md) |
| L02.01 | PASS R02 | 控制超时自然退出1；当时非持久TAP随fd关闭消失，HY2 Session仍存续 | [R02](../results/P07/external-tap-lifecycle-r02-v0.1.md) |
| L02.02 | PASS R02 | 特设UDP idle12s/双暂停15s；同QUIC内Session1→2，原Adapter/设备保留，B peer更新 | [R02](../results/P07/external-tap-lifecycle-r02-v0.1.md) |
| L02.03 | PASS R02 10/10 | 三代Adapter、正常与超时退出、原Persistent TAP/Bridge及HY2 Session不变 | [持久TAP](../results/P07/external-tap-persistent-r02-v0.1.md) |
| L03.01.01 | PASS | 12s丢包，恢复原QUIC/Session/Adapter | [L03 R01](../results/P07/external-tap-quic-r01-v0.1.md) |
| L03.01.02 | PASS | 40s丢包，旧QUIC关闭，两Adapter自然超时；显式重启Adapter触发原HY2 Client重连 | [L03 R01](../results/P07/external-tap-quic-r01-v0.1.md) |
| L03.02 原始用例 | FAIL（历史保留） | Server重启后25s窗口无ACK；未覆盖完整失效检测 | [L03 R01](../results/P07/external-tap-quic-r01-v0.1.md) |
| L03.02.01 | PASS | Server重启后原Client运行期EOF约40s；双Adapter超时，3s无请求无连接 | [Server专项](../results/P07/external-tap-server-restart-r01-v0.1.md) |
| L03.02.02 | PASS | 原Client不重启，显式重启Adapter；首HELLO ClosedError、次HELLO count2及ACK，RAW/Ping恢复 | [Server专项](../results/P07/external-tap-server-restart-r01-v0.1.md) |
| L03.02.03 | PASS（观测） | Client配置20s但ChromeParrot固定30s，EOF仍39.974069s | [Client对照/源码](../results/P07/external-tap-quic-idle-r01-v0.1.md) |
| L03.02.04 | PASS | Server20s，EOF29.971830s，提前约10s；不执行重接入 | [Server对照](../results/P07/external-tap-quic-idle-r02-v0.1.md) |
| L03.03 | PASS | 只重启HY2 Client，原Adapter PID不变，B peer更新，L2恢复 | [L03 R01](../results/P07/external-tap-quic-r01-v0.1.md) |

L03共8个已执行用例，7 PASS / 1 历史 FAIL；FAIL所暴露的功能恢复问题由后续两项专项实测解决，原判定不改写。L03.02.03/.04是观测实验，不作数据面恢复PASS。L03八次各四namespace，共32次namespace清理及8次guest清理均PASS。此前失败亦保留：L01/L02 R01日志读取错误、L01 R02背景帧污染静默窗口、L02.03 R01 sysfs观测失败，分别见历史归档，不等同于产品功能失败。

## 2. 核心原理及工程边界

### 2.1 Linux 网络设备

系统创建和删除 Persistent TAP，Adapter 接入/关闭fd；正常或超时退出不改变原设备ifindex/MAC/MTU/Bridge归属。在STP关闭的本测试床中，接入为LOWER_UP/UP/forwarding，脱离为NO-CARRIER/DOWN/disabled；管理UP仍可保持。SIGSTOP仍持fd时carrier可保持UP但无法转发。因此设备存在、本地fd接入、端到端控制、端到端数据四层状态必须分开。无需Adapter重复管理carrier或Bridge；跨宿主重启的网络配置仍由系统负责。

### 2.2 Hysteria UDP Session

原版 Hysteria 采用通用 UDP 代理模式，而不是专门用于长期存在的二层隧道，因此 UDP Session 采用类似 NAT 的软状态管理机制：**有活动就保留，没有活动达到一定时间就回收。**

UDP Session、QUIC Connection、HY2进程、Adapter进程和TAP设备是不同生命周期。B回程地址可随新Session的出站socket改变；HELLO学习使回复指向当前peer，不要求端口必然改变。SessionID仅在所属QUIC连接内解释，可复用。正常默认UDP idle60s与Adapter control30s不同；L02.02的12s人为缩短仅研究Session重建。

### 2.3 QUIC失效检测与两步按需重连

固定HY2源码及两类故障实测共同支持：QUIC ReceiveDatagram失败→UDP manager closeCleanup→原Session Receive EOF→Forwarding删除映射→后续请求调用旧UDP manager，返回ClosedError且wrapper置client=nil→再后续请求触发reconnect()→新Session。现存entry.Feed发送错误被调用方忽略，不构成即时重连。没有独立后台持续重连循环；若其他请求已置nil，第一条新HELLO也可能直接触发重连，不保证永远两步。L03.01.02和L03.02.02使用显式Adapter重启，尚无外部管理器自动恢复的证据。

### 2.4 ChromeParrot与QUIC计时

固定依赖默认ChromeParrot覆盖Client idle为30s；Client20s配置未改变有效值。Server设置20s才使协商值按较小非零值推导为20s。四组EOF wall delta为39.986520、39.984117、39.974069、29.971830s。固定quic-go实现：起点=max(最后成功接收, 此后首次ack-eliciting发送)；截止=起点+max(协商idle,3*PTO)；keepalive interval=min(配置keepalive,idle/2)，实际发送另受PTO下限。约40/30s符合故障后首次发送约10s的解释，非协议固定额外10s。EOF只是应用观测；未直接捕获握手、内部timer事件、PTO、Stateless Reset原因。20s仅实验变量，部署继续默认30s。

源码引用集中于 [架构原理](p07-architecture-principles.md)、[Client idle对照](../results/P07/external-tap-quic-idle-r01-v0.1.md)。固定HY2 v2.14.0 commit c2b181e0b0e72b077e4b0b7297735af14d1f9929；quic-go 2895f039137a405a34cffbcb27510ad31717d89a（HyNetworks/quic-go，原apernet路径已迁移）。

## 3. 冻结与证据管理

最后实机执行版本：136100f535c4dd26fd03962580bd99908ef9885f。收尾提交仅文档，不重新构建或修改Adapter、脚本、原版二进制；测试分支test/p07-external-tap继续保留，不合并main。原始完整日志依既有研究计划外部归档，不将控制台全文、二进制、密钥放进公开仓库。此次直接复核附件字节及原Artifact ZIP，以下是原始提交控制台副本的可追溯清单（含可能重复grep，非tee日志hash；不包括仅内联的R01持久TAP故障与独立预检）。

| 控制台副本（文件名后缀） | 字节 | SHA256 | 实验 |
|---|---:|---|---|
| (4).txt | 21028 | `14979ea6428b71ca640c0c226ccef1c857859c70c7e7d1cd92df5dcddcafa65a` | P07-X |
| (5).txt | 48182 | `a47031b8d7347fc20567784439c2678f44c6e84f909a66f9299fb763b168d315` | L01/L02 R01 |
| (6).txt | 57552 | `ce9f752c55b1a8af1933e8070647b837b227cea4b07bf953e69697d598e5dd41` | L01/L02 R02 |
| (7).txt | 23887 | `c63d8e751e08b459ff57335c0e161db1cf74b72b349197e96ade4ae15d22fbb0` | L01 R03 |
| (8).txt | 77194 | `83685863b0632490f84ce22472a5e30bee215484642c640e08575d809b250261` | L02.03 R02 |
| (9).txt | 137284 | `529d958d4247874618bf5cef6decfcac114e4988594f20fec015a692f7feda50` | L03 R01 |
| (10).txt | 76571 | `4df57f3653b6715cce6aec0916bdd7803425e76fe892ba2561e87934c24fd5c6` | L03.02.01/.02 |
| (20261209-112105).txt | 34430 | `da4ee456d909222873fdd3f25451ca4c141b435a16e2845c20e76a7875aeb9ea` | L03.02.03 |
| (20261209-113028).txt | 34636 | `5858ef957d994f17646f0c973df49b7c5cf7647926ac8ac7904e75580d039a70` | L03.02.04 |

完整文件名均以“粘贴的文本 (1)”开头。清单证明本次可访问副本的身份，不代表原始文件已经另行备份到用户存储。

## 4. 停止条件及下一步

L03已达到当前功能及原理研究目标，不再追加超时、指纹、PTO或Stateless Reset实验。尚未验证独立实例部署、外部自动重启、无共享激活文件、非root权限、attach-only、复杂L2协议、长期运行与性能。P07仍未最终结项。下一页从 [L04断点](p07-l04-resume.md) 接续，不先开展代码修改。
