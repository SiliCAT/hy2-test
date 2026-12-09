# P00 B01–B06 构建资格审查实测记录 v0.1

验收日期：2026-12-09。范围：原版源码资格审查，不是 Datagram 性能或 ARM 实机验收。

## 三轮收敛

| Run | Commit | Hysteria | sing-quic | 实测发现 |
|---|---|---|---|---|
| [48246388832](https://github.com/SiliCAT/hy2-test/actions/runs/48246388832) | a7b79b3 | B03 FAIL | B03 FAIL | Go 更新 sum 文件导致全文件 hash 不符；临时模块缓存删除遇只读权限 |
| [48247101920](https://github.com/SiliCAT/hy2-test/actions/runs/48247101920) | 41389d2 | B03 FAIL | B01–B06 PASS | 新增条目审核通过；Hysteria 两条 workspace 冗余记录删除触发严格规则 |
| [48247691153](https://github.com/SiliCAT/hy2-test/actions/runs/48247691153) | 9037f5803e875cde534eb8a94020ba6edd99b3fe | B01–B06 PASS | B01–B06 PASS | 无损去重规则通过；原版双架构构建与证据交付完成 |

三轮均未修改上游生产源码、源码锁、Go 版本或构建参数。第三轮两个 Job 分别为 148110138009、148110137646。Runner Ubuntu 24.04 amd64，Go 1.26.12，CGO=0，GOAMD64=v1，GOARM64=v8.0，原版 release 构建；独立缓存、GOTOOLCHAIN=local、GOSUMDB=sum.golang.org。

## 实测矩阵（第三轮）

| 项 | Hysteria | sing-quic |
|---|---|---|
| B01 源码 | 固定 tag object 与 commit 通过 | 固定 commit 通过 |
| B02 Go | go1.26.12 linux/amd64 | 同左 |
| B03 | 35 条新增、2 条无损去重 | 18 条新增、0 条去重 |
| B04 | 5 个顶层测试，14 个子测试；全部通过；amd64/arm64 release 构建通过 | hysteria2 无原版测试文件；amd64/arm64 库编译通过 |
| B05 | amd64 version/help、两架构 ELF/build info、校验全部通过 | 前后依赖图与校验清单一致 |
| B06 | 二进制与证据上传成功 | 证据上传成功 |
| 退出 | 0；缓存清理无输出 | 0；缓存清理无输出 |

Hysteria 上游测试：core/internal/frag 的 TestFragUDPMessage（3 子测试）、TestDefragger（11 子测试），core/client 的 TestUDPSessionManager，core/server 的 TestUDPSessionManager 与 TestUDPSessionManagerHookHold。0 失败、0 跳过。不是全部上游测试；未执行 T05 专项。sing-quic 无原版测试文件，不计为功能通过。

## 独立产物复验（C01）

通过 GitHub 下载全部 3 份 ZIP，独立计算完整 ZIP SHA256，与服务端 digest 一致，ZIP CRC 检查通过。再读取 Hysteria tar.gz，核对外部 tar 哈希及内部 SHA256SUMS 所列全部 14 个文件；两二进制 tar mode 为 0755。证据 ZIP 内 B03/B05 原始 graph、依赖清单、校验新增/去重表逐字节一致，实际 sum 文件逐项核对 qualified 清单。未在实验容器运行二进制。

| Artifact | ID | bytes | SHA256 |
|---|---:|---:|---|
| [Hysteria binary ZIP](https://github.com/SiliCAT/hy2-test/actions/runs/48247691153/artifacts/16257730778) | 16257730778 | 17760426 | 5372176aea6493afcc8d99cca5db32bccdb7c54f0f57249b3ed0fae3b45cc353 |
| [Hysteria evidence ZIP](https://github.com/SiliCAT/hy2-test/actions/runs/48247691153/artifacts/16257845576) | 16257845576 | 193378 | 0c04caeaeb375f38407b52a976e222d3ccabc3e16ef045a8dc676501b21bec52 |
| [sing-quic evidence ZIP](https://github.com/SiliCAT/hy2-test/actions/runs/48247691153/artifacts/16258005818) | 16258005818 | 40802 | 73526e71836d0705d636da59e1746be9d592657c334aff4869c09382604ab73b |

tar.gz SHA256: 98de44b3b65b0714964c7f74c5b0e84080dc77ddf2cce226f16cc052ddfc3689

| 二进制 | bytes | SHA256 |
|---|---:|---|
| hysteria-linux-amd64 | 25170082 | dd820f6044488cb92436ee3e23fb79df649a1e7e7b846c33b6c261ed20711ebb |
| hysteria-linux-arm64 | 23330978 | 7ed36e5247410e8678da35f7385d70d6b1d57799a110f2b50cb82771efc1c0c5 |

这些 SHA256 仅绑定该次产物；后续构建日期等元数据可变化，不要求二进制逐字节相同。Artifacts 到期 2027-01-08；完整 ZIP 应由研究者另行归档，不将二进制和完整原始日志提交 Git。

## C02 依赖基线

| 对象 | 模块图条目 | 原始 JSON SHA256（含路径） | 归一化 JSON SHA256 |
|---|---:|---|---|
| Hysteria | 132（3 个 workspace 主模块） | ada19248f43d230bee9767cf70cbe47bb77e6c08813e789981ae684086902f08 | b1a8502a2ad25e0d21e7789285711d368e09a8bda28bb6ab4beb0af4822cdfa3 |
| sing-quic | 34（1 主模块） | 1d74f3eae5e8d2640d160e47f7f1ad5b42c31cbc42088d6b7c37d51a05665786 | 4e380457aa57d95031fad8eb1662fc95d5e6a8dd81503401dcc1389d6fb30a15 |

计数为 go list -m all 条目，不代表实际链接进程序的依赖数。实际模块路径/版本表、完整增量及去重记录、原始/qualified 文件哈希清单、完整归一化图哈希存放于 [configs/p00-locks](../../configs/p00-locks/)。原始图 JSON、原始/最终 sum 副本及完整日志仍位于已复验的 Artifact。两条去重均在原始及最终 app/go.sum 存在相同 h1。跨轮次 B03 检查依据该次下载证据而非重新生成的任意 baseline。B05 继续使用轮内原始图 cmp。

## 未完成 / 准入范围

- 新增跨轮次校验已通过测试分支及 main 回归（见下文）；拒绝非法 checksum 删除/替换等独立负向测试待补充。
- B07 实机产物准入、环境补录、资源保护水位和 T01–T04 参数确认尚未完成。
- ARM64 为交叉编译静态验收；sing-quic 为库编译；无 TAP、UDP 功能、性能或互操作结论。

## C04–C05 正式回归与收尾（2026-12-09）

| Run | Commit | 分支 | Hysteria | sing-quic |
|---|---|---|---|---|
| [48249583518](https://github.com/SiliCAT/hy2-test/actions/runs/48249583518) | c3b3d3acf1a44b91a630d28f362d40534cf20096 | test/p00-build | PASS | PASS |
| [48249904501](https://github.com/SiliCAT/hy2-test/actions/runs/48249904501) | 同上 | main | PASS | PASS |

测试分支回归成功后，main 从 60d99f9 快进到 c3b3d3a，无 merge commit。第五轮两 Job 148117432485（Hysteria）、148117432043（sing-quic）。B01–B06 全通过；两套均明确输出 Frozen dependency baseline: PASS；B03/B05 依赖文件与同轮原始 Module Graph 一致。Hysteria 35 新增、2 冗余去重，5 顶层测试及 14 子测试通过、0 失败/跳过；sing-quic 18 新增、0 去重，两架构库编译通过，hysteria2 无原版测试。两 Job exit-code=0，cache-cleanup.txt 为空。

第五轮三份 Artifact 均实际下载、ZIP CRC 验证、SHA256 对照 GitHub 元数据通过；Hysteria tar.gz 外部校验及内部 SHA256SUMS 的 17 个文件均验证，二进制 mode 0755。两证据 ZIP 内 frozen-evidence.sha256 各项校验、B03/B05 清单及原始图一致性独立复核通过。归一化图 SHA256 仍为 Hysteria b1a8502a2ad25e0d21e7789285711d368e09a8bda28bb6ab4beb0af4822cdfa3、sing-quic 4e380457aa57d95031fad8eb1662fc95d5e6a8dd81503401dcc1389d6fb30a15。

| Artifact | ID | bytes | SHA256 |
|---|---:|---:|---|
| [Hysteria binary ZIP](https://github.com/SiliCAT/hy2-test/actions/runs/48249904501/artifacts/16258009559) | 16258009559 | 17774536 | 47a7aa4e2e546f8dd624de48e1e8487263238fe1ea9455e4a0c7dce3190caf4c |
| [Hysteria evidence ZIP](https://github.com/SiliCAT/hy2-test/actions/runs/48249904501/artifacts/16257583768) | 16257583768 | 209425 | b88a4b8b0a6fb2009da3bd2d37f32fd02c9ae6ae935ec62a64ed4d9c2037cb2b |
| [sing-quic evidence ZIP](https://github.com/SiliCAT/hy2-test/actions/runs/48249904501/artifacts/16258710623) | 16258710623 | 45715 | 3bf5d9602be70e65d8852497ccca0f4f5d6d6ccd22e3a49963be110cd4911c18 |

tar.gz SHA256：24b90e360f07f21472e91808c65374bd5ee34e7c4ba1c518b976cc88673df53c

| 二进制 | bytes | SHA256 |
|---|---:|---|
| hysteria-linux-amd64 | 25170082 | eb4d9a6a29a04a6c6324d7e557db37f8b59a1d634df8afedf7e2ce4e2d8e587c |
| hysteria-linux-arm64 | 23330978 | 45b8ab1fe3cedd92b756ca21d077e46e607ac06ac5e184d9185cc2c42522cc54 |

第五轮作为 B07 候选交付基线。第三轮证据仍保留；两轮二进制 hash 不同，不宣称 bit-for-bit reproducibility。第五轮 Artifact 到期 2027-01-08，需独立归档。

**B01–B06 / C01–C05：PASS，收尾完成。** 准予进入 B07；未执行目标 Incus 容器内二进制运行、ARM 实机验收、资源保护确认或正式 UDP 性能实验。此次收尾仅更新文档，不修改构建业务、锁定清单或上游代码。
