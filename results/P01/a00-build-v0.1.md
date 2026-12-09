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

## 第二轮：干净构建身份回归（2026-12-09）

Run [48257112178](https://github.com/SiliCAT/hy2-test/actions/runs/48257112178)，job 148141452487，commit 15cec5c047c0fa1c467bc235aaf2d2eb2ad75609。全部步骤 success。go1.26.12 linux/amd64，GOAMD64=v1，CGO_ENABLED=0，trimpath=true。实际 Build Info vcs.revision 与该 commit 完全一致，vcs.modified=false；独立下载证据并验证 source-status-before.txt / source-status-after.txt 均为空。四个 Go 测试再次全部 PASS。双工两个端点各发送 20、实际接收 20、唯一有效 20，缺失、重复、乱序、内容异常、长度错误、foreign 全为 0，exit 0；缺帧负向 expected=1/raw=0/missing_unique=1，status FAIL，exit 1，断言 PASS。

| Artifact | bytes | SHA256 |
|---|---:|---|
| [16260508169](https://github.com/SiliCAT/hy2-test/actions/runs/48257112178/artifacts/16260508169) | 2100042 | 02292604d4702ca9b98086cfeb1346b46df5df58663f613e6a430a8bff9f858a |
| [16261635563](https://github.com/SiliCAT/hy2-test/actions/runs/48257112178/artifacts/16261635563) | 4392 | b321135fe54692817feef75bb2677ab4e7915974d8c1bb10c30533fbeb4452c0 |

两份 ZIP 下载后实际 SHA256 与服务端 digest 一致、ZIP CRC 无错误；二进制 tar.gz SHA256 592870973a3e1a6c6b7d960656becf36ace133aa2a6d442b2b315089e9da2906，与附属文件一致；内部 SHA256SUMS 的 5 个文件均逐项核对，bin/dtq mode 0755。二进制 3698967 B，SHA256 9e6a85234a02ae577c443f973234a6d9b35d8fc19263a14985bc16cb512d6160。

P01.02–04 CI 功能验收、P01.05 构建资格审查 PASS。第二轮产物准予用于 P01.06，第一轮不再作为候选。保留原证据，两份新 Artifact 到期 2027-01-08。实机 runner 尚未运行，E01/E02、最终 P01 结项和合并均待实测。此次只追加验收记录与状态，不触发构建，不改变被测程序或运行脚本。

## 实机交付追踪

第二轮产物 16260508169 已按锁定 ZIP 和二进制 SHA256 完成 P01.06 交付；实测 9/9 用例、15,000 个唯一有效数据报。见 [A00 功能验收记录](a00-functional-v0.1.md)。本记录不把随后文档提交或 main 构建产物视作此次实机被测二进制。
