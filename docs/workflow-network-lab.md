# W01/W02 Linux 网络实验工作流（N06.E）

2026-12-15 用户确认：原 pve:hy2-test 已销毁，不重建常驻实验容器；先建设 GitHub Actions 网络实验环境。E00/P01.01 与 P07-X/L01–L03 历史单容器成果保留；现有双容器 pve:hy2-client/server 继续用于实际部署。暂不移植全部历史 harness、不拆独立框架仓库、不启动W03/W04。

## 分层与运行
- scripts/lab-preflight.sh core|topology：普通Linux root命令，不依赖GitHub/Incus；目前amd64，复用历史P01.01 ioctl ABI。core实测新netns、TUN设备、非root persistent TAP attach/零caps、AF_PACKET、MTU4096、隔离端口范围写入及强制分配。topology调用未修改的P01.01（真实TAP/Bridge/veth双向1514B）并在新netns设置/删除netem与TBF；仅配置验收，不是延迟/限速精度校准。
- scripts/p07-n06-edge-run.sh BINARY local|collision：root、冻结二进制SHA256、每次新的unshare --net、90s超时、检查调用者netns及端口范围不变，调用原p07-n06-edge.py，后者不改。预检/业务都不在调用者netns写sysctl。异常中断依赖独立netns生命周期及VM销毁；本地运行需已有hy2-tap账户与设备权限。
- .github/workflows/p07-native-local-test.yml：ubuntu-24.04，临时VM准备iproute2/util-linux/python3等和非root hy2-tap账户；W01 core为W02必要门禁；topology若失败仍独立记录，且不阻断已通过core的N06.E。local/collision分别执行，即使一项失败也尽量取得另一项证据；任何实际失败导致工作流失败。失败也上传证据，30天保留。权限仅contents/actions read，checkout不保留凭据。触发路径限本实验相关脚本/工作流，不修改native-build。workflow_dispatch仅在GitHub支持该分支定义的条件下可用；首次由push触发。
- W02严格获取既有run49509725742/artifact16862224379，ZIP SHA256 633fcae5f829b158d6ee614e55c7de72ec2c0b6e2f436ce8d1c46e9b9d4b4d77，内部ELF 42656B SHA256 69c549119dd7ea9f4e9383ca05abae4e53ddabeff8566d33a8a10b7ba5c6a97f；验证ZIP CRC、成员、manifest、字节hash、file/readelf/help。API显示到期2027-01-14；不自动换产物或重编译，过期需明确提供同hash归档或新候选资格。此工作流不运行HY2。

## 验收边界
W01/W02新脚本提交后待首次CI语法及实际Linux能力验证；不声称已经通过。core环境门禁失败不是Adapter功能FAIL。扩展topology失败单独分析。N06.E的两模式必须均PASS方可按实测收尾。W03原生接口自动化与W04多架构之后再开展。历史C/Python、native build、双容器及main不变。Runner的内核、软件包版本以实际日志为准，不宣称固定或性能可比。
