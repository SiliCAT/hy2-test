# HY2-DTQ 换页接续断点：L04 v0.1

2026-12-09 原始断点；2026-12-15 更新：**L04.00、L04.01 已收尾，当前进入 L04.02**。以下原始计划及历史上下文保留；以末尾更新为当前断点。用户要求先归档，再换页继续。本文件是下一页的唯一接续入口，不是新实验的授权执行记录。

## 1. 项目与基线

- GitHub：SiliCAT/hy2-test；分支 test/p07-external-tap；最后实机执行commit 136100f535c4dd26fd03962580bd99908ef9885f；收尾文档提交在其后。换页先读取当前分支HEAD及本文件，不擅自合并main或创建新分支。
- 目标：[研究计划](research-plan.md)；只完成基于原版HY2 Datagram的真实二层TAP功能及工作原理研究，Python作为参考实现；性能、资源、语言选择及长期压力留下一项目。无额外资源水位策略，保留实验超时、隔离、清理。
- 原版HY2 v2.14.0 c2b181e0b0e72b077e4b0b7297735af14d1f9929；quic-go v0.65.1-0.20261109005002-2895f039137a（完整commit 2895f039137a405a34cffbcb27510ad31717d89a）。
- 已接受Adapter：prototypes/external-tap/adapter.py，Git blob 54a9d0faed06ec5074db2a87352ff27f1509f641，SHA256 77f5edea27d39a9bcafc7117e91151ae87d165179600e82e9c4a081bdfcd440b。当前尚未修改。生命周期runner SHA256 ed70f5789a6648f7869dec6d24d296f18bd8b0efa572f01d5815e64cfec6f3a2。
- 原构建ZIP：/tmp/github-actions-artifact-16258009559.zip（Workspace01原路径，下一页需核查仍存在）；17774536 B，SHA256 47a7aa4e2e546f8dd624de48e1e8487263238fe1ea9455e4a0c7dce3190caf4c。内部 hysteria-v2.14.0-linux.tar.gz SHA256 24b90e360f07f21472e91808c65374bd5ee34e7c4ba1c518b976cc88673df53c；bin/hysteria-linux-amd64 25170082 B，SHA256 eb4d9a6a29a04a6c6324d7e557db37f8b59a1d634df8afedf7e2ce4e2d8e587c。此次归档复核ZIP及二进制实际字节。
- 上一轮工作目录 /tmp/hy2-research.1Q6C9Zrz，测试实例 pve:hy2-test（IncusD专用VM；Debian trixie amd64）。现有四namespace隔离测试床全部清理通过；不能推定未来实例已经创建。实机工作区和Artifact均需换页重新核查，不要求长期保存在HOME。
- 优先读 [L03收尾底本](p07-l03-closeout.md)、[架构原理](p07-architecture-principles.md)、[生命周期规范](p07-external-tap-lifecycle.md)。不重复L01/L02/L03已通过用例，除明确功能缺口所需回归。

## 2. 确定的架构与参数

Linux管理Persistent TAP/Bridge/MTU、设备身份与本地carrier；Adapter只适配Ethernet Frame与UDP、HELLO/ACK、回程peer、超时退出；原版HY2提供UDP Session、QUIC及按需重连；外部服务管理负责Adapter重启（尚待实测）。不引入uBridge、不重写HY2、不预先开发复杂连接管理器。veth直接接入另有接口要求，非当前目标。

默认参数继续使用：Adapter heartbeat10s/control timeout30s；HY2 UDP idle60s；Client/Server QUIC idle30s、Client keepalive10s、ChromeParrot默认启用。L02.02的12s与L03.02.04的20s均仅为实验变量。局部通信：A Adapter 127.0.0.1:19001→HY2 Client Forwarding 127.0.0.1:19002；HY2 Server出站socket→B Adapter 127.0.0.1:19003；HELLO DTQTAP01、ACK DTQACK01 各8B；标准帧14..1514 B，不含FCS。peer学习是单peer本地信任模型，不宣称认证或重传。

## 3. 当前冻结代码的明确缺口

已直接审核adapter.py：--activate-file 必填，启动时若文件已存在则拒绝；收到HELLO/ACK建立控制状态后才等待本地文件，文件存在后才读取TAP；收到数据时再次检查文件，不存在即报错。此前harness共享文件系统并在两侧均ready后touch，独立实例无法直接复制此条件。现有TUNSETIFF既能接入预建TAP也能在缺失时创建，尚非严格attach-only。控制超时exit1，TERM/INT正常停止，当前无内部自动重启、无远端服务状态机。不要把手工touch两侧文件或共享存储作为最终独立部署方案。

下一页先讨论如何使用系统预置本地TAP及本地准备条件替代跨端共享屏障；控制面READY不能单独证明本地TAP可用。原冻结实现作为对照留存；仅针对证实的独立部署缺口作最小必要修改，是否另存新版本及具体接口由下一页评审。若采用systemd，要注意无限期服务的重启策略、启动限速、依赖顺序、重启后陈旧状态、非预期错误可见性；目前仅是待研究事项，不是已经选定配置。

## 4. L04 候选实验顺序（待评审，未实施）

| 编号 | 业务 | 验收目标 |
|---|---|---|
| L04.00 | 两独立实例环境准入 | 隔离underlay及overlay，无生产桥连接；预检/dev/net/tun、systemd、版本、权限、清理与证书配置 |
| L04.01 | 系统管理Persistent TAP | 两端独立创建设备，记录身份、MTU、Bridge；Adapter退出保留，系统显式删除；优先核实attach权限 |
| L04.02 | 消除共享激活文件 | 独立本地准备、控制建立与数据面启动，原冻结代码的最小衍生变更；双向RAW及基本协议 |
| L04.03 | systemd生命周期 | 自然超时后由本地服务管理器重启；日志、PID、状态、TAP保留；区分人为stop和异常退出 |
| L04.04 | 独立启动顺序 | A先/B先、间隔跨30s、对端服务尚未ready；无人工同步及共享文件 |
| L04.05 | 自动恢复回归 | 短时/长时underlay、HY2 Server/Client重启、Adapter异常退出；不手工救援，恢复后RAW/Ping及必要TCP/UDP；验证原HY2机制和外部管理器配合 |

候选编号与范围来自上一页设计建议，未确定新容器名字、地址、构建配方或unit具体值。先完成L04.00方案评审与实机准入，之后单变量推进；不将六项一次性实现。F01结项在L04通过后另行实施。

## 5. 换页起始提示

“继续 SiliCAT/hy2-test 的 HY2-DTQ 研究。读取 test/p07-external-tap 分支 docs/p07-l04-resume.md 与 docs/p07-l03-closeout.md。L03 已收尾，冻结原Adapter和原版HY2，先讨论L04.00独立实例测试床与部署架构，不重复已完成研究。”

本次断点不安排后台任务、不启动实例、不实施L04。

## 6. 当前接续断点（2026-12-15）

L04.00 [环境准入](../results/P07/l04-environment-qualification-v0.1.md) PASS；原 ZIP 缺失但原二进制哈希匹配。L04.01 [系统网络管理](../results/P07/l04-network-management-v0.1.md) CLOSED。两独立非特权 Incus 容器已部署，管理与underlay分离（underlay MTU1350），Overlay br-test/tap0 MTU1500，Owner hy2-tap，尚无Overlay IP。四配置冻结于 prototypes/external-tap/deploy/networkd/。root/non-root双兼容，不主动管理设备；原Adapter及HY2均未修改。下一步L04.02，仅针对共享文件屏障和设备准入缺口形成独立实例候选，先审查再实测。L04.03–.05未实施。不要重复L04.01，也不要合并main。

## 7. 当前接续断点（2026-12-15，L04.02 收尾）

L04.00 PASS，L04.01 CLOSED，L04.02 CLOSED（[完整实测及冻结基线](../results/P07/l04-independent-adapter-v0.1.md)）。当前两个容器已安装原HY2及新Adapter于 /usr/local/libexec/hy2-dtq/；独立Overlay IP drop-in已配置，原四份文件未变；TLS/config在 /etc/hy2-dtq/（证书截止 2026-12-22 07:33:31 UTC）。临时实验进程全部清理，Persistent TAP保留。下一步 L04.03，先确定服务unit及依赖，验证自然超时重启；L04.04/05待实施。root/non-root准入已通过，非root完整数据面通过；root完整数据面、OpenWrt/ARM未验收。用户要求先归档后讨论编译型部署便利性，暂不改写已验收Python实现。历史第6节断点被本节取代。不合并main。

## 8. 当前断点（2026-12-15）

L04.02 CLOSED。用户确认 [编译前 R01–R03 专项](p07-pre-native-qualification.md)：R01官方HY2替换，R02原型独立启动状态，R03接口/MTU边界。TAP MTU由系统部署层决定、14..1514B可变长度，不做协商。R01两个新增runner已准备，待实机日志；R02/R03尚未实施。musl静态为后续交付目标，语言未锁定；L04.03–05延后，不改旧Adapter/网络配方/main。第7节历史断点由本节取代。

## 9. 当前断点（2026-12-15，R01收尾）

[R01](../results/P07/r01-official-hy2-v0.1.md) CLOSED，官方/自编译三新增组合全部PASS。两端并列安装官方 hysteria-official-v2.14.0，原 hysteria 不变；后续优先官方。R02 runner 已提交，待实机，R03未实施。参见 [专项计划](p07-pre-native-qualification.md)。不改Python、HY2原二进制、networkd或main；编译语言未选，L04.03–05延后。

## 10. 当前断点（2026-12-15，R02收尾）

[R02](../results/P07/r02-startup-v0.1.md) CLOSED。下一步 R03.I 本地接口行为，使用 p07-r03-interface.py，在两个现有实验实例分别运行client/server测试，无HY2进程；R03.M尚未实施。官方HY2、原Python、网络配置均不修改。后续 musl静态编译语言待选，L04.03–05延后。详见专项计划。

## 11. 当前断点（2026-12-15，R03.I 收尾）

R01/R02 CLOSED；[R03.I](../results/P07/r03-interface-v0.1.md) CLOSED，R03.M 已准备 runner，待实机（1400/1400、1280/1280、1500/1280、1500/1500）。Adapter及网络配方不变，官方HY2双端。所有场景恢复原MTU1500；检查日志后才结项R03。后续编译语言尚未决定。

## 12. 当前断点（2026-12-15，R01–R03全部收尾）

L04.02 CLOSED；R01/R02/R03.I/R03.M全部CLOSED。[R03.M实测](../results/P07/r03-mtu-v0.1.md)、[接口规范v1.0](p07-adapter-interface-v1.md)。双容器保持官方HY2与自编译并列、冻结Python、原网络配置；MTU已恢复1500，临时进程清理。下一步N01/N02评审 C/Nim + musl静态交付，尚未选语言或编写候选；L04.03–05正式服务及自动恢复、F01仍待实施。接口/原型测试不等于OpenWrt实机或生产验收。证书期限仍需留意。第11节历史断点由本节取代。

## 13. 当前断点（N02 三要素候选）

用户确认三个必填要素 role/--tap/--port；Client动态源端口、Server固定业务端口自动学习peer，固定loopback。详见 [N02候选](p07-n02-port-contract.md)。新增候选和单/双通道runner，待实机；不修改已冻结v1.0/Python参考/网络配置/main。N02.03语言与musl评审在准入后。

## 14. 当前断点（N02.01/.02 CLOSED）

单/双通道全部实测PASS，[归档](../results/P07/n02-port-contract-v0.1.md)，[CLI v1.1](p07-adapter-cli-v1.1.md)冻结。旧参考及新候选均保留，原部署未改变。下一步N02.03 C/Nim + musl静态路线评审，未选择语言或编写native。留意动态端口自占边界及后续L04.04启动测试。第13节为历史断点。

## 15. 当前断点（N02.03决策、N03/N04候选）

用户批准纯C+musl静态路线，N02.03 CLOSED。已提交原生候选、amd64构建/ABI/CLI准入工作流，[设计](p07-native-implementation.md)。待CI日志审核；N03/N04未验收，不宣称TAP数据面通过。两份Python参考及原配置不变。N05/N06/N07、L04.03–05、F01待实施。第14节为历史断点。

## 16. 当前断点（N04 CLOSED）

[N04](../results/P07/n04-native-amd64-v0.1.md) amd64 musl构建准入PASS，修订2527457，run49509725742，42,656B binary artifact16862224379。N05新runner待实机三组混合/原生互通；未修改生产部署、原参考及main。第15节为历史断点。

## 17. 当前断点（N05 CLOSED）

[N05三组互通](../results/P07/n05-interoperability-v0.1.md) 全PASS，原生候选及原部署不变。N06.I 本地边界验收脚本已准备，待实机；N06.S/M/D依序，N07多架构及L04.03–05正式部署待完成。第16节为历史断点。

## 18. 当前断点（N06.I CLOSED）

[N06.I](../results/P07/n06-interface-v0.1.md) 双角色全部PASS；同一原生二进制，C与Python均不修改。N06.S五场景runner已准备待实机，随后N06.M/D、额外边界、N07、L04.03–05。第17节为历史断点。

## 19. 当前断点（N06.S CLOSED）

[N06.S](../results/P07/n06-startup-v0.1.md) 五组PASS；原生候选保持不变。N06.M四组MTU runner已准备待实机，后续N06.D及额外边界、N07、L04.03–05。第18节为历史断点。

## 20. 当前断点（N06.M CLOSED）

[N06.M](../results/P07/n06-mtu-v0.1.md) 四组MTU全PASS；同一原生候选不变，N06.D双通道runner准备完成待实机。之后剩余边界审核、N07及L04.03–05。第19节为历史断点。

## 21. 当前断点（N06.D CLOSED）

[N06.D](../results/P07/n06-dual-v0.1.md) 双通道PASS，N06.I/S/M/D全部CLOSED。N06.E隔离边界runner准备完成，待实机（超长TAP、端口冲突及本地监听延迟），随后综合收尾及N07。原C/Python和部署不变。第20节为历史断点。

## 22. 当前断点（W01/W02工作流实验床）

原pve:hy2-test已销毁，用户批准以[工作流实验环境](workflow-network-lab.md)推进N06.E。W01/W02新脚本/工作流准备完成，待首次CI日志；同一N04 ELF，不重编译。N06.I/S/M/D CLOSED，N06.E待实测，N07及L04.03–05待实施。原双容器和main不变。

## 23. 当前断点（W01 CLOSED）

[W01](../results/P07/w01-network-lab-v0.1.md) GitHub Actions真实网络环境全PASS。W02首轮服务用户exec EACCES，未进入业务；edge runner临时交付修订已准备，待新run。N06.E未关闭，原候选、Python、W01及双容器不变。

## 24. 当前断点（N06 CLOSED）

[W02/N06.E](../results/P07/n06-edge-v0.1.md) Run49520864455 全PASS；[N06综合收尾](../results/P07/n06-native-closeout-v0.1.md) CLOSED，冻结原生42656B ELF及C业务源码。W01环境已准入，W03拟接入N06.I，N07多架构、L04.03–05及F01待实施。N04原Artifact到期2027-01-14，须另行保存；未发布Release。main及双容器不变。第23节为历史断点。

## 25. 当前断点（W03待CI）

N06已CLOSED。W03[原N06.I自动化迁移](workflow-network-lab.md) runner及工作流已准备，待首次CI。W01/W02照旧，C和原验收Python不变，同一冻结ELF。W03通过后评审N07/W04候选输入与多架构；L04.03–05、F01待实施。第24节为历史断点。

## 26. 当前断点（W03 CLOSED）

[W03](../results/P07/w03-interface-regression-v0.1.md) 首轮工作流全部PASS，W01–W03 CLOSED，N06已CLOSED。下一步评审[N07/W04多架构方案](p07-n07-multiarch-plan.md)，先N07.01候选身份与测试入口，不提前重编译或改C。L04.03–05/F01待实施。第25节为历史断点。

## 27. 当前断点（N07.01待CI）

N06/W01–W03 CLOSED。N07.01 [候选准入](p07-n07-multiarch-plan.md) 实施：冻结及新候选双工作流，amd64独立构建/验证，四入口仅增加预期hash参数。等待两run及负向证据审核，不提前新增架构或改C。N07.02–05、L04.03–05、F01待实施。

## 28. 当前断点（N07.01 CLOSED；N07.02待CI）

[N07.01](../results/P07/n07-candidate-admission-v0.1.md) 两工作流全部PASS，重新编译ELF字节同原N04。N07.02 [LP64矩阵](p07-n07-multiarch-plan.md)已准备，待amd64/arm64与冻结回归CI审核。原C、N06.I/E业务及部署不改。ARMv5/N07.03–05、L04.03–05、F01待实施。

## 29. 当前断点（N07.02 CLOSED；N07.03待CI）

[N07.02](../results/P07/n07-lp64-native-v0.1.md) amd64 42656B、arm64 67208B原生功能均PASS；N07.03 [ARMv5交叉构建](p07-n07-multiarch-plan.md)准备，待首次CI ELF/ABI/QEMU CLI，真实TAP留N07.04。原C/LP64/部署不变，N07.05/L04.03–05/F01待实施。

## 30. 当前断点（N07.03 首轮PASS；N07.03.A待CI）

[ARMv5交叉构建](../results/P07/n07-armv5-cross-v0.1.md) 37960B、既定门禁PASS，候选ZIP已独立核验。发现Thumb-2属性，补充链接审计已准备，必须保持相同二进制hash；待日志审核再收尾N07.03。N07.04 ARMv5/arm64目标设备实测、N07.05正式交付、L04.03–05/F01待实施。原C、LP64和main不变。

## 31. 当前断点（N07.03/A CLOSED；N07.04.01待实机）

[ARMv5 ISA审计](../results/P07/n07-armv5-isa-audit-v0.1.md) 已定位musl atomics.o及运行时选择，无Thumb映射；保持原37960B ELF。目标机先执行scripts/p07-n07-target-preflight.sh，收集真实设备/工具/内核能力，可选原生CLI；尚未真实TAP。后续N07.04、N07.05、L04.03–05、F01待实施，生产环境不改。

## 32. 当前断点（SandPlug N07.04.01 CLOSED）

[ARMv5实机预检](../results/P07/n07-target-armv5-preflight-v0.1.md) 原生CLI和hash PASS，CONFIG_KUSER_HELPERS=y，约22MiB MemAvailable，无swap。下一步运行scripts/p07-n07-target-control-run.sh BINARY silicat（与p07-n07-target-control.py同目录），独立netns及临时TAP，无网络/sysctl永久修改；待日志。N07.04.03/04、arm64目标、N07.05、L04.03–05、F01待实施。

## 33. 当前断点（SandPlug N07.04.02 CLOSED）

[实测](../results/P07/n07-target-armv5-control-v0.1.md) 原生TAP/control全部PASS，VmRSS52KiB/RssAnon12KiB快照。N07.04.03运行scripts/p07-n07-target-data-run.sh BINARY silicat client|server|local|collision，与N06.I/E Python同目录；逐项隔离执行，16MiB入口门禁，等待实机/默认CI回归。N07.04.04、arm64目标、N07.05、L04.03–05及F01待实施。

## 34. 当前断点（SandPlug N07.04.03 CLOSED）

[ARMv5数据面](../results/P07/n07-target-armv5-data-v0.1.md) 四项PASS，LP64及冻结CI同步全PASS。下一步scripts/p07-n07-target-resource-run.sh BINARY silicat client|server（与p07-n07-target-resource.py同目录）；未READY/READY空闲/固定低速转发资源观察，逐角色实测。N07.04.04、arm64目标、N07.05/L04.03–05/F01待实施。

## 35. 当前断点（SandPlug N07.04.04 CLOSED）

[ARMv5资源](../results/P07/n07-target-armv5-resource-v0.1.md) 两角色全PASS，RSS52/PSS48/Anon12/Shmem40KiB共20个采样点一致，每角色1000对1514B帧，Adapter CPU1.571%单核，非完整HY2或极限性能。ARMv5 N07.04.01–04全部CLOSED。ARM64真实目标先现有p07-n07-target-preflight.sh及冻结候选；N07.05待正式归档（Artifact2027-01-14到期），Release需授权。L04.03–05、F01待实施。原C、脚本及main不变。

## 36. 实验暂停断点（2026-12-15）

用户要求暂停当前实验、转入独立理论讨论。正式接续底本：[P07/N07 实验暂停与接续断点](p07-n07-experiment-checkpoint.md)。ARMv5 N07.04.01–04 CLOSED；恢复时从ARM64目标设备只读准入开始，N07.05长期归档、L04.03–05/F01待实施。Artifact到期前保存，理论讨论不自动改变冻结实现。
