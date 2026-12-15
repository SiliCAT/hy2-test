# R01–R03 编译前原型准入专项 v0.1

2026-12-15 用户确认：先完成 R01–R03，再讨论编译型 Adapter；主要部署场景为嵌入式 OpenWrt，musl 静态链接为交付目标。冻结 Python 参考实现，不提前决定 C/Nim，不修改上游 HY2。L04.03–05 正式服务/启动/自动恢复留编译型实现等价验收后。原计划性能/压力边界不扩张。

## 接口与 MTU 决策

TAP MTU 由系统部署层决定；两端及接入拓扑推荐一致，不在 Adapter 内设置、协商或绑定某一 MTU。固定帧长度准入 14..1514B（不含FCS），不是固定帧长度；未建立控制时本地合法帧丢弃计数。1514B 是当前能力上限，非完整 VLAN1500/Jumbo 支持。保持 HELLO DTQTAP01 / ACK DTQACK01、心跳10s、控制超时30s、UDP idle60s及单peer语义。Linux TAP ABI、本地UDP Forwarding业务契约、HY2线上协议分别维护。官方版本替换不保证未来任意版本兼容。

## R01 官方二进制替换

官方 app/v2.14.0 release 2026-11-15T01:17:25Z，tag commit 前缀 c2b181e；官方 amd64 asset ID 749374869，25149602B，GitHub API digest SHA256 fc25edff9948708cb00a4ff01f3bccde677660aca050133bb1ad46c6860362d2。
URL: https://github.com/HyNetworks/hysteria/releases/download/app/v2.14.0/hysteria-linux-amd64
原研究产物 SHA256 eb4d9a6a29a04a6c6324d7e557db37f8b59a1d634df8afedf7e2ce4e2d8e587c，25170082B。版本相同不等于字节、构建工具链或实际依赖相同；记录 version 输出。API digest 为来源一致性校验，非独立签名。保持配置、TLS、Adapter、MTU、地址不变，官方产物并列安装 hysteria-official-v2.14.0，旧 hysteria 不覆盖。R01.00 自编译/自编译已有 L04.02.03 实测。R01.01 官方/自编译、.02 自编译/官方、.03 官方/官方，复用 R1 RAW、ARP、DF1500、TCP/UDP、权限、计数及清理断言，失败停止。新增两个 runner，原R1不变。尚待实机，未确认官方版本恢复行为或跨版本兼容。
运行 scripts/p07-r01-official-matrix.sh，需同目录 p07-r01-l2-acceptance.sh，环境变量 DTQ_CLIENT、DTQ_SERVER、DTQ_UNDERLAY_CLIENT、DTQ_UNDERLAY_SERVER，现有两实例及冻结配方，证书未过期。官方产物保留供后续实验；无永久unit。

## R02 独立启动状态

不建永久服务，仅用冻结 Python 版本：client/server 先启动（间隔小于30s）、缺对端超过30s控制超时非零退出、显式重新启动、peer变化（新来源HELLO）后重新收发。分别检查进程、TAP身份、控制状态及RAW/Ping恢复。区分已有HY2按需重连路径和待验收自动恢复。R02 尚未实施。

## R03 本地接口契约与 MTU 适应性

独立UDP测试对端覆盖正确控制、错误/未知消息（长度14..1514的任意字节仍属于候选数据帧，不是未知控制码）、未ready帧、13/14/1514/1515B边界、超时、TERM/INT、peer约束。分别观察Adapter边界与Linux转发。MTU M01=1500已验收，M02=1400 RAW1414/DF1372，M03=1280 RAW1294/DF1252，M04=1500/1280 观察（非要求所有大帧通过），M05恢复1500并回归；仅实验设备运行期临时修改，保存基线/恢复检查、不改变冻结文件，遇失败停止且恢复。R03尚未实施。

R01–R03 通过后评审独立接口规范与编译型实现；不预先宣称 C/Nim、多架构或OpenWrt已可用。不合并main。

## R01 收尾、R02 实施（2026-12-15）

[R01 实测](../results/P07/r01-official-hy2-v0.1.md) CLOSED。后续使用官方双端v2.14.0。R02 runner scripts/p07-r02-startup-acceptance.sh 由R01验收衍生，五个独立场景 client-first、server-first（首端12s未ready后启动对端）、client-timeout、server-timeout（自然exit1，显式新代接入并复用完整功能测试，覆盖.05）、peer-change（只重启HY2 Client、保留两端Adapter PID，观测PEER_CHANGED；如端口复用或无marker则仅记录未证实动态变化，R03独立UDP对端定向验证）。两端HY2先ready，未验证本地HY2延迟启动；留L04.04。临时unit无自动重启，沿用原配置及清理。R02尚未实机；R03未实施。

## R02 收尾、R03.I 实施（2026-12-15）

[R02 实测](../results/P07/r02-startup-v0.1.md) CLOSED；五场景PASS，双端自然超时exit1、显式新代恢复，HY2 Client重启时Server peer 39619→41989，Adapter PID不变。R03.I 新脚本 scripts/p07-r03-interface.py，在各实验容器以root运行测试工具，实际Adapter以hy2-tap零capability运行；不启动HY2、不改网络配置。测试UDP ingress 13/14/1514/1515及64B、TAP egress 64/1514、未ready丢弃、错误控制与peer、Server主动更换peer、Client TERM/Server INT、有效数据不能延长控制超时。短帧通过TAP注入与实际内核捕获分开解释；TAP端超限帧不强制在MTU1500下注入。等待实机；R03.M随后单独实施。已知脚本尚未实机及语法验证。

## R03.I 收尾、R03.M 实施（2026-12-15）

[R03.I 实测](../results/P07/r03-interface-v0.1.md) CLOSED，双角色PASS。14/64/1514B UDP→TAP、64/1514B TAP→UDP、13/1515B入站拒绝、控制/peer、正常信号与有数据仍超时均通过。R03.M runner scripts/p07-r03-mtu-acceptance.sh 从R01衍生：每个场景先校验两端原MTU1500，再临时设置tap0/br-test；使用官方双端HY2与冻结Adapter、共用较小MTU的双向RAW/DF/ARP/TCP/UDP，1500/1280另外观察大侧1500B DF ping，不把结果预设为失败或成功。每组清理并恢复1500、比较设备身份（包括eth1）及原配置哈希。故障/INT/TERM尝试恢复，SIGKILL/宿主断开不能保证。M05恢复后完整回归。尚未实机或语法验证；R03未结项。

## R03.M 与编译前专项正式收尾（2026-12-15）

[R03.M](../results/P07/r03-mtu-v0.1.md) CLOSED，四组1400/1400、1280/1280、1500/1280、1500/1500全部PASS；恢复1500及设备身份。非对称额外1500B DF ping成功2/2，仅为ICMP观测，未抓包证明回程无分片。R01–R03 CLOSED；[接口行为规范 v1.0](p07-adapter-interface-v1.md) 冻结，原Python源码不变。下一步N01/N02编译型方案与移植复杂度评审，语言未决定；不提前编写候选、不合并main。

## N02 配置收敛

R01–R03保持CLOSED。新增 [三要素接口准入专项](p07-n02-port-contract.md)，独立候选，不改冻结参考；先单通道、再双通道实测，随后C/Nim评审。

N02.01/.02 已CLOSED，[CLI v1.1](p07-adapter-cli-v1.1.md)冻结；N02.03待评审。原R01–R03保持CLOSED。

N02.03 CLOSED，纯C+musl静态路线；[N03/N04](p07-native-implementation.md)候选及构建准入已准备，待CI证据，不修改Python。
