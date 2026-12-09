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

每项期望功能标记、四 namespace 清理、CASE exit 0、guest delivery cleanup 及 delivery exit 0。L02.01 两 Adapter exit 1 是预期且须由 runner 验证；不等同于 runner exit 1。暂停进程在异常清理时先 SIGCONT，再终止并删除 namespace；任何清理错误均保留失败。R02 已通过 L02.01 / L02.02；L01 待严格空闲窗口与恢复功能回归，日志为最终判定依据。无资源/性能阈值，不触发新二进制构建。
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

预期 Data quiet confirmed、Idle observation DATA=0 / HELLO与ACK各至少7、post-idle B→A/A→B RAW及双向DF Ping PASS、L01 exit 0与完整清理。当前R03尚未目标实机验收；若失败先根据新字段识别背景帧，不调整Adapter。
