# L04.02 独立实例 Adapter 候选 v0.1

状态：SRC 候选，未实机验收。原 adapter.py（blob 54a9d0faed06ec5074db2a87352ff27f1509f641）及旧 runner 不变；新增 adapter-independent.py。运行身份由部署层选择；无 UID 限制、无升降权。Linux amd64 ABI 沿用；OpenWrt/ARM 实机与移植不在当前验收范围。

局部设备准入：预先存在、管理 UP；TUNSETIFF 后 TUNGETIFF 核对名称、类型、持久性、单队列、无 vnet header 及 ifindex。NO_PI 由原 TUNSETIFF 请求；TUNGETIFF 的 NOFILTER 与 NO_PI 位重用，不以该位独立证明原配置。系统部署层预先保证 TAP ABI/MTU、bridge 归属及本地拓扑配置完成；Adapter 不主动设设备属性、不依赖 bridge 名称或 networkd。特权root precheck 与 ioctl 非原子；不承诺竞争条件下绝对不创建设备，未通过的临时非持久 fd 关闭，不调用 TUNSETPERSIST 或手工删除。强制防创建依赖部署层移除 CAP_NET_ADMIN。固定 Linux v6.12 参考：https://github.com/torvalds/linux/blob/v6.12/drivers/net/tun.c 与 include/uapi/linux/if_tun.h。

去除 --activate-file 和跨端共享文件；本地接入完成后启动控制，HELLO/ACK 建立后数据面立即启用；未建立时本地合法帧可丢弃并计数，入站未建立帧按原规则计 invalid。不引入缓冲重传、额外握手或远端状态机；UDP ACK 与数据乱序/丢失仍可能造成早期帧丢失。保留原 HELLO/ACK、10s/30s、peer更新、固定端口、帧14..1514及信号语义。TAP_ATTACHED 替代误导性的 TAP_CREATED，保留 READY / DATA_ENABLED / SUMMARY。新实现尚未 Python 编译或实机验证。

建议单变量顺序：
- L04.02.01 候选准入：两端 root 和 hy2-tap 接入已有 TAP，缺设备均非零退出且设备无残留；nobody 拒绝；确认拓扑身份不变。控制超时之前显式 TERM。
- L04.02.02 配置隔离 Overlay IP 及部署原 HY2/TLS，单独验证本地转发配置和 underlay 路径。
- L04.02.03 无共享文件双端控制与双向 RAW 1514 B、ARP、MTU1500 DF ping、TCP/UDP；只在双端 READY 后触发正式测试流量，记录 early drop，不宣称可靠启动期帧交付。
- L04.02.04 归档；独立启动顺序及自动恢复留 L04.04/05，systemd unit 留 L04.03。

## L04.02 实机收尾（2026-12-15）

[验收记录](../results/P07/l04-independent-adapter-v0.1.md)：.01 root/non-root 准入、.02 原版HY2及1514B UDP echo、.03 两独立容器非root RAW/ARP/DF ping/TCP/UDP、清理均PASS；.04 冻结功能基线，候选成为已验收 Python 参考实现。Server unready_drop=2 保留启动前丢弃语义。原 adapter.py 不变。自动服务恢复仍待 L04.03–.05；root完整数据面、OpenWrt/ARM未验收。
