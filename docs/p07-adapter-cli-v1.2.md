# Adapter CLI v1.2 — UDP 地址显式配置

2026-12-15 用户批准 E07.D01/D02：只增加部署自由度，不增加业务职责。D03 MTU、网络隔离、HY2 ACL、用户认证均归部署层。不改变协议 v1、TAP、帧14–1514 B、控制10/30s、计数、退出或 HY2。

兼容模式原样保留：
```
hy2-adapter client --tap tap0 --port 19002
hy2-adapter server --tap tap0 --port 19003
```
显式模式：
```
hy2-adapter client --tap tap0 --bind 10.251.0.11:0 --peer 10.251.0.10:19002
hy2-adapter server --tap tap0 --bind 10.251.0.11:19003 --allow-source 10.251.0.10
```
两种模式互斥，参数可换序，不接受重复、缺项或角色错误参数。仅数字 IPv4；拒绝0/8、224/4及更高地址、DNS、IPv6、CIDR及 wildcard；部署层负责可用单播地址（含子网广播判断）、路由与权限。Client bind 端口0或1..65535，peer端口1..65535；Server bind端口1..65535，allow-source单个IPv4。Client 固定绑定端点不能等于 peer；动态端口仅在完整本地端点等于peer时重试（最多16次），不同IP同端口合法。Server 只接受指定来源IP的HELLO，学习完整动态peer；业务及ACK仍精确匹配完整peer。日志 bind/peer/old/new 输出实际IPv4，不改变JSON schema。allow-source不是认证或ACL；不提供多公网用户隔离。部署层须确保每通道独立授权，MTU1600仅建议，不设代码门槛。

D04 新候选，未验收；旧v1.1 commit与三架构ELF保留。沿用原三种构建配方，新增CLI正反例；ARMv5新产物不再要求等于旧ELF hash，仍保留工具链/ISA/ABI/QEMU及新hash证据，历史复现使用原commit。D05原N06.I/E回归；D06跨namespace真实双向帧、地址过滤、动态peer、同端口不同IP及固定bind；D07共享HY2多L2隔离由实际部署验证。D06/D07尚未执行，不宣称PASS。E07.01旧候选已实机双端hash/CLI通过；E07.02起暂缓，待新候选准入。
