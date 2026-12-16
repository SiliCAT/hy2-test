# HY2-DTQ 正式研究计划（目标校准 v0.3）

2026-12-09 决策：本项目唯一目标为基于 Hysteria 2 Datagram Transport 实现二层 TAP 网络接入。原《HY2-DTQ 项目立项报告 v0.2》及其启动摘要保留为历史设计；本文件明确替代其中与当前目标冲突的效率、资源、长期压力及不开发 TAP 的边界。保留原有实验编号与已有证据，不再以性能最优或资源最省作为准入条件。当前 IncusD VM 专用于测试床，无其他任务计划；不引入额外 CPU、内存、Swap 资源保护、限额或自动资源水位停止策略。已有超时、隔离、确定性用例、清理和错误检查属于实验正确性，不是资源优化。

## 对照组

| ID | 对象 | 当前定位 |
|---|---|---|
| A00 | 原生 UDP | 必要的功能性测试工具与路径对照 |
| A01 | 原版 Hysteria 2 UDP Forwarding | 黑盒功能验证 |
| A02 | 原版 Hysteria 2 Core API | TAP transport 候选接口 |
| A03 | WireGuard 内 UDP | 延后；仅在解决功能问题时恢复 |
| A04 | VXLAN + WireGuard | 延后；仅在解决功能问题时恢复 |
| A05 | sing-box Hysteria 2 | 按需 |
| A06 | sing-quic Hysteria 2 API | 备选传输实现，针对 A02 功能缺口或必要互操作验证 |

先 A00/A01/A02，A06 按功能缺口决定优先级，不要求全部对照组或 I01–I04 全部完成才可开始 TAP。黑盒/API 结果分别记录；跨实现互操作在需要兼容原版端点时做定向验证。不能预设 sing-quic 优于原版。

## 阶段与交付

| ID | 当前业务 | 交付 |
|---|---|---|
| P00 | 源码、依赖、工具链及实机环境基线 | 已完成；见 [B07 记录](../results/P00/b07-qualification-v0.1.md) |
| P01 | 最小 Datagram 功能测试工具 | 已完成实施及实机功能验收；见 [A00 实测记录](../results/P01/a00-functional-v0.1.md)；main 构建回归通过 |
| P02 | T01/T02/T04 必要功能验证 | 二进制、异步双向及完整 Ethernet Frame 承载证据 |
| P03 | T05 必要分片专项 | 正确重组、边界与实际发现的功能缺陷 |
| P04 | T06–T08 必要生命周期及异常处理 | 基本收发、会话回收、重连/失败行为，不做压力排名 |
| P05 | 原性能、资源、ARM、长期压力研究 | 延至独立后续项目；保留编号 |
| P06 | Transport 功能准入 | 选择可满足 TAP 必要条件的路径；PASS / CONDITIONAL PASS / REVIEW REQUIRED / FAIL |
| P07 | 最小 TAP Adapter 实现及实机二层验证 | 可运行程序、配置、双端隔离网络、端到端验收及可复现交付 |

P01–P04 不追求穷尽全部矩阵；优先打通能支持 TAP 的最短功能路径。达到 P06 必要条件后即可开展 P07；P07 发现新功能缺口时回到对应专项。P06 不是本项目的最终结项。

## 实验矩阵调整

| ID | 本项目执行范围 |
|---|---|
| T01 | 任意二进制透明、完整性、重复/乱序记录 |
| T02 | 单向及异步双向、同时发送、必要的空闲后反向通信 |
| T03 | 吞吐、PPS 极限、RTT/尾延迟、饱和基准延后；必要的少量连续帧收发由 T01/T02 验证 |
| T04 | 优先完整标准 Ethernet Frame 1514 B、短帧与尺寸边界；1518 B VLAN 帧作明确功能扩展验证；其他尺寸按问题需要 |
| T05 | 实际满尺寸帧分片重组，确定性多 Packet ID 交错/缺失/重复/乱序；回绕及缓存仅在影响功能时开展 |
| T06 | 正常 UDP Session 生命周期与空闲后的必要功能 |
| T07 | 连接中断后的明确失败和恢复路径；无恢复时延指标 |
| T08 | 必要的队列溢出、丢包及异常处理语义；极限饱和、突发容量排名延后 |
| T09 | CPU/RSS/Goroutine/调度/开销：后续独立项目 |
| T10 | 10 min 至 168 h 长期压力：后续独立项目；仅保留足以确认功能重复性的短期运行 |

原 sing-quic 专项编号 T05.01–04、T07.01、T08.01、T09.01–02 保留；T09 专项延后，其他仅按 TAP 功能缺口执行。完整弱网矩阵、带宽扫描、ARM 实机对照延后。若发现路径 MTU 或分片问题阻碍标准帧承载，进行针对性实验，不把完整性能矩阵变成准入门槛。

## 功能准入及最终验收

P06 必要条件：任意二进制透明、接收帧无内容损坏、保持完整帧边界、1514 B 标准 Ethernet Frame（不含 FCS）、异步双向通信、明确的会话结束/失败处理、可重复且可追溯。低负载正常路径丢帧须记录并调查，不要求无损链路语义或在任意网络下零丢包。必要连接恢复以功能成功为准；不要求恢复时延 SLA。优先保持上游生产源码和线上协议不变；如无法满足功能，先记录证据，再评审最小必要修改，不预先批准改协议。

P07 最小验收提案（实现前细化，不是已实测结论）：两端真实 Linux TAP 设备通过选定 Datagram 路径交换完整 Ethernet Frame；在独立 namespace/bridge 内验证 ARP 广播、IPv4 双向 ping、基本 TCP/UDP 通信、1514 B 标准帧的字节完整性，并验证启动/关闭、接口及实验网络清理。VLAN、IPv6、跨实现互操作等按明确功能需求验证；不以性能数据作为结项门槛。TAP 所需 /dev/net/tun 与权限/namespace 能力需单独预检，不假设 E00 的 veth 验收已证明 TAP 可用。尚未承诺生产级交换、完整 VLAN/IPv6 支持或跨平台客户端。

最低正确性要求不等于高稳定性或高效率：不能接受可复现的数据损坏、正常用例崩溃或基本功能无法完成；资源消耗高本身不是失败。无需 100 万数据报、24h/168h、目标 CPU/RSS、吞吐或延迟门槛。已有实测和构建成果全部保留；不以资源优化延误 TAP 实现。

## 仓库布局

docs/ 规范与审核；cmd/、internal/ 最小功能工具及后续 TAP Adapter；configs/、scripts/ 参数与执行入口；experiments/ 定向实验；results/ 公开摘要和证据清单；.github/workflows/ 构建及自动验收。原始日志、敏感数据和大文件外部归档。避免预先创建空目录或未验收实现。

## 2026-12-09 A01 后路线决策

A01 实机 9/9 PASS。用户确认优先验证外置 TAP↔UDP Adapter + 原版 HY2 UDP Forwarding 的最短功能路径。A02/A06 改为功能缺口触发的备选；P03/P04 中影响真实 TAP 的必要问题可在原型中定向验证，保留未验收项，不宣称 P06/P07 已通过。不引入性能优化、资源限制或修改上游协议。外置原型使用明确的会话初始化；空闲超时/重建、生产部署权限与互操作仍按实际需要评审。

## 2026-12-09 生命周期与架构收敛

L01 R03、L02.01/L02.02 R02 正式 PASS。用户选择 Persistent TAP 独立设备生命周期、Python Adapter 作为功能参考实现，不引入 uBridge；详见 [工作原理与架构决策](p07-architecture-principles.md)。先 L02.03 验证原冻结程序接入既有 TAP、正常/异常退出后的保留及重接入；再 L03 QUIC/进程中断、L04 独立实例启动、F01 功能与原理结项。未来 veth 接入按明确功能需求研究。性能/语言/资源优化属于下一个项目。既有验收范围和历史记录不改判，尚未实测项目不预先宣布通过。

L02.03 R02 10/10 PASS，确定 Persistent TAP 架构可使用冻结 Python Adapter。L03 分为 L03.01.01 短时 underlay 丢包、L03.01.02 长时丢包至 QUIC 失效、L03.02 Server 重启、L03.03 Client 重启；按 [生命周期规范](p07-external-tap-lifecycle.md) 独立验收。未实测前不宣称恢复成功。

L03 R01 3/4 PASS；仅Server重启L03.02原25s观察失败，归档不改判。新L03.02.01/02分别验证运行期失效检测、无请求对照及显式Adapter重启触发原Client重连。原参数、TAP、Adapter/HY2冻结，已通过用例不重复。后续根据证据决定是否需QUIC idle单变量对照，再进入L04。

L03.02.01/02 R01 2/2 PASS：Server重启的原生检测、原Client按需重连及持久TAP恢复已验证。新增L03.02.03仅Client QUIC maxIdleTimeout 30→20s单变量原理对照，不改变其他配置、Adapter与二进制，不以速度设门槛。对照后收尾L03、进入L04；自动服务重启尚未验证。见生命周期规范及实测记录。

L03.02.03 R01 观测PASS，EOF仍39.974069s；固定quic-go源码确认默认ChromeParrot覆盖Client idle为30s，原20s有效值假设不成立。L03.02.04相对默认基线仅Server idle30→20s，Client默认不变，保持ChromeParrot，继续原理验证；无性能门槛。历史实验保留，完成对照后评审L03收尾，进入L04。见 [实测及源码](../results/P07/external-tap-quic-idle-r01-v0.1.md)。

## 2026-12-09 L03 收尾与换页断点

L03.02.04 R01 PASS，Server20s时原Client运行期EOF29.971830s，相对前三次约39.98s提前约10s；结合固定ChromeParrot/QUIC源码，达到本项目生命周期与计时原理研究目标。L03 CLOSED，保留原L03.02历史FAIL（后续专项已验证恢复路径）；不再追加原理对照。不改变默认部署参数，不改Adapter/二进制/实验脚本，不合并main。本次收尾只归档及整理断点。详见 [L03收尾底本](p07-l03-closeout.md) 与 [L04换页断点](p07-l04-resume.md)。**L04 NOT STARTED**；下一页先讨论L04.00两独立实例准入，随后系统管理Persistent TAP、消除共享激活文件、systemd服务管理、任意启动顺序及自动故障恢复。F01尚未实施；不宣称项目已结项。

## 2026-12-15 编译前准入专项

用户确认先执行 [R01–R03](p07-pre-native-qualification.md)，TAP MTU 由部署层决定，1514B 为帧长度上限，不是固定帧长。主要应用为 OpenWrt，musl 静态编译为后续交付目标；语言未定。L04.02 CLOSED；正式 L04.03–05 延至编译型等价实现后。当前 R01 待实机，R02/R03 未实施，原Python和HY2基线保持。

## 2026-12-15 编译前专项完成

R01–R03已CLOSED，[接口规范v1.0](p07-adapter-interface-v1.md)冻结；下一步N01/N02编译型方案评审（C/Nim、musl静态），不修改参考实现。L04.03–05及F01仍待完成；OpenWrt/多架构及实际部署尚未验收。

N02.01/.02 三要素及双通道准入实测CLOSED；[CLI v1.1](p07-adapter-cli-v1.1.md)冻结，N02.03语言评审未决定。

N02.03 已确定纯C+musl静态路线；[N03/N04原生候选与准入](p07-native-implementation.md)已准备，待首次CI证据。

N03候选已构建，N04 amd64准入CLOSED；[证据](../results/P07/n04-native-amd64-v0.1.md)，N05互通runner已准备，待实机。

N05交叉互通CLOSED，[证据](../results/P07/n05-interoperability-v0.1.md)。N06.I/S/M/D完整等价性回归开始，先本地边界，后启动、MTU、多通道。

N06.I本地原生接口CLOSED，[归档](../results/P07/n06-interface-v0.1.md)，N06.S启动/生命周期回归准备完成，待实机。

N06.S生命周期CLOSED，[实测](../results/P07/n06-startup-v0.1.md)；N06.M四组MTU回归待实机。

N06.M MTU回归CLOSED，[归档](../results/P07/n06-mtu-v0.1.md)；N06.D原生双通道回归待实机。

N06.D双通道CLOSED，[归档](../results/P07/n06-dual-v0.1.md)，N06.I/S/M/D均通过。N06.E剩余边界隔离实验待实机，随后N06综合收尾及N07。

原单容器已销毁，W01/W02 [可移植Linux网络实验环境](workflow-network-lab.md) 用于N06.E，待首次Actions验收；W03/W04后续。

W01网络实验环境CLOSED，[证据](../results/P07/w01-network-lab-v0.1.md)。W02首轮交付权限失败，最小修订后待重跑，不修改原生实现。

W02/N06.E全部PASS，[N06综合收尾](../results/P07/n06-native-closeout-v0.1.md) CLOSED，原生业务及amd64候选冻结。W03自动化接口、N07多架构与L04.03–05待实施，F01未结项。

W03原N06.I本地接口自动化迁移已准备，[工作流规范](workflow-network-lab.md)，待CI。N06已CLOSED，N07/W04另行推进。

W03本地接口自动化CLOSED，[证据](../results/P07/w03-interface-regression-v0.1.md)；N07/W04 [多架构方案草案](p07-n07-multiarch-plan.md)待评审实施。

N07.01候选准入实施完成待CI，原冻结和新构建两套amd64对照；后续N07.02多架构。

N07.01 [CLOSED](../results/P07/n07-candidate-admission-v0.1.md)；N07.02 amd64/arm64原生构建/自动化回归矩阵已准备待CI。

N07.02 [CLOSED](../results/P07/n07-lp64-native-v0.1.md)，N07.03独立ARMv5官方Kirkwood交叉工具链配方待CI。

N07.03首轮交叉构建PASS，[实测](../results/P07/n07-armv5-cross-v0.1.md)；N07.03.A补充ISA属性审计待CI，N07.04真实设备验证未开始。

N07.03/A [CLOSED](../results/P07/n07-armv5-isa-audit-v0.1.md)（构建与静态审计），N07.04.01目标设备只读预检准备完成待实机。

N07.04.01 ARMv5 [原生CLI准入](../results/P07/n07-target-armv5-preflight-v0.1.md) CLOSED；N07.04.02隔离TAP/control专项待实机。

N07.04.02 ARMv5 [控制面](../results/P07/n07-target-armv5-control-v0.1.md) CLOSED；N07.04.03共享N06.I/E数据面回归及ARMv5隔离执行器待实机/CI。

N07.04.03 [三架构共享本地功能回归](../results/P07/n07-target-armv5-data-v0.1.md) CLOSED；N07.04.04资源专项待真实设备。

N07.04.04 [ARMv5运行资源基线](../results/P07/n07-target-armv5-resource-v0.1.md) CLOSED；ARMv5目标本地验收完成，ARM64实际目标与N07.05正式交付仍待。

2026-12-15 实验暂停，当前断点见 [P07/N07 实验暂停与接续断点](p07-n07-experiment-checkpoint.md)。ARM64实际目标、N07.05及后续部署待恢复；独立理论讨论不改变已冻结实验成果。

## 2026-12-15 公网独立实验 E00–E06.02 归档

原 P07/N07 暂停断点保持。独立公网原版 HY2 v2.14.0 双端部署、TLS/认证、零 Capability Server 实际转发及 Datagram 长度边界 E00–E06.02/R CLOSED；[实测与源码归档](../results/P07/e00-e06-public-datagram-v0.1.md)，[逐包样本](../results/P07/e06-datagram-samples-v0.1.csv)。65次尝试，56次完整回送、9次超限超时；固定目标地址4072/4073 B边界与源码一致。下一断点 E06.03.A 低速连续功能验证，尚未执行；不修改冻结 Adapter 或 HY2、不以性能作为 P07 准入门槛，完整性能及长期压力仍属后续独立研究。TF 暂停；N07 与 L04.03–05/F01 原断点不变。

## 2026-12-15 研究范围再次校准：直接进入 E07

用户明确：唯一研究主体为外置 TAP ↔ UDP Adapter；HY2/QUIC 等是外部依赖，不承接其独立协议、性能、优化或完整测试。仅当直接影响 Adapter 设计、正确性、部署、恢复时开展必要的定向研究，取得充分证据即返回主线。E06.03.A/B/C 不再独立实施，E06.04/05 仅由 Adapter 具体问题触发；保留 E00–E06.02/R 历史成果及 TF/N07 暂停状态。前一段 E06.03.A 接续提案被本决策替代。当前进入 [E07 公网 Adapter/TAP 集成](p07-e07-public-adapter.md)，E07.01 双端目标准入待实机，复用冻结 amd64 候选，不改上游或 Adapter。L04.03–05/F01 与 N07 原断点不改判。

## 2026-12-15 E07.D 地址解耦

E07.01旧候选双端实机准入 CLOSED。用户批准 [CLI v1.2](p07-adapter-cli-v1.2.md)：兼容 Loopback，新增显式 IPv4 bind/peer/allow-source；MTU和访问隔离归部署层。D01–03设计收敛，D04新候选源码及构建工作流准备，D05回归、D06跨namespace、D07多通道待验收。E07.02起暂缓，不改HY2、不替换冻结N07产物。

E07.D04 commit dfc3c7afc91f8cfe688b853966401e52114752a2 三架构编译及26项CLI通过（runs 49663356980/49663356988/49663356931）；D05 amd64/arm64 N06.I/E CI通过，新ARMv5实机未验收。D06新增[跨namespace自动化专项](workflow-network-lab.md#e07d06--cli-v12-跨-namespace-专项)，复用现有候选工作流；首轮CI待实测。D07、E07.02–06仍待，不改C、不重启实际HY2或替换实机候选。

E07.D06 [双LP64验收及独立Artifact审核](../results/P07/e07-d06-address-v0.1.md) CLOSED（CI范围）。Run49669297567四job及全部独立步骤通过；两个候选ELF和两份实验ZIP独立校验，确定性帧摘要复算通过。下一断点D07共享HY2/多Adapter/独立L2部署设计；未开始。E07.02–06按新拓扑重新安排。旧N07/ARMv5实机与永久交付待办保持，不替换实际容器ELF、不修改HY2。用户要求本页收尾换页，不在本轮开展D07。

## 2026-12-16 P07 AF_PACKET / veth 独立后端实验（V00–V07）

用户确认在 `test/p07-af-packet` 从冻结的 `test/p07-external-tap` 提交 `77be229bbeae0c8f9c5abcf6582852e6d4c1e240` 派生，扩展外置 C Adapter 的 L2 接入方式。保留 TAP 后端、原 CLI、协议 v1.0 及共享 UDP/会话逻辑，新增 AF_PACKET/SOCK_RAW veth 后端。详见 [设计案 v0.1](p07-af-packet-design-v0.1.md)。部署配置示例采用文档保留地址，不包含私人现网地址。V00 仅建立分支、归档设计和基线，不改 C、测试脚本、构建工作流、原 Adapter 产物或实机环境。

| 阶段 | 工作 | 状态 |
|---|---|---|
| V00 | 派生实验分支，归档设计及冻结基线 | CLOSED（文档准备范围，见[基线记录](../results/P07/v00-af-packet-baseline-v0.1.md)） |
| V01 | 隔离 namespace/veth 原型，无 HY2、无现行 Adapter 修订 | CLOSED（amd64 Actions 原语验收，见[实测](../results/P07/v01-af-packet-primitive-v0.1.md)） |
| V02 | 最小双后端 C 实现、CLI、权限收缩及日志 | CLOSED（amd64 Actions 候选准入，见[实测](../results/P07/v02-af-packet-candidate-v0.1.md)） |
| V03 | TAP 回归、四组合互操作及控制面 | NEXT / NOT STARTED |
| V04 | 帧完整性、MTU、offload、链路本地协议及异常 | NOT STARTED |
| V05 | amd64/arm64 CI、ARMv5 编译和 ABI 审核 | NOT STARTED |
| V06 | 非特权 Incus 隔离 MTU1500 网络、权限及生命周期 | NOT STARTED |
| V07 | 单通道 HY2 实机验收、同条件 TAP/veth 部署对照 | NOT STARTED |

V00 收尾时的 V01 准入要求：先验证单个双向 AF_PACKET Socket、`PACKET_MR_PROMISC`、`PACKET_IGNORE_OUTGOING` 与逐帧方向检查、AUXDATA/offload、MAC/完整帧保真、初始化 NET_RAW 后的权限收缩和资源清理。利用已有 W01/E07.D06 的隔离网络实验经验，先做真实 veth 原语的最小实验。未经实测不宣称功能可用。V07 仅比较 Adapter 自身部署选择所需的数据，不恢复独立 HY2 性能研究，不引入吞吐或资源准入阈值。E07.D06 既有 CI 结论、尚待归档或延期的 D07/多通道验收、N07 与原 TAP 后续断点均独立保留。

### V01 收尾（2026-12-16）

V01.01–04 在独立 amd64 GitHub Actions 网络 namespace 中全部 PASS（[R2](https://github.com/SiliCAT/hy2-test/actions/runs/49811125349)，[实测归档](../results/P07/v01-af-packet-primitive-v0.1.md)）；R1 的 FDB JSON 字段假设导致验收脚本 FAIL，保留历史记录，仅修订读表和断言后复跑。单个双向 AF_PACKET Socket、混杂模式、收发方向过滤及回退、MAC 学习、64/1514B 完整帧、UDP 原语回送、截断/统计检查、NET_RAW 初始化后收缩和正常/SIGTERM 清理通过。明确观察到默认 veth Offload 下 TCP SYN 和满尺寸 UDP 帧的 `TP_STATUS_CSUMNOTREADY` 及未完成传输层校验和；仅调整专用 veth 两端的实验组合后复测正确。V01 CLOSED（amd64 原语范围），不据此推定全部 offload 组合、实际 Incus 权限、性能或 HY2 端到端通过。原 C Adapter、协议、既有 TAP 分支及 main 保持冻结。

**下一断点 V02 / NOT STARTED**：在实验分支内实现最小双后端 C Adapter，TAP 默认行为兼容，显式新增 packet 后端，复用 UDP/控制面；将 V01 的方向、完整性和权限约束纳入实现及日志。V03–V07 按既定计划独立验收；本次不启动 V02、不部署实机、不变更 HY2 或旧通道。

### V02 收尾（2026-12-16）

C 单文件双后端候选、[CLI v1.3 增量](p07-adapter-cli-v1.3.md)、独立工作流及候选门禁已实现。Run 49813516328 首轮全 PASS；[归档及独立 Artifact 审核](../results/P07/v02-af-packet-candidate-v0.1.md) CLOSED（amd64）。59,040 B 静态 musl ELF；原26项 CLI 和新增40项 CLI 检查通过；11项启动拒绝、两个角色各双向64B完整帧、清空 Effective/Permitted/Inheritable/Ambient、NoNewPrivs 与新 raw socket EPERM 实际检查、正常 INT/TERM 回收、MTU/carrier/IPv4配置变化3项失败退出和回收通过。旧 TAP 逻辑/协议v1.0保留，旧 TAP 分支和 main 未改变；仅新分支候选，未替换现网。专用 veth offload 组合沿用 V01，真实满MTU与元数据异常及周期统计/接口重建未验收，V04补充。实际 Incus permissions/systemd、架构及性能均不提前判定。

**下一断点 V03 / NOT STARTED**：先在隔离工作流环境回归 TAP，再对 TAP↔TAP、AF_PACKET↔TAP、TAP↔AF_PACKET、AF_PACKET↔AF_PACKET 分组开展互操作与原控制面门禁；不提前启动 V04–V07，也不变更现有部署与 HY2。
