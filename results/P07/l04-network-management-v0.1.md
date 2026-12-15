# L04.01 系统网络管理专项收尾 v0.1

2026-12-15；CLOSED。独立两端 Debian 13.8 / systemd 257.13 / Linux 6.12.118 非特权 Incus 容器。前置 L04.00 PASS；[机制研究](../../docs/p07-l04-network-management.md)。不部署 HY2，不运行完整 Adapter。

| 子阶段 | 结果及实测依据 |
|---|---|
| .01 | SRC：选择 networkd 原生四文件；云镜像 cloud-init 直接生成 /etc/systemd/network/10-cloud-init-eth{0,1}.network，/run/systemd/network 空，networkd active/enabled |
| .02 | 双端 RC0，networkctl reload 后创建 br-test/tap0，configured / 管理 UP / NO-CARRIER，MTU1500，persist=true，pi/vnet_hdr/multi_queue=false，STP=no，tap0 是唯一 bridge 端口；underlay DF1350 双向各3/3，RTT avg 0.047/0.046 ms |
| .03 | 双端 RC0；新增系统用户 hy2-tap（本地 UID/GID989），[Tap] User=hy2-tap；显式删除旧 TAP 后 reload 重建，Netlink user=hy2-tap；授权接入成功，nobody 接入 EPERM，缺设备 EPERM 且无设备残留；CapPrm/CapEff/CapAmb 均0；关闭FD后 persistent、master、MTU、UP 保留，路由未变；未重跑 ping |
| .04 | 双端 RC0，各两代普通用户进程，合计4次接入/脱离；无FD时 TAP/Bridge NO-CARRIER、DOWN、port disabled，有FD时 LOWER_UP、UP、port forwarding；两个设备 ifindex/MAC/MTU、master 全程不变；仅测试正常关闭FD |
| .05 | 双端顺序完整重启，PASS BOTH INSTANCES；四文件 SHA256 不变，systemd running、0 failed units；设备/owner 自动重建，无手工补建；非root接入通过，关闭FD保留；bridge 仅 tap0；DF1350 双向各3/3，RTT avg 0.060/0.055 ms；ifindex 改变，MAC 在这次重启中不变，不外推普遍稳定性 |
| .06 | 四文件从已执行的配置重建，计算 SHA256 与 .05 双端重启前后四个实测值完全匹配，冻结于 prototypes/external-tap/deploy/networkd/ |

networkd 启动时两条非致命权限警告：不能增大 general netlink receive buffer、不能加载 sysctl monitor BPF；均标注 ignoring。无证据影响当前功能，不扩大容器权限。无 overlay IP、无实际隧道帧传输，不宣称 L04.02/03 或弱网性能已验收。

## 证据索引

控制台附件副本（非 tee 原始日志）：
- .01 预检 12869 B SHA256 9178b30cd91fb2c3533d91c9f5c98ac12155c8e032f96fe02e51e2a4ada3a1aa
- .02 24476 B SHA256 521225511c8a48107efe418d523bf611b692046b1a7d713a1e59b0d6333277e7
- .03 13661 B SHA256 9492fe41d870fb6655d787ea23c6396eab5d67c22fac136c0eda6cde9bd33244
- .04 会话中直接粘贴文本，无单独附件哈希
- .05 11144 B SHA256 adfc890fc9189860c87272b93aac61c02c6ee9eb5d53f44bd2c98f08c7379567

完整日志、实际网络地址及MAC不提交公开仓库。配置可复用但不绑定用户数字UID。此次不修改旧 Adapter 或 HY2。

## 运行身份原则（用户确认）

同一 Adapter 支持 root / non-root；身份与权限由部署层决定，不主动升降权、不强制 UID。Debian 推荐 hy2-tap + 无 capability；OpenWrt/procd 可按环境选择 root 或普通用户，尚未实测。非root实验已证明内核拒绝缺设备创建和未授权接入，不等于完整隔离。特权 root 的 TUNSETIFF 可在设备缺失时创建；新实现须先检查现有设备，拒绝缺失并核对接入结果；检查与 ioctl 之间仍有竞态，不宣称特权root强制attach-only。具备条件时由部署层移除 CAP_NET_ADMIN。系统仍独占设备管理职责。具体 root/non-root Adapter 对照验收留 L04.02。

下一步 L04.02：保持原冻结程序和旧runner不变，设计最小独立实例衍生实现，消除共享激活文件并验证本地设备准入、HELLO/ACK 和双向数据面。
