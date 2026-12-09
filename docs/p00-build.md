# P00 构建资格审查工作流 v0.1

状态：第三轮 Run 48247691153 的 B01–B06 全部通过，三个 Artifact 均独立下载并验证。具体三轮记录见 [构建资格审查记录](../results/P00/build-qualification-v0.1.md)。跨轮次锁定检查已加入 B03，测试分支 Run 48249583518 与 main Run 48249904501 均通过；main 三份 Artifact 独立复验通过；不代表 P00 完成。

## 固定输入

- `.go-version`：Go 1.26.12，2026-12-08 发布的 Go 1.26 补丁版（[Go Release History](https://go.dev/doc/devel/release)）。以实际成功编译与测试作为准入证据。两个独立 job 使用同一精确工具链；GOTOOLCHAIN=local、GOENV=off，关闭 Actions Go cache，工作目录使用一次性 mod/build cache。
- `configs/p00-sources.sh`：固定 Hysteria tag、annotated tag object、完整 commit 和 sing-quic 完整 commit。源码不 vendoring、不 patch。
- Ubuntu 24.04 amd64 runner；Linux amd64 v1 / arm64 v8.0；CGO=0。Hysteria 使用固定源码自带的 hyperbole.py build -r，保留上游 Release flags、版本及构建日期；不宣称逐字节可重复，构建日期等元数据可能变化。
- Actions 使用完整 SHA 固定 checkout/setup-go/upload-artifact；只读 contents 权限，checkout 不保留凭据。

## 工作流职责

| 编号 | 执行方式 |
|---|---|
| B01 | 按锁定身份获取源码，验证 tag 对象、peeled commit、HEAD、工作树及依赖文件 hash |
| B02 | 精确 Go 版本与主机架构断言、目标 Go env 和构建策略记录 |
| B03 | 下载声明依赖、go mod verify、实际 module graph（JSON）、源码与版本声明不变、checksum 增量审计 |
| B04 | Hysteria core/internal/frag、core/client、core/server 的原版测试，随后官方 Release 构建；sing-quic hysteria2 库原版测试/编译，分别构建 amd64/arm64 |
| B05 | amd64 version/help、双架构 ELF 与 Go Build Info、依赖和源码最终检查、打包与 SHA256；ARM64 未执行；sing-quic 无独立二进制 |
| B06 | 两个 job 分别上传证据（失败也尝试上传），Hysteria 仅成功才上传发行包；Artifacts 30 天 |

不执行上游全部集成测试；不启动外部服务；不创建 P01 adapter。sing-quic 无测试文件时记录实际清单及 Go 输出，不计作测试用例通过。B03 允许 Go 在临时工作副本内增加格式有效的 checksum 条目；唯一允许的删除是 go.work.sum 中的冗余条目，且必须证明完全相同的 module/version/hash 在同一个已跟踪的成员 go.sum 中原本存在并在审核时保留。普通 go.sum 条目不得删除，任何既有 checksum 值不得替换或产生冲突，go.mod/go.work 和其他源文件不得变化。保留原始 SHA256、实际 checksum 文件、新增表、去重表（含保留副本的文件路径）与完整 Git diff，保持 GOSUMDB 和 go mod verify。B05 必须复核 B03 后的清单哈希及 Module Graph 完全相同；若 B04 引入新变化，则失败并留证。第三轮的实际新增及无损去重已归档并锁定；B03 现在还必须与 configs/p00-locks 中的固定证据 SHA256 和明文清单一致。不得自动接受新的 checksum 差异，不自动 tidy 或升级。第二轮 Hysteria diff 实测新增 35 条、删除 2 条；删除的 github.com/rogpeppe/go-internal v1.9.0/go.mod 与 golang.org/x/term v0.45.0/go.mod 在固定 Commit 的 app/go.sum 中均有完全相同的 h1 值。此为可验证的无损去重，不是放行任意删除。退出清理优先使用 go clean -modcache，必要时仅对私有临时缓存恢复写权限。

## 跨轮次依赖基线

每套实现独立保存 dependencies-before.sha256、dependencies-qualified.sha256、checksum-additions-b03.tsv、checksum-deduplicated-b03.tsv、module-versions.tsv 及 evidence.sha256。完整 go list -m -json all 输出移除机器相关 Dir/GoMod 字段（递归），按 Path 排序，JSON 键排序、紧凑序列化、ASCII 转义、末尾 LF，得到 module-graph-normalized.json。原始及归一化 JSON 均保留于新证据 Artifact；完整归一化图哈希和版本清单用于跨轮次比较。B03 核对固定证据哈希及明文记录，B05 继续核对同一轮构建前后原始 Module Graph 与依赖文件不变。不能因新构建成功而自行更新锁。

## 触发

修改工作流、版本锁或构建脚本时，push 到 main/test/** 自动触发；合并到默认分支后也可手动 Run workflow。首轮测试分支不等于正式冻结。

## 交付

- p00-hysteria-evidence-<run>-<attempt>：阶段记录、完整构建日志、测试 JSONL、测试汇总、module graph、校验信息、工作树最终状态、失败 diff。
- p00-sing-quic-evidence-<run>-<attempt>：同类证据、库编译记录，无可执行程序。
- p00-hysteria-linux-<run>-<attempt>：tar.gz 和对应 .sha256；tar 内保留可执行权限及 SHA256SUMS，含两架构二进制和构建身份材料。

下载并解开 Actions artifact 后，先在文件所在目录执行：

```bash
sha256sum -c hysteria-v2.14.0-linux.tar.gz.sha256
mkdir -p hy2-p00
tar -xzf hysteria-v2.14.0-linux.tar.gz -C hy2-p00
(cd hy2-p00 && sha256sum -c SHA256SUMS)
```

核对 run/attempt 与成功 job，核对 source.txt、go-version.txt 和 buildinfo，再进入 B07。校验值用于检测传输错误，不是上游签名或可信发布证明。

## 复用

已安装精确 Go 版本、Git、Python3、jq、binutils、file、GNU coreutils/tar 的 Linux amd64 构建环境中，从仓库根运行：

```bash
bash -n scripts/p00-build.sh
bash scripts/p00-build.sh hysteria build/hysteria
bash scripts/p00-build.sh sing-quic build/sing-quic
```

脚本拒绝复用已有阶段记录/发行目录；另选空输出目录即可重跑。正式证据以 Actions run 记录为准。
