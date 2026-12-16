# W01/W02 Linux 网络实验工作流（N06.E）

2026-12-15 用户确认：原 pve:hy2-test 已销毁，不重建常驻实验容器；先建设 GitHub Actions 网络实验环境。E00/P01.01 与 P07-X/L01–L03 历史单容器成果保留；现有双容器 pve:hy2-client/server 继续用于实际部署。暂不移植全部历史 harness、不拆独立框架仓库、不启动W03/W04。

## 分层与运行
- scripts/lab-preflight.sh core|topology：普通Linux root命令，不依赖GitHub/Incus；目前amd64，复用历史P01.01 ioctl ABI。core实测新netns、TUN设备、非root persistent TAP attach/零caps、AF_PACKET、MTU4096、隔离端口范围写入及强制分配。topology调用未修改的P01.01（真实TAP/Bridge/veth双向1514B）并在新netns设置/删除netem与TBF；仅配置验收，不是延迟/限速精度校准。
- scripts/p07-n06-edge-run.sh BINARY local|collision：root、冻结二进制SHA256、每次新的unshare --net、90s超时、检查调用者netns及端口范围不变，调用原p07-n06-edge.py，后者不改。预检/业务都不在调用者netns写sysctl。异常中断依赖独立netns生命周期及VM销毁；本地运行需已有hy2-tap账户与设备权限。
- .github/workflows/p07-native-local-test.yml：ubuntu-24.04，临时VM准备iproute2/util-linux/python3等和非root hy2-tap账户；W01 core为W02必要门禁；topology若失败仍独立记录，且不阻断已通过core的N06.E。local/collision分别执行，即使一项失败也尽量取得另一项证据；任何实际失败导致工作流失败。失败也上传证据，30天保留。权限仅contents/actions read，checkout不保留凭据。触发路径限本实验相关脚本/工作流，不修改native-build。workflow_dispatch仅在GitHub支持该分支定义的条件下可用；首次由push触发。
- W02严格获取既有run49509725742/artifact16862224379，ZIP SHA256 633fcae5f829b158d6ee614e55c7de72ec2c0b6e2f436ce8d1c46e9b9d4b4d77，内部ELF 42656B SHA256 69c549119dd7ea9f4e9383ca05abae4e53ddabeff8566d33a8a10b7ba5c6a97f；验证ZIP CRC、成员、manifest、字节hash、file/readelf/help。API显示到期2027-01-14；不自动换产物或重编译，过期需明确提供同hash归档或新候选资格。此工作流不运行HY2。

## 验收边界
W01/W02新脚本提交后待首次CI语法及实际Linux能力验证；不声称已经通过。core环境门禁失败不是Adapter功能FAIL。扩展topology失败单独分析。N06.E的两模式必须均PASS方可按实测收尾。W03原生接口自动化与W04多架构之后再开展。历史C/Python、native build、双容器及main不变。Runner的内核、软件包版本以实际日志为准，不宣称固定或性能可比。

## 首轮 W01/W02 实测及 W02 交付修订（2026-12-15）

Run 49520416184/job152458133406；W01 core/topology success、冻结候选下载 success；W02 local/collision failure。Runner Ubuntu24.04.5 LTS Linux7.0.0-1020-azure amd64，iproute2 6.1.0，Python3.12.3，hy2-tap UID999/GID986，TUN10:200 mode0666。W01 非root TAP attach/零capabilities、AF_PACKET/MTU4096、隔离sysctl/强制端口、P01.01 TAP/bridge/veth双向1514B exact、非持久TAP与namespace清理、netem10ms/TBF10Mbit配置删除、父netns sysctl不变均通过，W01 CLOSED（配置能力，非性能校准）。候选ZIP/manifest/42656B SHA256验证、ELF静态及runner用户help通过。W02两个mode均在subprocess.Popen切换hy2-tap执行workspace内二进制时 PermissionError errno13，未进入被测程序，父sysctl不变。根因推定为父目录遍历权限，旧日志未记录namei，具体目录待复核；非Adapter功能FAIL。完整失败证据Artifact16868179076，7027B，SHA256 2ebdf9670d8c42afe1a95df7464f7c1576dce1fc97436c4115c73ad9e59be6f5（Actions日志）。

最小修订仅修改可移植edge runner：namei记录原路径、root创建唯一/tmp目录，复制冻结二进制为root:root 0755，目录0755，复制后重验SHA256，runuser -u hy2-tap --help预检，使用临时路径执行原edge.py；退出trap清理并保留原失败码，父netns校验不变。不放宽runner home/workspace权限，不修改C、Python业务、W01或构建工作流，不重编译。N06.E待新run验证，首轮失败保留。

## 第二轮验收收尾

Run49520864455/job152459712348 全success，W01复测、W02/N06.E CLOSED，[证据](../results/P07/n06-edge-v0.1.md)。namei确认/home/runner 0750，临时root交付解决，不改变原目录。现有工作流针对固定ELF；W03迁移N06.I与后续通用候选输入仍待实施。保留原始失败记录及Artifact到期约束。

## W03 — N06.I 本地接口回归接入（2026-12-15）

复用原始已通过的 scripts/p07-n06-interface.py（blob 3ce9faf37a67f4959f4ec8bb777d6a8173ac6d8d），不改变任何断言、业务逻辑及固定ELF SHA256。新增 scripts/p07-n06-interface-run.sh BINARY client|server，从已验证的N06.E临时交付方式衍生；root私有随机目录复制并二次hash，目录/ELF 0755，hy2-tap --help，退出清理；每角色单独新unshare --net，核对父netns及只有lo，创建STP关闭的br-test及hy2-tap所有的Persistent tap0，MTU1500，无IP配置（lo up，tap/bridge addrgenmode none，不宣称完全无背景帧），桥仅接tap0。调用原N06.I；检验原harness中的identity、idle、双向帧、peer、信号、30s控制超时及计数，删除临时设备并检查只剩lo，父netns/sysctl不变。90s外层时限；异常时依靠netns/VM生命周期，未改变宿主网络。

原工作流新增两个独立步骤W03 client/server，各自要求W01 core/topology及candidate通过；W02照旧独立执行，任一业务失败不阻断其他具备准入条件的用例，最终七项状态全部success才整job通过。证据新增n06i-client.log/n06i-server.log，verdict记录W03；不重复建设环境、不修改W02脚本。原C及两份Python参考不改，仍固定N04 Artifact16862224379（到期2027-01-14），W03仅完成既有验收迁移；接受新构建候选及架构ABI解耦另归N07/W04，避免放宽当前冻结准入。待首次W03 CI语法和实机审核；N06原有收尾不变。

## W03 验收收尾

[W03实测](../results/P07/w03-interface-regression-v0.1.md) Run49521822064 全七项success；W03 CLOSED。原harness/冻结ELF不变，控制/帧计数与Incus一致，背景帧有差异。后续[N07/W04草案](p07-n07-multiarch-plan.md)先处理新候选准入与ABI解耦，不提前改变现有固定hash工作流。

N07.01新增候选模式，原冻结模式默认行为及原工作流不变；四入口仅参数化预期hash。独立build/test job与负向门禁见[p07-n07-multiarch-plan.md](p07-n07-multiarch-plan.md)，待CI。

N07.01 [收尾](../results/P07/n07-candidate-admission-v0.1.md)；N07.02 双LP64架构候选matrix及W01架构门禁扩展待CI，32位暂不放行。

## E07.D06 — CLI v1.2 跨 namespace 专项

复用 N07.02 build/test 双job、同run候选身份及既有W01–W03门禁。新增 `scripts/p07-e07-address-run.sh BINARY EXPECTED_SHA256` 与 `scripts/p07-e07-address.py`；不改 C、编译配方或 N06.I/E。root runner 验证hash、临时交付非root可执行文件；90s外层超时；fresh outer netns 内建立两独立子netns（unshare keeper、Python 3.12+ os.setns），专用veth MTU1600、192.0.2.0/29，无默认路由；每端独立tap0/br-test及brp/end0，L2 MTU1500且无IP。传输veth不加入业务桥。测试固定同端口不同IP、64/1514B双向完整帧、错误来源IP和端口数据拒绝、非法HELLO不建/换peer、ACK来源检查、合法动态peer更新及旧peer拒绝、新peer双向1514B、Client bind :0 双向帧、实际日志地址、非root及零Prm/Eff/Amb、正常退出、Persistent TAP保留/清理。错误ACK测试验证无额外READY及后续功能，不单独证明超时不被刷新；原N06.I覆盖控制超时。无HY2，不进行性能测试或公网部署验收。父netns及端口sysctl不变；失败仍上传日志；新增独立verdict并纳入整job通过条件。amd64/arm64首轮CI待验收，ARMv5实际目标仍待。

### E07.D06 验收收尾

[实测及Artifact独立审核](../results/P07/e07-d06-address-v0.1.md)：Run49669297567双LP64所有Job及Step成功，D06 CLOSED（CI范围），保留既有N06.I/E回归。四份ZIP实际下载校验、ELF/manifest与确定性帧哈希复算完成。ARMv5新版实机与D07实际部署不在此验收范围。
