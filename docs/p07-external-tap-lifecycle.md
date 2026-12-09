# P07-L — 冻结原型生命周期专项 v0.1

用户确认：先验证已有能力，再按实测缺口修补程序。被测 Adapter 为 d4c2673 通过的字节级基线 SHA256 77f5edea27d39a9bcafc7117e91151ae87d165179600e82e9c4a081bdfcd440b；不改 Adapter、X runner、X delivery、HY2。另建 lifecycle runner/delivery，逐项新建四 namespace、证书、HY2 连接、Adapter 与 TAP；失败不影响其他用例的独立执行。所有实验限于专用 Incus 容器，不修改其配置。

## 因果与观测

复用 X 隔离拓扑及数据面屏障。仅在新建 namespace 中禁用 IPv6 all/default，避免 DAD/MLD 背景流量混淆实验；不调整宿主。新增只读 AF_PACKET SOCK_DGRAM 探针于 Edge A loopback（IPv4 UDP 19001/19002 双向，跳过 PACKET_OUTGOING），输出 HELLO/ACK/DATA、单调时间及长度，不改变任何报文。初次握手须确实被探针观察，故探针失败不是静默成功。探针不是完整端到端抓包，也不测性能。两方向真实 1514 B RAW 帧先做基线，L01/L02.02 在恢复后再做 RAW 与 MTU1500 DF Ping。对照 HY2 JSON 日志、进程、TAP ifindex 和 Adapter summary，区分 UDP session 与 QUIC connection。控制超时失败应保持可见，不吞异常。

| 用例 | 参数/动作 | 功能判据 |
|---|---|---|
| L01 | 原参数 10/30/60s；75s 不发业务数据 | 观察窗口 DATA=0、HELLO/ACK 各至少7；始终仅一个未关闭 UDP session/QUIC connection；TAP ifindex 不变；B 首发 RAW、双向 RAW/Ping 成功；正常退出 |
| L02.01 | 10/30/60s；仅暂停 A，B 自然达到控制超时；至少31s 后恢复 A | B、A 分别 exit 1 且 stderr 明确 control timeout；无 TAP 残留；HY2 仍存活且旧 UDP session 未关闭；这是预期失败语义的 PASS，不代表自动恢复 |
| L02.02 | 两侧 HY2 idle timeout 临时 12s；双方 SIGSTOP 15s | 确认进程停止、无控制/数据；旧客户端/服务端 UDP session 实际关闭，QUIC 未断；恢复原进程后观测新 ACK、不同 SessionID；TAP ifindex 不变；B 首发 RAW、双向 RAW/Ping；正常退出 |

L02.02 由早期提议 5s/8s 调整为 12s/15s，因为 12s 大于 10s 正常心跳间隔，15s 暂停超过 idle timeout 但低于 Adapter 30s 控制超时。上游 server 接受 2..600s，客户端 cleanup 1s 扫描，需核对实际 close 日志，不用等待时间代替证据。若回程端口重用，peer_changes=0 也是合法现象；不同 SessionID 是主证据。此实验不是默认60s 超时后的自动恢复；默认30s 控制超时会更早发生，真实断链与跨实例部署另议。L02.01 使用 SIGSTOP 暂停 A，并非在正常运行中随机丢弃控制报文；B 自然超时，A 恢复后检查逾期。

## 实机入口

```bash
set -o pipefail
for CASE in L01 L02.01 L02.02; do
    rc=0
    bash scripts/p07-external-tap-lifecycle-deliver.sh pve:hy2-test \
        /tmp/github-actions-artifact-16258009559.zip "$CASE" \
        2>&1 | tee "/tmp/hy2-p07-$CASE.log" || rc=$?
    printf '%s delivery rc=%s\n' "$CASE" "$rc"
done
```

每项期望功能标记、四 namespace 清理、CASE exit 0、guest delivery cleanup 及 delivery exit 0。L02.01 两 Adapter exit 1 是预期且须由 runner 验证；不等同于 runner exit 1。暂停进程在异常清理时先 SIGCONT，再终止并删除 namespace；任何清理错误均保留失败。L02.01 / L02.02 已于 R02 通过；L01 于 R03 通过。L02.03 单独验收。无资源/性能阈值，不触发新二进制构建。
## R01 首轮观测器故障与修订

445b022 三个用例均在初始 single_session/same_quic 断言处提前退出，未进入正式生命周期窗口。固定 HY2 app/cmd/root.go 的 zap OutputPaths/ErrorOutputPaths 均为 stderr，原 rows() 仅读取 stdout；本次改为独立解析两个流中的完整 JSON 行（保留各流内顺序），区分零连接日志、额外连接事件及真实断开。使用用户原始日志在本地复现 stderr 布局、排除清理事件后回放三组初始断言，均通过；缺失/额外连接/断开负向断言仍拒绝，末尾未完成 JSON 忽略。见 [首轮记录](../results/P07/external-tap-lifecycle-r01-v0.1.md)。不修改 Adapter、拓扑、监控器、实验参数及验收门槛；正式回归待实机执行。

## R02 实测结论与 L01 收尾（R03）

0d8309e 实机：L02.01、L02.02 均正式 PASS，保留既有 Adapter。L01 75.000116s 内 HELLO/ACK 各7，两个54 B普通帧均位于窗口开始后约0.107s，之后74.892826s无普通数据、同一Session存活；严格 DATA=0 未满足，后置 RAW/Ping 未执行，不改判 PASS。见 [R02 实测记录](../results/P07/external-tap-lifecycle-r02-v0.1.md)。

R03 仅修改实验 runner：L01 在基线 RAW 后通过现有观察器确认连续至少3s无普通DATA（最长15s，未静默则明确失败）；随后重新检查进程与单连接/单会话，启动一次完整75s窗口。窗口内任何DATA仍使实验失败，不重试、不截断、不排除任何普通帧。观察器对DATA补充 EtherType 与适用时的 IPv4 protocol 字段，既有计数和方向分类不变。L02两分支的故障注入、时间参数及验收断言不变，本轮无需重跑。Adapter、HY2、X runner/delivery、L delivery 均不修改。

仅执行 L01：

```bash
set -o pipefail
bash scripts/p07-external-tap-lifecycle-deliver.sh pve:hy2-test \\
    /tmp/github-actions-artifact-16258009559.zip L01 \\
    2>&1 | tee /tmp/hy2-p07-L01-r3.log
```

预期 Data quiet confirmed、Idle observation DATA=0 / HELLO与ACK各至少7、post-idle B→A/A→B RAW及双向DF Ping PASS、L01 exit 0与完整清理。R03 实机已通过，见 [L01 最终记录](../results/P07/external-tap-lifecycle-r03-v0.1.md)。观察到的 54 B 帧确认为 IPv4 IGMP，未进一步解析消息类型。

## L02.03 — Persistent TAP 生命周期解耦

用户确认将 Persistent TAP 作为目标使用模式，Adapter 仅负责接入与适配；保留现有冻结 Python 原型，先验证 TUNSETIFF 接入既有持久 TAP，不增加 attach-only 或 TUNSETPERSIST 代码。原日志 TAP_CREATED 在本实验中代表 fd 已打开，不代表设备由 Adapter 创建。系统通过 ip tuntap add 在两个 Edge namespace 创建持久设备，先完成 MTU1500/Bridge/veth，再启动 Adapter。以 ip -j -details link show dev tap0 的纯 Netlink linkinfo.info_data.persist 布尔值及设备快照确认身份，跨阶段比较 TAP ifindex/MAC/MTU/master、br0 ifindex/MAC 和端口 ifindex。Carrier/operstate 如实记录（接入时要求 UP/LOWER_UP，脱离时仅要求管理 UP 及身份保持），不假定设备存在等于可通信。

| 子项 | 业务与判据 |
|---|---|
| T01 | 系统先创建 Persistent TAP、完成拓扑并记录基线 |
| T02 | 原 Adapter 第一次接入，持久性与拓扑不变 |
| T03 | 双向 1514 B RAW exact |
| T04 | 双 Adapter 正常退出 0 |
| T05 | TAP/bridge 身份及拓扑保留 |
| T06 | 记录脱离后的 flags/operstate |
| T07 | 启动第二代 Adapter，新的 activation file，接入原 TAP |
| T08 | 新 payload 双向 RAW + MTU1500 DF Ping |
| T09 | 同 L02.01 暂停 A，B 自然 timeout，恢复 A 后 timeout；两 exit 1，原 TAP 仍存在 |
| T10 | 启动第三代 Adapter，接入原 TAP；新 payload 双向 RAW + Ping |

整个测试保持原 10/30/60s 参数、同一个 HY2 QUIC connection、同一 UDP session 与原 B peer。三代 Adapter 无重叠，第三代恢复不是自动重启：由 harness 明确启动。正常退出及故障注入前沿用有界静默确认，避免背景流量干扰。每次重启使用新的不存在的 barrier，避免旧文件使冻结 Adapter 拒绝启动。新一代 B 先发正式 RAW，payload 与前代不同。末尾验证正常退出后持久设备仍存，再由系统显式 ip tuntap del 并确认消失；失败时仍由原 namespace 清理路径兜底。不改变原 L01/L02.01/L02.02 分支、Adapter 或 HY2。不要求 Carrier 脱离时必须呈现某特定值，记录实际值；不测试无 fd 时的队列保留、任意时长掉线或自动服务管理。独立部署与 L03 后续实施。

```bash
set -o pipefail
bash scripts/p07-external-tap-lifecycle-deliver.sh pve:hy2-test \\
    /tmp/github-actions-artifact-16258009559.zip L02.03 \\
    2>&1 | tee /tmp/hy2-p07-L02.03-r1.log
```

当前仅完成实施，目标容器实测待执行。需要 T01–T10 PASS、显式删除、四 namespace/guest 清理和两个退出码 0；若失败先保留日志，不先修 Adapter。

### L02.03 R01 观测故障及 R02 极小修订

R01（9ad4680）语法及冻结 hash PASS，四 namespace、HY2 QUIC 建立正常，外部持久 TAP 创建及拓扑配置命令成功；首次 persistent_snapshot 中 ip tuntap show 因 /sys/class/net/tap0/tun_flags 不可见而空输出，误报非持久。未启动任何 Adapter、未建立 UDP session、T01–T10 未完成。HY2/monitor exit0、四 namespace/guest cleanup PASS，runner/delivery exit1。

独立预检（iproute2 6.15.0 / libbpf 1.5.0）在临时 namespace 复现旧观测失败；ip -details -json link show dev tap0 返回 info_kind=tun、type=tap、persist=true、pi=false、vnet_hdr=false、multi_queue=false，MTU1500、管理 UP/NO-CARRIER/operstate DOWN；无 Adapter 持有 fd。显式 ip tuntap del 后仅余 lo。见 [R01 与预检记录](../results/P07/external-tap-persistent-r01-v0.1.md)。

R02 仅修改 persistent_snapshot：纯 Netlink 查询并保留完整 linkinfo；缺少必要属性或 persist 非布尔值报 observation unavailable，实际 persist=false 才报非持久，类型不匹配单列。原有 identity/topology/carrier 判据、三代进程、故障注入、时间参数、清理和交付脚本不变。原 Adapter/HY2 继续冻结。预检已验证查询格式，但完整 L02.03 尚未回归。

L02.03 R02 已正式 10/10 PASS，见 [实测记录](../results/P07/external-tap-persistent-r02-v0.1.md)。三代 Adapter 全部使用原持久 TAP；原 HY2 Session/QUIC 不变。无 fd 时管理 UP / NO-CARRIER / operstate DOWN / bridge port disabled；接入后 LOWER_UP / UP / forwarding（本实验 STP 关闭）。SIGSTOP 持 fd 仍 LOWER_UP，不能用 carrier 替代端到端检测。后续 L03 继续使用 Persistent TAP。

## L03 — QUIC 与 HY2 进程生命周期

先冻结 Python Adapter、HY2 与已验收 L01/L02 分支。每用例独立四 namespace、原60s UDP idle、10s heartbeat/30s Adapter timeout，使用持久 TAP；基线双向 RAW 后静默确认，再等下一周期 ACK 对齐故障起点。仅操作私有 underlay veth 或指定 HY2 进程。无性能门槛、生产网络操作、自动救援重启。

| 用例 | 唯一故障变量 | 预期功能验证 |
|---|---|---|
| L03.01.01 | 两侧私有 veth egress netem loss 100%，12s | 至少一个 HELLO 无 ACK，原 Adapter/QUIC/UDP session 保留，撤销 netem 后新 ACK 与原 TAP 双向 RAW/Ping |
| L03.01.02 | 同一丢包机制40s | 两 Adapter 自然 timeout exit1、原 QUIC 真实断开、TAP 保留；恢复 underlay 后由 harness 明确启动新 Adapter，保留原 HY2 进程，观测新 QUIC/UDP request 与 L2 |
| L03.02 | 仅优雅停止并重启 HY2 Server | 保留 Client 和两个原 Adapter，观测 Client 内新 QUIC、Server 新进程及新 UDP request、新 ACK、L2 |
| L03.03 | 仅优雅停止并重启 HY2 Client | 保留 Server 和两个原 Adapter，观测旧连接关闭、新 Client QUIC/UDP request、新 ACK、L2 |

12s/40s 是功能故障窗口，不是恢复 SLA。短时丢包与进程重启用例不自动重启 Adapter；若现有实现不能恢复，保留错误日志，分析实际缺口后另设恢复用例。长时丢包用例明确重启两 Adapter（非自动恢复），不重启 HY2。固定源码 [core/client/reconnect.go](https://github.com/HyNetworks/hysteria/blob/c2b181e0b0e72b077e4b0b7297735af14d1f9929/core/client/reconnect.go) 是按新 UDP()/TCP() 请求触发重连，ClosedError 可先使旧 client 失效，下次请求才重连；不假定原 Session 对象自动恢复。QUIC 重建后 SessionID 可复用，不能要求全局唯一。用 server/client 连接事件计数、最新 server UDP request 及 ACK/RAW 验证新一代；peer 端口变化非必需。观察 qdisc、控制计数、PID、持久 TAP 快照、真实 RAW/Ping；最后显式删除 TAP、清理全部进程和 namespace。若 netem/观测前置失败归类 harness 阻塞，不直接归咎 Adapter。目标实机尚未执行。

### L03 R01 与 Server 重启专项

R01 L03.01.01/L03.01.02/L03.03 PASS，不重复；L03.02 在25s post-fault ACK等待失败，保留原判定。见 [R01实测记录](../results/P07/external-tap-quic-r01-v0.1.md)。后续仅针对Server重启，新增两个独立用例，共用观测函数，原用例保持不变。

| 用例 | 目标 |
|---|---|
| L03.02.01 | 默认参数，Server重启后延长自然观察至多65s；不重启Client/Adapter，不主动发额外探针；记录运行期UDP EOF、Adapter自然退出/原进程恢复；若双timeout，保留原TAP并追加3s无请求/无重连窗口 |
| L03.02.02 | 独立重复相同故障；若原Adapter均自然timeout且运行期EOF已观测，先3s无请求对照，再显式启动新Adapter，保持原HY2 Client，记录新请求/ClosedError/新QUIC/ACK，双向RAW/Ping及TAP身份；若原Adapter已自然恢复，验收原进程RAW/Ping并明确未覆盖timeout/restart分支 |

65s为观测上限不是恢复SLA；30s Adapter timeout与60s UDP idle/30s QUIC idle/10s QUIC keepalive仍为原参数。每个用例先等周期ACK对齐故障起点，打印wall_ms/mono锚点，旧Server优雅退出、新Server同地址/证书启动，始终检查旧Client与新Server/monitor存活。运行期EOF必须发生于Client未被清理时；EOF只是UDP接收循环失效的可见证据，不直接证明QUIC关闭原因或准确时刻。自然恢复替代路径不是双timeout后重接入的证明。被动窗口检查A侧本地转发socket的全部监控记录及两端连接事件，3s无流量不代表永久无重连。新连接须有新Server UDP request与Client count2，SessionID可复用；不强制新端口不同、不强制每次第一HELLO都失败（可能原Adapter已触发ClosedError）。保留原Adapter和原HY2，按实际结果再决定是否有必要做仅改变quic.maxIdleTimeout的对照；不修改StatelessResetKey或增加新协议。完整实测待执行。

### L03.02.01 / L03.02.02 R01 最终实测与 L03.02.03 对照

两项均 PASS：默认参数下两次运行期 EOF wall delta 39.9865200 / 39.9841169s（runner观测40.025266 / 40.015567s），两端Adapter约30s自然退出；3s无请求窗口无新连接。第二项保留Client进程，显式重启Adapter，首HELLO connection closed，第二HELLO触发count2、新Server UDP request、新ACK，双向RAW/Ping通过；TAP身份保留、清理PASS。详见 [实测记录](../results/P07/external-tap-server-restart-r01-v0.1.md)。功能性Server重启恢复已经验证，原25s FAIL保留，自动重启仍待L04。

L03.02.03 复用 L03.02.01 的同一观测函数、同一Server重启方式、同一65s上限和3s被动窗口，只增加 Client YAML 中 quic.maxIdleTimeout: 20s；Server配置仍使用默认30s。固定 HY2 v2.14.0 app/cmd/client.go mapstructure maxIdleTimeout → core/client/config.go 合法范围4..120s → core/client/client.go QUIC config；Server同样默认30s。依据 RFC9000 §10.1，协商有效idle期望20s（较小非零值，另受PTO规则约束）；Client keepAlivePeriod配置默认10s不变，但不保证底层实际PING发送时刻不变。Adapter 10/30s、UDP 60s、原版二进制/Adapter及其他用例均冻结。新用例不显式重启Adapter，若原Adapter自然恢复则照原函数验收RAW/Ping；若自然退出则只检测EOF与无请求窗口。输出 QUIC idle contrast configuration/result，保留 wall anchor、原始EOF、monotonic HELLO/ACK及相对基线的差值、自然退出角色。预期EOF约30s（相对40s提前约10s），不是硬性通过条件，不重试追求数值；若偏离则如实解释。只说明超时参数对检测时间的因果影响及是否支持10+idle假设，不能单凭该对照证明精确QUIC timer重置或Stateless Reset原因。无需重跑基线，若未来需要更多证据另议。目标容器尚未实测。

### L03.02.03 R01 实测与 L03.02.04 Server 单变量对照

L03.02.03 正式PASS，但Client配置20s时EOF wall delta仍39.97406884765625s（相对两次基线仅提前12.451/10.048ms），双Adapter约30s自然退出，3s无请求无重连，原Client/TAP保持，清理PASS。固定quic-go依赖源码已查明默认ChromeParrot将Client maxIdleTimeout固定30s，故本轮没有成功改变有效idle（源码推导，非握手直接观测）。保留历史预测与PASS，不将其作为20s有效idle的实验证据。见 [R01实测及源码链](../results/P07/external-tap-quic-idle-r01-v0.1.md)。

L03.02.04 相对L03.02.01默认基线仅改变Server quic.maxIdleTimeout=20s，初始Server与重启Server用同一配置；Client恢复全默认、ChromeParrot保持启用。根据固定源码Server不启用Client ChromeParrot路径，协商idle取较小非零值，预期20s。Client keepAlivePeriod配置10s、Adapter10/30s、UDP idle60s均不变；实际keepalive interval受idle/2及PTO下限影响。复用原server_restart_probe、65s上限、3s被动窗口，不显式重启Adapter；若原Adapter自然恢复则按原函数验证RAW/Ping。输出与三次已测EOF基线的差值、原始EOF/HELLO/ACK、退出角色。预期约30s，不是通过门槛；不追求反复测试直到命中预期，不宣称精确QUIC关闭原因/计时器重置已直接观测。原L03.02.03代码及历史输出保留；其他用例与清理不变。目标实机尚未执行。

### L03.02.04 R01 与阶段收尾（2026-12-09）

正式PASS。Server20s/Client默认30s（ChromeParrot保持），EOF wall delta29.971829833984376s，相对前三次提前10.014690166/10.012287066/10.002239014s；原Client运行，双Adapter自然timeout，3s无请求无重连，8份TAP快照身份保持，显式删除与清理PASS。此例不重接入，非恢复后数据面验收。第一条故障后HELLO相对9.970901790s与EOF相差约20.000928s，支持计时解释，非内部事件直接观测。详见 [最终对照记录](../results/P07/external-tap-quic-idle-r02-v0.1.md)。L03 CLOSED（8用例7 PASS、1历史FAIL，原FAIL不改判且后续专项解决恢复路径）；不再扩大超时专项。下一页从 [L04断点](p07-l04-resume.md) 接续，默认30s/10s/10s/30s/60s恢复，未实施L04。完整成果见 [收尾底本](p07-l03-closeout.md)。
