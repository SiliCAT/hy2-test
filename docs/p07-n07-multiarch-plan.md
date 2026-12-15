# N07 / W04 多架构交付与候选准入（方案草案）

2026-12-15，W01–W03 CLOSED、N06 CLOSED，冻结业务源码及历史amd64 ELF。此文为下一阶段建议，尚未实现或验收任何新增架构。保留既有amd64构建/冻结回归工作流及历史hash，不用新构建覆盖旧候选。

| ID | 业务 | 准入目标 |
|---|---|---|
| N07.01 / W04.A | 候选身份与测试入口解耦 | 明确输入架构/源码commit/构建run/manifest/预期SHA256；冻结模式保留原值；新候选模式从可信构建证据取得预期值，复制前后校验，禁止仅计算输入自身hash后宣布准入；原amd64重跑作为控制 |
| N07.02 / W04.B | amd64及arm64原生musl构建 | 复用N04严格编译/UAPI隔离/静态ELF检查；架构原生Runner、实际工具链版本、目标ELF/ABI/CLI；在各自原生Linux执行W01、N06.I/E；arm64 Runner可用性及依赖实际准入，不先假定通过 |
| N07.03 / W04.C | ARMv5TE soft-float静态构建 | 先确认目标CPU、Linux EABI、little-endian、ARM指令集/软浮点musl工具链来源与版本；独立检查ELF32、ARM attributes、无动态依赖，不以armhf/ARMv7产物冒充ARMv5 |
| N07.04 | 目标设备运行准入 | ARMv5实际设备先CLI/ABI、TAP/权限，按资源与环境能力执行功能回归；QEMU user若使用仅补充CLI/ABI，不替代目标内核TAP及真实ARMv5验证；arm64真实目标部署亦与Runner验收区分 |
| N07.05 | 交付冻结 | 分架构证据、SHA256、构建配方与工具链版本、正式归档来源；按用户批准决定Release；不把Actions短期Artifact当永久档案 |

先N07.01再新增架构；已有脚本的固定SHA256和P01.01/W01 amd64 ioctl假设是实际迁移点。C使用目标UAPI，非证明其他架构无需修订。保持相同业务断言，任何ABI调整独立审核，不降低N06门禁。不预先增加VLAN、性能优化、服务管理业务。资源观察记录与后续性能研究区分。L04.03–05、F01尚未开始。N04原Artifact到期2027-01-14，优先独立保存同hash产物；未授权发布Release或合并main。

## N07.01 实施（amd64 对照，待CI）

四份既有N06.I/E入口仅增加可选expected SHA256，省略仍使用原冻结值，显式空值/格式错误拒绝；shell复制前/后、Python独立复核均用同一外部预期值，不改变业务断言。原冻结工作流不改，push将触发其完整回归。新增独立候选工作流 p07-native-candidate-test.yml：build-amd64复用原N04构建脚本，构建端输出预期hash/source hash，candidate.json含schema/arch/ELF名称/size/commit/run/attempt/source identity，上传原产物及manifest；candidate-amd64依赖同run成功build，接收job outputs中的artifact id/digest及预期hash，下载确切ZIP，验证外层digest、成员/CRC、manifest、ELF哈希、元数据和静态ABI，当前checkout源码hash须一致。不是签名或外部供应链证明；信任同仓库构建job和GitHub传输。保留历史冻结Artifact路径及构建工作流，均不覆盖。新增负向错误hash/空值测试（验证器与shell执行前拒绝），正向执行完整W01/N06.I/E，分别归档。暂限定amd64；不改C、不改原N04编译脚本、不处理32位ABI、不发布Release、不合并main。首次CI待审核；新候选即使hash恰与历史一致也仍以独立构建身份验收，不宣称二进制必然不同。后续N07.02再处理arm64和重复代码收敛。

## N07.01 CLOSED；N07.02 LP64 双架构实施

[N07.01实测](../results/P07/n07-candidate-admission-v0.1.md) 双工作流全部PASS，新旧ELF字节相同。N07.02 将原候选调度改为matrix调用同一repo内 reusable workflow，每架构独立build/test job outputs及Artifact命名，避免matrix覆盖身份。amd64 Ubuntu24.04、arm64 Ubuntu24.04-arm，native执行；新增LP64构建脚本衍生原N04，严格UAPI编译及CLI，增加目标ifreq/ioctl/ELF静态断言。原N04脚本和冻结工作流保留；验证器显式arch/ELF machine，默认amd64。W01/P01.01仅放行x86_64/aarch64且64位小端Python，保留原ifreq探针与业务断言，以各架构build ABI静态断言及真实TAP试验佐证；不适用于32位。N06.I/E业务代码及C不改。两架构完整门禁、负向身份及冻结回归均待CI；不宣称ARMv5、真实目标部署或完全可复现。未发布Release。

## N07.02 CLOSED；N07.03 ARMv5 专项实施

[N07.02](../results/P07/n07-lp64-native-v0.1.md) amd64/arm64原生构建和完整本地功能回归全部PASS，冻结回归及P01亦PASS。N07.03针对Pogoplug/Kirkwood选择OpenWrt 25.12.0 kirkwood/generic官方独立toolchain（非SDK），GCC14.3.0 musl EABI；发布目录 https://downloads.openwrt.org/releases/25.12.0/targets/kirkwood/generic/ 公布archive SHA256 f613aae4e12197da42d4a18a8e5b729d3c6770e48c723b98c7f2090add543a1e。固定release不是追踪latest，不声称独立签名验证。CI下载后严格hash，交叉工具链位置/target/libc归属检查，使用目标工具链自带UAPI（不混host headers），显式-march=armv5te -marm -mfloat-abi=soft -mlittle-endian，宏检查及最终ELF32/ARM/EABI5/soft-float/CPU arch/静态链接，ILP32 ifreq32/offset16/ioctl静态断言及QEMU arm926 ABI/CLI，原C不改。QEMU user仅运行ABI/CLI，不验证真实ARM内核TAP或HY2；N07.04再对目标设备进行实机验证。独立armv5工作流，不重跑或修改LP64矩阵。工具链解包目录、交叉编译器可运行性、readelf attributes及QEMU均待首次CI，失败保留证据，不自动放宽CPU/ABI门禁。N07.03待验收，未发布Release。

## N07.03 首轮通过；N07.03.A ISA 属性补充审核

[ARMv5交叉构建实测](../results/P07/n07-armv5-cross-v0.1.md) 原门禁全部PASS，37960B、ELF32 EABI5 soft-float、ILP32 ABI和QEMU arm926 CLI；独立候选ZIP复核一致。额外发现Tag_CPU_arch v5TE与Tag_THUMB_ISA_use Thumb-2并存，先以链接map、未strip映射符号/反汇编和各输入属性追查；再strip后必须与既有候选hash完全相同。保持原C及编译选项，不修改ELF属性。补充审计待CI，不宣称目标实机或最终架构准入。N07.04继续真实ARMv5 TAP及时间/权限验证。

## N07.03.A CLOSED；N07.04.01 目标设备只读预检

[指令集补充审计](../results/P07/n07-armv5-isa-audit-v0.1.md) 已关闭构建审计：同hash、atomics.o属性来源、无Thumb映射、ARMv6/v7备选原子操作及__set_thread_area运行时选择机制；不宣称全ELF纯v5或真实设备通过。N07.04先对非生产ARMv5实验设备及arm64目标按需执行 scripts/p07-n07-target-preflight.sh（POSIX sh，默认仅inventory；可选指定冻结ELF做大小/hash及原生help/无参数CLI；无安装、网络写入、TAP attach、sysctl写入）。只读输出用于决定实际运行器及依赖，缺少bash/python/iproute2/runuser等不等同Adapter失败；不强行在PogoWrt生产机安装。N07.04后续隔离拓扑及功能验证方案待预检，现有LP64 W01不直接放行ILP32。ARMv5必须核实实际内核kuser/TLS条件。原C/构建/双容器/main不变；未发布Release。

## N07.04.01 ARMv5 CLOSED；N07.04.02控制专项

[SandPlug原生CLI实测](../results/P07/n07-target-armv5-preflight-v0.1.md) 通过。新增p07-n07-target-control-run.sh及p07-n07-target-control.py，固定37960B候选，root创建新netns并验证仅lo，临时root交付，现有非root用户（显式参数）拥有persistent TAP，无额外账号/bridge/tc/runuser/sysctl写入；单Python+单Adapter串行两个角色，双HELLO/ACK、约10s心跳、READY、实际exe/UID/GID/caps、正常信号、身份保持/清理。16MiB MemAvailable入口门禁，记录轻量VmRSS等快照，不代表资源验收。待真实ARMv5执行；N07.04.03帧/异常/超时、N07.04.04资源观测待后续。arm64实际目标未测；原C/LP64/原harness不变。

## N07.04.02 ARMv5 CLOSED；N07.04.03 数据面回归

[SandPlug控制面实测](../results/P07/n07-target-armv5-control-v0.1.md) 两角色非root零caps、Persistent TAP、HELLO/ACK各2、正常信号/清理全PASS。控制状态VmRSS52KiB/RssAnon12KiB（快照，非峰值或系统成本）。N07.04.03复用原N06.I/E Python，只新增--user（默认hy2-tap）及UID/GID非root门禁，TAP owner接受与账户一致的name或数值UID；不改变业务断言/计时/计数。独立p07-n07-target-data-run.sh BINARY USER client|server|local|collision，固定ARMv5 hash，16MiB入口门禁，每次新netns，单Python/单Adapter串行；I创建临时Bridge/TAP，E沿用原harness；collision仅隔离netns sysctl写入且验证父值不变。110s外层保护，不改变业务超时；不创建账号/不安装包/不使用tc/runuser，Bridge模块可能由内核自动加载，不主动卸载。共享harness变更触发历史冻结及LP64候选CI，默认行为须回归；真实SandPlug待四项实机。N07.04.04资源独立研究、arm64目标及N07.05仍待。

## N07.04.03 CLOSED；N07.04.04资源专项

[ARMv5四模式实测及LP64/冻结回归](../results/P07/n07-target-armv5-data-v0.1.md) 全PASS。新增p07-n07-target-resource-run.sh BINARY USER client|server及p07-n07-target-resource.py，不改C或共享N06.I/E。逐角色新netns，仅lo/Persistent TAP，原37960B hash，非root现有账号，单Python/单Adapter；无HY2/bridge/额外包/sysctl写入。阶段：未READY约5s、READY空闲约10s、1514B双向1000对逐帧相等、目标50对/s（各方向约0.606Mbit/s、不追赶突发），保留实际耗时/帧数/速率及控制消息。采样/proc/status及可用时smaps_rollup RSS/PSS/私有共享分类；/proc/stat进程utime/stime差值、CLK_TCK及真实wall时间，Adapter与harness分别记录单核等价CPU；计时含harness调度/采样，非极限吞吐或系统完整内存成本。16MiB入口门禁，采样点低于8MiB则中止（非连续监控/不保证无OOM）；100s外层保护。正常退出、计数及清理；两角色待实机，arm64真实目标仍待。

## N07.04.04 ARMv5 CLOSED；下一阶段

[SandPlug资源基线](../results/P07/n07-target-armv5-resource-v0.1.md)：20点RSS52/PSS48/Anon12/Shmem40KiB一致，VmHWM52KiB，双角色各1000对1514B帧逐字节正确，49.1对/s、约0.595Mbit/s/方向，Adapter单核CPU1.571%，Harness约8%。该负载及采样窗口限定结论，非峰值吞吐/长期泄漏/全系统成本；不修改已通过脚本。ARMv5目标本地N07.04.01–04 CLOSED；ARM64真实目标按原计划先用现有p07-n07-target-preflight.sh及冻结67208B候选做只读/native CLI准入（不等同已通过的Actions arm64）；按实机条件再决定数据及资源实验。N07.05先准备三架构正式归档、固定哈希和证据索引，短期Artifact到期2027-01-14，需在到期前独立保存；不未经授权发布Release。L04.03–05和F01未开始。
