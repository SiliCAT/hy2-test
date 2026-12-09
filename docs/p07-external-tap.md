# P07-X — 外置 TAP Adapter 最小原型 v0.1

2026-12-09 路线：先组合已通过的 P01.01、A00、A01，验证真实二层功能，不预先要求 A02/A06/P03/P04 全矩阵。原型不是生产级成品，也不替代尚未通过的 P06/P07 总验收。

## 原型边界

Python 3 标准库，Linux amd64、容器 root、非持久 IFF_TAP | IFF_NO_PI；单 peer，普通无 VLAN 标准 Ethernet 帧长度 14..1514 B（允许 TAP 未填充的短帧），不添加 frame header、不进行 IP 解析、重传或性能优化。VLAN/jumbo、其他平台、生产权限、多个远端、复杂故障恢复未纳入本轮。原版 HY2 直接复用 P00 Artifact 16258009559，不编译新 HY2 或 dtq。没有持久服务或容器配置修改。

固定 loopback：A adapter 19001 ↔ HY2 forwarding 19002；B adapter 19003 ↔ HY2 动态 outbound peer。A 每 10s 发 8 B HELLO（DTQTAP01），B 仅从 HELLO 学习/更新回程 peer 并返回 8 B ACK（DTQACK01）；A 收到正确来源 ACK 后 ready，B 完成首次 HELLO 后 ready。控制数据与 Ethernet 最小 14 B 长度互斥，不写入 TAP；这是本地 adapter 应用控制，不改 HY2 协议。普通数据帧不附加任何 metadata。超过 30s 未获控制消息则明确失败退出，不做自动重启或承诺可靠恢复。HELLO/ACK 是周期保活提案；首轮短功能验证不等于超过 60s 空闲、断链、回程端口重建已通过。仅用于隔离本地 socket；没有独立的本地 peer 认证，不可暴露于非受信任本地进程。正式部署需另行确定权限、认证及恢复策略。

## 隔离拓扑

四个独立 namespace：

- Edge A/B：underlay veth MTU1500 10.200.0.1/24 ↔ 10.200.0.2/24；HY2 server 19000，CA/SNI 验证、临时密码、禁用 update check、60s UDP timeout。每端 br0 只包含 tap0 与 brp；绝不桥接 underlay。
- Host A/B：分别通过独立 veth eth0 接到本侧 br0，MAC 02:00:00:00:01:01 / :02，overlay 10.201.0.1/24 / .2/24。无默认路由；所有数据限于测试 namespace。真实 Ethernet 帧经过 Host→veth→bridge→TAP fd→Adapter→HY2→Adapter→TAP fd→bridge→veth→Host。
- TAP 先创建、控制面握手，再接 bridge 并 up；两端均完成配置、验证 TAP UP/LOWER_UP 和进程存活后，runner 创建共享的临时本地 activation file，两个 Adapter 分别报告 DATA_ENABLED。控制面 READY 不等于数据面 READY。屏障前不读取 TAP fd（可能已有内核排队帧），收到普通数据报则明确报错，不吞掉 EIO。文件在本次临时目录中，通过只进入 network namespace 的 nsenter 保持可见，不涉及线上协议。Linux 自发控制流量可能存在，不将 raw B→A 误称为完全没有 A 的其他应用/内核帧。

## 首轮验收

| ID | 功能 |
|---|---|
| P07-X01 | 两端真实 TAP 创建、HELLO/ACK、READY |
| P07-X02 | 独立四 namespace、bridge 仅 TAP/veth、无默认路由；双方 TAP UP/LOWER_UP 后共同启用数据面 |
| P07-X03 | B→A 原始广播实验 EtherType 0x88b5，1514 B 逐字节一致 |
| P07-X04 | A→B 同上，不依赖 echo |
| P07-X05 | 两边 ARP 邻居 MAC 核对；IPv4 双向 1472 B ICMP payload + 28 B IP/ICMP header，DF，MTU1500 |
| P07-X06 | TCP A→B 1024 B 内容 + ACK 回程逐字节校验 |
| P07-X07 | UDP B→A 1024 B 内容 + ACK 回程逐字节校验 |
| P07-X08 | Adapter 正常退出、帧统计及非持久 TAP 删除、HY2 正常退出 |

最终必须另见四 namespace 清理、guest delivery cleanup、两个退出码 0；8/8 不包含清理失败的豁免。帧统计包含内核背景帧，不是纯测试数据计数；不以两端统计完全相等替代独立逐字节校验。失败时输出已执行用例及相关进程日志，不自动放宽权限或修改系统。

## 运行

管理端从固定测试分支检出，先 bash -n 与 Python compile（不生成 pycache），然后：

```bash
set -o pipefail
bash scripts/p07-external-tap-deliver.sh REMOTE:INSTANCE \
    /tmp/github-actions-artifact-16258009559.zip \
    2>&1 | tee /tmp/hy2-p07-external-tap.log
```

交付脚本固定 ZIP/二进制 SHA256，记录 Adapter/runner 源码 hash，容器再验证 HY2 及 Adapter；仅临时目录。运行结束销毁进程、namespace、证书、认证和临时交付文件。首轮 2037ae9 实机 X01 PASS、X02 FAIL，见 [初始化时序故障记录](../results/P07/external-tap-startup-v0.1.md)。第二轮 d4c2673 实机 8/8 PASS，见 [功能验收记录](../results/P07/external-tap-functional-v0.1.md)。冻结 Adapter 与原功能 runner；用户确认先验证现有能力，再根据缺口修订。下一步 [生命周期专项](p07-external-tap-lifecycle.md)，不启动性能优化。

## 后续架构决策

上文非持久 TAP 为历史 P07-X 实测设计，不追溯修改；L01/L02.01/L02.02 已通过。目标使用模式改为外部管理 Persistent TAP，原 Python Adapter 保持冻结，L02.03 验证既有设备接入与生命周期解耦。见 [工作原理与架构决策](p07-architecture-principles.md) 和 [生命周期专项](p07-external-tap-lifecycle.md)。
