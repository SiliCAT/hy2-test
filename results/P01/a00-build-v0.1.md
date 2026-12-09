# P01.05 A00 首次构建资格记录

日期：2026-12-09。Run [48256267897](https://github.com/SiliCAT/hy2-test/actions/runs/48256267897)，job 148138646349，commit 2054ac5fbff911fa4929d8c3c73c8d37c500bb9d。

全部工作流步骤 success；go1.26.12 linux/amd64，GOAMD64=v1、CGO_ENABLED=0、trimpath=true。Module Graph 实测仅自身主模块，无额外依赖。TestPatterns、TestDistinct、TestIdentical、TestUDPBoundaryAndClose 均 PASS，无失败/跳过；cmd/dtq 无独立 Go 测试文件，其功能由 CLI smoke 覆盖。

| 项目 | 结果 |
|---|---|
| CI 双工 | 两端各发送 20、收到 20、唯一有效 20；1514 B；缺失、重复、重排、长度错误、内容异常、foreign 均为 0；两个 exit 0 |
| CI 缺帧负向 | expected=1，raw=0，missing_unique=1，count_shortfall=1，status=FAIL，exit 1；负向断言 PASS |
| ZIP 复验 | 两份 SHA256 与 GitHub 元数据一致；CRC 无错 |
| 二进制包复验 | tar.gz 与附属 hash 一致；SHA256SUMS 5 项全通过；bin/dtq mode 0755 |

| Artifact ID | bytes | SHA256 |
|---|---:|---|
| [16260387694](https://github.com/SiliCAT/hy2-test/actions/runs/48256267897/artifacts/16260387694) | 2100120 | 3b2acae18a65ed872ee5e2132fc246e2b37e3c7d6e5dc88baa53f1de53a2cad2 |
| [16259869306](https://github.com/SiliCAT/hy2-test/actions/runs/48256267897/artifacts/16259869306) | 4131 | c13c98161528b02814d39df0e6898bca29391b5fa4ee47ed1582cbb69ca0d43e |

tar.gz SHA256: 2a356a39fca0d2d24696af60612c090c2acc3e3ed7d80f5fd66979b06341b432

bin/dtq: 3698967 B，SHA256 1a43fbf8c839671bc02166957b10a62c6379a03d47c3cee5ed6f3820152edde9。

## 身份记录问题与修订

独立解包发现 vcs.revision 与构建 commit 一致，但 vcs.modified=true。原工作流在 Git checkout 中执行 python3 -m py_compile，未忽略 scripts/__pycache__；git diff --exit-code 不检查未跟踪文件，推定该缓存为 dirty 的原因，原始 run 未保存完整 git status，不能断言唯一原因。将 Python 缓存移至已忽略 build/，构建前后记录并断言 clean status，验证 vcs.revision 和 vcs.modified=false；不修改 Go 实现及 P00 构建。本轮功能测试 PASS，正式 P01.06 候选产物待修订后的 CI 回归确认。未在实验容器运行此产物。
