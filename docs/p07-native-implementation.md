# N02.03 / N03 / N04 原生实现设计与准入

2026-12-15 用户批准纯C + musl静态编译路线，N02.03 CLOSED。N03 候选源文件 prototypes/external-tap/native/adapter.c；N04 首次 amd64 build/ELF/ABI/CLI smoke 工作流 .github/workflows/p07-native-build.yml；脚本 scripts/p07-native-build-amd64.sh。尚未有构建日志或实机证据，不能宣称 N03/N04 验收通过。保持两个Python参考、v1.0及CLI v1.1、原HY2、网络配方不变，不合并main。

## 实现选择
- C11 + 目标Linux UAPI/POSIX；纯C单文件、单线程、poll 250ms、单调时钟毫秒精度、10s HELLO/30s控制超时，uint64计数。无第三方库，无业务路径主动malloc；不承诺libc内部无分配。
- 严格三要素 CLI：role在前，--tap NAME和--port PORT可交换顺序，不接受重复选项、额外参数、非法名称或端口；独立--help不算业务配置。语法错误exit2，设备/系统调用错误exit1；正常TERM/INT exit0，控制超时exit1。保留JSON Lines事件、字段及计数；错误诊断stderr，非Python traceback。TAP名称JSON转义。
- Linux ifreq、TUNSETIFF/TUNGETIFF等目标头文件定义；不硬编码amd64布局。先检查已有设备/UP，后校验身份、TAP、persist、单队列/no vnet header；不自行配置MTU/网桥。root预检竞态不保证原子attach-only。
- Client bind(0)后检查本身端口不是目标业务端口；若碰撞关闭重试至多16次，失败退出，不会向自身发HELLO。不能保证为其他通道预留未监听端口；部署层仍负责统一端口规划。Server固定监听并自动学习peer。不增加地址/心跳/MTU参数。
- 固定1515B缓冲（1514+1），UDP及TAP截断的超长数据仍按长度拒绝；一次数据报或帧对应一次完整写入，短写失败，不补发剩余字节。保留原控制消息优先处理顺序及未ready行为。当前采用阻塞I/O，如参考实现；压力/阻塞行为未验收，信号处理不使用SA_RESTART，EINTR可中断或重试。异常路径仍需测试。
- 编译流程先amd64，Ubuntu24.04 CI 使用发行版musl-tools及linux-libc-dev，记录实际软件包版本和编译器日志。仅将Linux UAPI目录加入musl头文件搜索，避免混用glibc头文件。-Os/-static/严格warnings/strip，ELF无INTERP/NEEDED/DYNAMIC；目标ABI探针单独构建，CLI负向检查不操作现存TAP。当前工具链包版本尚未锁定，非可复现交付声明；N07再冻结多架构工具链。
- Actions现有checkout/upload-artifact固定提交沿用。CI不执行TAP功能，不动实机容器。Artifact仅供候选测试，不发布Release。

## 后续门禁
N03源代码/编译检查，N04实际musl构建及ABI证据；日志通过后 N05 采用最新Python adapter-ports.py/native 双方向混合及native/native，独立安装候选、临时配置，不覆盖参考；N06复用R02/R03.I/M及N02多通道/权限/边界，包含动态端口、信号、异常等价性；N07 amd64/arm64/ARMv5软浮点等目标实际构建/运行及资源观察，架构与ABI以目标为准。L04.03–05及F01仍待完成。

## N04 首次构建失败与最小修订（2026-12-15）

Run 49509325523/job 152419624833，工具链安装和脚本语法通过；musl 1.2.4-2、GCC13.3.0、Linux UAPI6.8.0-155.155。证据 artifact 16862124138（ZIP3301B，Actions SHA256 2b4b5843618faa16ef61e9339de14feac985c410e8ad0d7bb9fe8696d79f7dab）内 compiler.log 明确报告 adapter.c:177 TUNGETIFF 隐式 long unsigned int→int overflow，-Werror=overflow。musl ioctl request 参数为int，TUNGETIFF 0x800454d2 最高位为1。修订为显式 (int)TUNGETIFF，目标 Linux/GCC ABI 保持32位请求位模式；不关闭-Werror、不硬编码请求值、不改业务。另仅在编译失败时将已归档的 compiler.log 输出到 Actions 控制台并保留原退出码，便于诊断。首次FAIL保留；新构建待审核，N03/N04仍未验收。

## N04 首次成功、N05实施

[N04验收](../results/P07/n04-native-amd64-v0.1.md) CLOSED（仅构建/ELF/ABI/CLI），候选42,656B。N05 runner scripts/p07-n05-interoperability.sh 从N02单通道衍生，参数 client profile/server profile/python path/native path；各端按profile交付精确hash，临时client YAML沿用同号19002。矩阵native/python、python/native、native/native；每组完整RAW1514/ARP/DF1500/TCP/UDP、权限/端口契约、日志和清理。原参考及部署文件不改，N05待实机，N06/N07待实施。

## N05 收尾与 N06 回归（2026-12-15）

[N05实测](../results/P07/n05-interoperability-v0.1.md) CLOSED，三组全PASS。冻结同一42,656B候选继续N06，暂不改变C/Python/部署文件。按顺序：N06.I 本地接口复测（由已PASS R03.I衍生，固定业务端口19002、读取实际client bind，非root/零capability及exe身份，额外拒绝1515/2048/65507B UDP；13/14/64/1514边界，peer、未ready、正常信号、控制超时、TAP身份），N06.S 启动/超时及peer恢复（R02等价），N06.M MTU回归（R03.M等价），N06.D 双通道（N02.02等价）。后续再核定root、异常及动态端口碰撞等边界；本地超长UDP不代表超长TAP出站已覆盖。新增 scripts/p07-n06-interface.py 只接受已知hash的临时native二进制，需root测试工具，被测程序hy2-tap，HY2不启动。脚本待语法与实机验收；N06其余runner待准备，N07待实施。

## N06.I 收尾与 N06.S 准备

[N06.I实测](../results/P07/n06-interface-v0.1.md) CLOSED；两角色本地接口及超长UDP拒绝全部PASS，正常/超时退出、身份保留，未覆盖超长TAP出站。N06.S runner scripts/p07-n06-startup-acceptance.sh 从R02衍生，使用N05临时同端口配置与精确native hash；五组场景，HY2先启动，Adapter先后启动/超时/显式新代/仅HY2 client重启；检查实际exe、动态bind、退出码与原设备/config hash，完整L2复测。实际Peer端口变化若未出现仅记录观察，不宣称验证。新runner尚未语法或实机验收；HY2未启动时Adapter行为另在L04.04或额外边界验证。

## N06.S 收尾与 N06.M 准备

[N06.S](../results/P07/n06-startup-v0.1.md) 五场景全PASS，CLOSED。N06.M runner scripts/p07-n06-mtu-acceptance.sh 从R03.M衍生，使用已验收native、临时同端口配置、实际exe与端口核验；1400/1400、1280/1280、1500/1280、1500/1500四组，保留原不对称探针为观察，MTU由部署层设定，原配置及MTU1500恢复。暂未语法/实机验收，不覆盖运行中MTU变化或超长TAP出站。N06.D及额外边界随后。

## N06.M 收尾与 N06.D 准备

[N06.M实测](../results/P07/n06-mtu-v0.1.md) 四组PASS，CLOSED；MTU部署层职责不变。N06.D runner scripts/p07-n06-dual-acceptance.sh 从N02.02衍生，仅dual模式、精确native hash、实际exe/权限/端口检查、原有主通道完整L2及12帧双通道交错隔离，新增每通道双向统计闭合门禁。临时第二TAP/Bridge与client配置，原配置不改；脚本待语法/实机。N06剩余边界及N07随后。

## N06.D 收尾与 N06.E 额外边界

[N06.D](../results/P07/n06-dual-v0.1.md) 全PASS，N06.I/S/M/D四项全部CLOSED。N06.E scripts/p07-n06-edge.py 专项：必须由unshare --net在新的只有lo的网络命名空间运行，校验与父netns不同；临时MTU4096独立TAP（无Bridge），两角色直接AF_PACKET注入1514/1515/2048/4096/1514，检查出站观测、UDP接收及精确计数；另测Server端口已占用、Client本地UDP监听延迟建立。collision模式仅在隔离netns调整ip_local_port_range至40000..40001，预检另一端口被占时bind(0)只得目标端口，验证候选退出1/无HELLO/无占用残留；目标被真实peer占用时另一端口可用。失败分支重试次数依据源码，非系统调用跟踪。恢复原范围；不改外部sysctl、原TAP/Bridge、HY2或C源码。测试local/collision可分开，若容器不允许unshare或sysctl写入，记录BLOCKED并换隔离环境，不在现有网络空间修改范围。脚本待语法/实机。真正HY2延迟启动仍归L04.04；高负载/阻塞/长期稳定性不宣称通过。

## W01/W02 工作流实验环境

用户确认原pve:hy2-test已销毁，暂不重建。[W01/W02配方](workflow-network-lab.md)已准备；复用P01.01及冻结N06.E脚本/ELF，Actions新VM执行，core门禁与扩展topology分别记录，local/collision分别验收。待首次CI证据；不改C/Python及native-build。

W01 首次准入全PASS并CLOSED（[记录](../results/P07/w01-network-lab-v0.1.md)）。W02首轮exec权限拒绝，业务尚未执行；最小修订edge runner以root临时交付并校验服务用户可执行，C及实验逻辑不变，待重跑。

## N06 综合收尾

[W02/N06.E](../results/P07/n06-edge-v0.1.md) 两模式全部PASS；[N06综合收尾](../results/P07/n06-native-closeout-v0.1.md) CLOSED，冻结C业务实现及已验收amd64 ELF，不改变源码、参考或部署。W03自动化接口回归、N07多架构、L04.03–05与F01仍待实施；不宣称生产、压力或长期验收。

## W03 本地自动化回归

已准备[W03配方](workflow-network-lab.md)，原N06.I harness不改，以临时netns/Bridge/Persistent TAP接入现有W01/W02工作流，client/server各独立日志和判定。同一冻结amd64 ELF；待CI验收，N07/W04通用候选和多架构尚未实施。

W03 本地自动化迁移CLOSED，[实测](../results/P07/w03-interface-regression-v0.1.md)。N07/W04 [多架构方案草案](p07-n07-multiarch-plan.md)已准备，先评审候选输入与跨架构ABI，再执行构建；未修改C及测试脚本。

N07.01候选身份解耦及amd64新构建对照工作流已准备，待CI；C、原build脚本不变。

N07.01 CLOSED；N07.02 [双架构候选](p07-n07-multiarch-plan.md)已准备，amd64/arm64原生构建及W01/N06.I/E待CI，C不变。

N07.02 [LP64双架构](../results/P07/n07-lp64-native-v0.1.md) CLOSED；N07.03 [官方Kirkwood ARMv5 toolchain](p07-n07-multiarch-plan.md)交叉构建配方待CI。C不变，真实目标实机另行验收。

N07.03首次编译/ABI/QEMU CLI全PASS，[记录](../results/P07/n07-armv5-cross-v0.1.md)。N07.03.A补充Thumb ISA属性与映射审计待CI，C保持冻结；N07.04实机未开始。

N07.03/A [补充指令审计](../results/P07/n07-armv5-isa-audit-v0.1.md) CLOSED（构建范围）；N07.04.01目标机只读预检脚本已准备，实机未执行。

N07.04.01 ARMv5 SandPlug [原生CLI](../results/P07/n07-target-armv5-preflight-v0.1.md) CLOSED；N07.04.02临时TAP/control两角色专项待实机，低资源串行，不改C。

N07.04.02 [SandPlug控制面](../results/P07/n07-target-armv5-control-v0.1.md) CLOSED；N07.04.03复用N06.I/E、现有非root账户参数、独立ARMv5数据面runner待实机及LP64回归。C不变。

N07.04.03 [ARMv5数据面及共享harness回归](../results/P07/n07-target-armv5-data-v0.1.md) CLOSED；N07.04.04独立低速资源观察脚本待实机。C不变。

N07.04.04 [SandPlug资源基线](../results/P07/n07-target-armv5-resource-v0.1.md) CLOSED；ARMv5本地实机N07.04.01–04全PASS。ARM64目标预检、N07.05长期归档待实施；C及测试脚本不变。
