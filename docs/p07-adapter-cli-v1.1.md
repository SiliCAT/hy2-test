# Adapter 用户配置接口补充规范 v1.1

2026-12-15，用户批准的三要素方案经 N02.01/.02 验收，正式冻结。补充 p07-adapter-interface-v1.md 的 CLI 与本地端口约定；其余业务、协议字节、帧范围、日志、MTU职责、控制超时及Peer语义均不变。v1.1是配置接口规范而非线上协议新版本。

必填：hy2-adapter client|server --tap NAME --port PORT。名称ASCII 1..15字节且满足Linux设备名称约束；端口整数1..65535，实际可绑定性由权限/占用决定。没有默认TAP或默认端口。不开放地址/MTU/心跳/超时，不需要配置文件。
- Client：单UDP socket，bind 127.0.0.1:0（内核分配），目标及认可的ACK/data peer 127.0.0.1:PORT。日志报告实际bind。
- Server：单UDP socket，bind 127.0.0.1:PORT，初始无peer，合法HELLO学习完整源端点；保持旧版动态更新行为。
- HY2 Client配置 UDP forwarding listen=127.0.0.1:PORT_C、remote=127.0.0.1:PORT_S，timeout60s。推荐PORT_C=PORT_S（不同网络命名空间），非协议强制。HY2 Server允许UDP及目标访问即可，不需要Adapter专用配置；QUIC监听独立。
- 每通道一对Adapter、一个独立TAP/业务端口映射，多通道可复用HY2进程。不得将多个逻辑Client合并到同一个Server Adapter端口；无认证/防重放升级。
- 动态端口不应与本地目标业务端口相同。当前候选仅bind(0)，N02实验HY2先启动；如果HY2尚未绑定且目标端口在ephemeral范围，可能自占。Native设计需审查避免自占或由部署明确约束，并纳入后续启动验收，不在本轮修改Python。
- 参考：prototypes/external-tap/adapter-ports.py blob ce0a02343b2055ffba2976fe8d98a4f1bd97e1e8，SHA256 5069b22ed3766505f4680be9bf3d9232abcb32f1d7779efe0884737544131f17。旧adapter-independent.py 3d394ff5670ad3bafd82cc155d7a6b043fd41968 作为R01–R03历史可执行参考原样保留。新候选只验证CLI及单/双通道；完整R02/R03等价性在native阶段覆盖，不宣称本次重跑所有原型验收。
- 证据 results/P07/n02-port-contract-v0.1.md。编译语言待N02.03决定。
