# P00.02 — 构建与实验记录基线（设计 v0.1）

状态：P00 完成。遵循 2026-12-09 [校准后的研究计划](research-plan.md)；原立项报告 v0.2 中性能、资源及长期压力目标延至后续独立项目。

## 1. 构建边界

构建环境与被测运行环境分离，实验容器无需安装编译器。构建交付优先 GitHub Actions artifact；不直接发布 Release。先 amd64，后 arm64。Go 版本选择以 Hysteria 1.26.0 的声明下限为起点，同时验证 sing-quic 的依赖要求；实际使用同一个经验证的精确 Go patch 版本（如无法共用，记录不同版本及理由）。不从 latest 浮动安装，不把 go.mod 的 go 指令当实际编译器版本。

- A00：项目自有最小原生 UDP 测试工具，P01 实现。
- A01：固定 Hysteria checkout 的 app 原版构建；使用同一 checkout 的 core/extras。
- A02：单独 Go 模块的实验 adapter，引用固定 checkout 的 core；不改 core 生产源码；go.work 或 local replace 路径必须可追溯。
- A06：单独 Go 模块的实验 adapter，引用固定 sing-quic checkout；库本身不当作可执行程序。P00 先编译/测试库，P01 再实现 adapter。
- 不用同一 module graph 强制统一两套 QUIC fork 的版本，不自动 go mod tidy 或 go get -u 修复失败。

### 构建任务分解

| 步骤 | 产物/检查 |
|---|---|
| B01 | 获取固定 commit，校验 HEAD、clean checkout、tag 对应关系；记录源码及 go.mod/go.sum/go.work 哈希 |
| B02 | 固定实际 Go patch 版本；GOTOOLCHAIN=local；记录 go version、go env（仅白名单字段）、GOOS/GOARCH、CGO_ENABLED、GOWORK、编译 tags/flags |
| B03 | 获取依赖；go mod verify、go list -m -json all、依赖清单；构建前后检查源码及依赖清单无未批准变更 |
| B04 | Hysteria 原版 app 构建与针对 core/frag、core/client、core/server 的原版测试；sing-quic hysteria2 package 独立编译及可用测试；记录 exit code、测试数（无 test 文件如实记） |
| B05 | amd64 原版程序 version/help 自检；go version -m、sha256sum；ARM64 交叉构建；ARM 不在 amd64 runner 上冒充运行通过 |
| B06 | 上传二进制、构建日志、manifest、module graph、SHA256 至 Actions Artifact；保留失败日志；实机下载后先校验 |
| B07 | 目标容器功能预检、现有环境记录、首轮功能参数确认 |

构建工作流已实施；第三轮 [Run 48247691153](https://github.com/SiliCAT/hy2-test/actions/runs/48247691153) 两个 Job 均通过。实际 Go 1.26.12、模块版本及完整归一化依赖图哈希已锁定至 configs/p00-locks，main 回归通过（Run 48249904501）。详见 [构建资格审查记录](../results/P00/build-qualification-v0.1.md)。B07 已通过，见 [实测记录](../results/P00/b07-qualification-v0.1.md)；进入 P01。

## 2. 实验运行记录

以下为记录字段设计。P01 只实现功能验收所需字段；性能和资源字段可选（未采集填 null 或明确说明），不为此开发额外测量体系：

| 分类 | 必填内容 |
|---|---|
| identity | schema_version, run_id, experiment_id, environment_id (E01/E02 等), group_id, implementation, git_commit, runner_git_commit, UTC 时间、重复轮次 |
| build | toolchain, module_graph_hash, binary_sha256, GOOS/GOARCH, CGO, build_flags |
| env | CPU 架构/型号/可见核数/配额、内核、OS、Incus/镜像、实际资源配置；公开记录匿名化 |
| path | topology, namespace/link MTU、地址字符串长度、PMTU 相关配置、拥塞控制、带宽配置、GSO 状态、socket buffer、qdisc 参数与前后统计 |
| workload | payload_bytes（包括实验元数据）、pattern、seed、direction、sessions、rate_pps、count 或 duration、warmup、drain、deadline |
| send | attempted, api_ok, api_error, bytes_attempted, bytes_api_ok |
| recv | raw_received, unique_valid, duplicate, reordered, corrupt, wrong_length, foreign, bytes_unique_valid |
| metrics | actual_duration、offered PPS/Mbps、goodput、RTT 分位数及样本数、进程 CPU user/system、RSS、goroutines（可得时）、cgroup 增量 |
| status | exit code、异常、重试/重连、清理结果、PASS/FAIL/INCOMPLETE、判据版本、无法归因的丢包 |
| evidence | 日志、采样、结果文件、pcap（若采集）的路径与 SHA256、敏感信息审核状态 |

不支持的指标填 null 并记录原因，不填 0。接收端重复和乱序可与其他分类重叠，须定义分类规则；unique_valid 按方向和 Session/运行代数及序号去重。分母为实际发送意图或 API 成功数量时分别命名，不混用。goodput 只计唯一有效 payload，不含外层开销；网络字节率另记。单机 RTT 用 monotonic clock；不以不同机器未校时的 wall clock 估算单向时延。采样指标注明开销与时间范围。

每次实验输出目录建议 results/raw/<run_id>/（不入 Git）；审核后的摘要及证据 hash 进入 results/。原始证据不公开生产网络或认证信息。结果清单应能定位对应 Actions artifact 或研究者本地归档。

## 3. 首轮功能实验参数（B07.05 冻结初始值）

E01 先验证功能；E02 固定独立 veth 两端、1500 MTU、无默认路由、无 netem/TBF、固定实验地址/端口，使用 IPv4，记录实际路径配置。先 A00，再 A01、A02；A06 按功能缺口使用。不在第一轮同时引入 ARM、弱网、TAP；满足必要传输条件后进入 P07。每组 3 次独立运行，记录所有轮次；不得只选择最好结果。

| 测试 | 初始参数/判据 |
|---|---|
| T01 | 64/512/1514/1518 B；随机种子固定并记录、全零、固定模式、模拟帧；100 PPS × 1000 份 smoke；零内容损坏，低负载丢帧记录并调查；不要求扩大至百万数据报 |
| T02 | 512 B 与 1514 B，100 PPS/方向；建立 Session 后分别单向 A→B、B→A、同时双向，各 10 s；另设短空闲 5 s 后 B→A；超出 idle timeout 的研究留给 T06 |
| T03 | 延至后续性能项目；必要连续收发由 T01/T02 覆盖 |
| T04 | 优先 64/512/1514 B，1518 B 作为 VLAN 功能扩展探测；100 PPS × 1000 份；其他原定尺寸、0 B 和 4071 附近等仅在查找功能边界时按需追加 |

上述为冻结的首轮功能实验输入，不是已实测性能阈值。完整性测试的序号/header 会占用 payload 内部空间；全零模式需使用独立可核验的外部计数/单独模式，不能声称包含序号的整个数据报全零。P01 需实现并验证。A00 大 UDP payload 可能发生 IP 分片；区别 IP 分片与 HY2 分片，记录 DF/PMTU 与 IP 层统计。仅看加密后的外层抓包不能证明 HY2 分片序列；T05 以固定源码单元测试补证。

## 4. P00 准入

P00 已完成真实构建、依赖与工具链冻结、实验环境补录及初始功能参数确认。专用 IncusD 测试床保持当前配置，不设置额外 CPU/Memory 限额或资源保护水位。实验保留有限用例、超时、隔离与清理，不做极限压力；不得用 E00 Python loopback 数据替代 A00。吞吐、CPU、资源节省及性能阈值属于后续项目。P01 仍需实测用例，P06 通过后实施 P07 TAP。
