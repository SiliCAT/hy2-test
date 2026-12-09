# P01 最小 Datagram 功能工具（实施底本 v0.1）

目的：仅为 TAP 实现服务。P00 已完成；不增加资源保护、性能测量体系或第三方依赖。P01.01 实机通过（[实测记录](../results/P01/tap-preflight-v0.1.md)）；P01.02–04 代码已实施。P01.02–05 CI 验收通过（第二轮 Run 48257112178），干净构建身份与产物已独立复验；参见 [构建记录](../results/P01/a00-build-v0.1.md)。P01.06 使用第二轮产物完成 E01/E02 实机验收，9/9 用例 PASS；见 [实测记录](../results/P01/a00-functional-v0.1.md)。P01 功能实施验收完成，main 构建回归 Run 48259030177 通过。

| ID | 文件/动作 | 判据 |
|---|---|---|
| P01.01 | scripts/p01-tap-preflight.sh | 独立 namespace，真实 TAP fd、bridge、两方向 1514 B 完整帧、非持久设备及 namespace 清理 |
| P01.02 | internal/transport/transport.go | 一次 Send 对应一个 datagram；caller-owned Receive；并发单发/单收；Close 解阻 |
| P01.03 | internal/transport/udp.go、cmd/dtq/main.go | 固定 IPv4 endpoint，独立发送/接收/双工；A00 不做可靠性封装 |
| P01.04 | internal/frame、internal/validate 及 tests | 精确字节数、内容校验、缺失/重复/乱序记录；无额外传输 header |

## P01.01 实机入口

在管理端当前研究 checkout 执行（目标为已通过 E00/B07 的专用容器）：

```bash
set -o pipefail
incus exec REMOTE:INSTANCE -- bash -s < scripts/p01-tap-preflight.sh 2>&1 | tee /tmp/hy2-p01-tap.log
```

仅在随机命名的独立 netns 中创建 TAP、bridge、veth；不触碰现有网卡、系统配置或生产网络。不调用 ip netns exec / ip -n；延续 E00 的 nsenter --net。通过 TUNSETIFF 实际创建非持久 IFF_TAP/IFF_NO_PI，并通过 bridge 与 veth 实际交换 1514 B 广播 Ethernet Frame（无 FCS）；不需要 IP 配置。脚本针对 Linux amd64 ifreq 布局。如果设备节点、权限或 bridge 能力不足即失败并保留日志，不自动增加 Incus 设备、nesting、privileged 或加载宿主模块。失败后根据具体阶段分析最小必要修订。P01.01 不代表 HY2 TAP 已实现。

## A00 设计

Go 1.26.12，标准库，无第三方模块。独立发送与接收，不依赖 echo/应答。Send API 成功不等于远端收到。固定 peer 对端地址/端口过滤，完整 UDP 数据报接收缓冲（不按期望长度截断）；未知来源单独计数。不保证 UDP 不丢包、不乱序。

生成模式：random（确定性 SHA256 序列，至少 16 B），zero（全部 0），fixed（全部 0xa5），frame（实验 EtherType 0x88b5、局部 MAC、64..1514 B，无 FCS），vlan（802.1Q tag + 实验 EtherType，64..1518 B，无 FCS）。固定 seed 和 seq 生成指定长度；不在 frame 外添加测试头。random/frame/vlan 预生成摘要索引并检查唯一性；接收按摘要查找并再逐字节比对。未知内容与损坏无法确定区分，记 content_mismatch_or_unknown。乱序指首次到达有效序号低于此前最高序号，非重复到达。zero/fixed 无唯一序号，unique/duplicate/reordered/missing_unique 为 JSON null，仅比较数量及内容；相等数量不能证明不存在丢失与重复互相抵消。

每个 endpoint 独立输出 JSON；send-only PASS 仅表示发送 API 次数符合，不代表端到端 PASS。recv/duplex 完整等待有限接收窗口，验证数量、内容及唯一性（可识别时），记录重排但不以重排本身失败。超时后缺失导致 FAIL，正常等待窗口结束不算错误。READY 在 stderr，JSON 在 stdout；start-delay 是简单同步余量，不是握手，正式执行需确认两个 endpoint READY。没有自动重发、应答、CPU/RSS/吞吐/RTT 指标或资源阈值。关闭 socket 解除接收阻塞；整个用例由 deadline 限制。

## 构建及 E01 示例

构建机安装已冻结 Go 版本：

```bash
export GOTOOLCHAIN=local GOENV=off
go version
go test -count=1 ./...
CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -trimpath -o bin/dtq ./cmd/dtq
```

E01 双端示例（两个独立进程；必须核对两个 JSON 和 exit status；仅本地 loopback）：

```bash
bin/dtq -mode duplex -bind 127.0.0.1:19001 -peer 127.0.0.1:19002 \
    -tx-seed 1 -rx-seed 2 -pattern frame -size 1514 -count 1000 -pps 100 -timeout 20s -start-delay 2s -run-id e01-001 > a.json &
a=$!
bin/dtq -mode duplex -bind 127.0.0.1:19002 -peer 127.0.0.1:19001 \
    -tx-seed 2 -rx-seed 1 -pattern frame -size 1514 -count 1000 -pps 100 -timeout 20s -start-delay 2s -run-id e01-001 > b.json &
b=$!
ra=0; rb=0
wait "$a" || ra=$?
wait "$b" || rb=$?
printf 'A=%s B=%s\n' "$ra" "$rb"
test "$ra" = 0 && test "$rb" = 0
```

单向采用 send/recv，接收端先启动；发端 tx-seed 必须等于收端 rx-seed。E02 以后使用两个独立 netns 与 veth，复用相同 CLI，明确记录环境/实际参数。IPv4 UDP 1514 B 数据报在 MTU 1500 上可能产生 IP 分片，与 HY2 分片区分。P01.05 通过独立 .github/workflows/p01-build.yml 验证精确 Go 版本、单元测试、amd64 构建及 CLI 有限 loopback 双工（20 个 1514 B / 方向）和缺帧负向测试，上传证据及成功产物。CI-loopback 不冒充目标容器 E01/E02 验收。首次 CI Run 48256267897 功能通过；修订 Python 缓存路径及 clean 工作树断言后，第二轮 Run 48257112178 回归通过，vcs.modified=false。保留 P00 原构建脚本及基线不变。

## P01.06 实机功能验收入口

使用第二轮 Run 48257112178 的 amd64 产物（Artifact 16260508169；固定 bin/dtq SHA256 9e6a85234a02ae577c443f973234a6d9b35d8fc19263a14985bc16cb512d6160），核对 GitHub ZIP digest、tar.gz hash、包内 SHA256SUMS 及构建 commit；将 bin/dtq 送入容器临时目录并校验固定二进制 hash。管理端通过 stdin 执行脚本，不需要在容器内安装编译器：

```bash
set -o pipefail
incus exec REMOTE:INSTANCE -- python3 - /tmp/APPROVED_TEMP_DIR/dtq APPROVED_BINARY_SHA256 \
    < scripts/p01-a00.py 2>&1 | tee /tmp/hy2-p01-a00.log
```

参数为已验证的绝对路径和该轮 CI 的 64 位十六进制 SHA256，不使用占位值执行。脚本新建独立 E01 loopback namespace 及 E02 双端 veth namespace，不接入现有 NIC，MTU 1500、IPv4、无默认路由。每项 3 轮、1000 数据报/活跃方向、100 PPS 名义间隔、20 s 接收窗口：E01 64 B 随机单向（验证 send/recv）、E01 1514 B frame 双向、E02 1514 B frame 双向，共 9 组。确认 READY，校验两端退出码及 JSON，保留所有轮次；接收乱序记录不单独判失败。用例失败停止后续用例并记录已执行结果，清理本次进程及 namespace；管理端另行删除本次推送的临时二进制目录。E02 大于路径 MTU 的 UDP 可能依赖 IP 分片，不代表 HY2 分片验证。P01.06 不取代完整 T01/T02/T04 或 TAP 实现；全零/固定/VLAN 实机用例按后续功能需要执行。未测资源、吞吐或延迟。runner 已在 Incus 实机通过；18 份端点报告、9/9 用例、15,000 个唯一有效数据报、3 个 namespace 清理成功。实测参数与证据见验收记录。
