# P01.06 A00 实机功能验收记录 v0.1

日期：2026-12-09。判定：PASS（有限功能用例）。依据研究者提交的完整控制台文本，经独立解析其中 18 份 JSON 端点报告及退出码。提交的文本副本 24,782 B，SHA256 55d8e9c443baaf07327be94411e3ed2f0c23f5eb55590c4a3815a68a59fa55c9（包含命令及 CRLF，不是仅由 tee 生成的原始日志文件 SHA256）。原始证据由研究者另行归档，不提交未经审查的控制台内容。

## 身份及环境

- 实际执行 checkout：40e7adaa71ff02e260e40533f513818800145bdc（仅文档收尾）；runner 代码来自 15cec5c047c0fa1c467bc235aaf2d2eb2ad75609。
- 被测 dtq：Run 48257112178 / Artifact 16260508169，构建 commit 15cec5c047c0fa1c467bc235aaf2d2eb2ad75609。ZIP SHA256 02292604d4702ca9b98086cfeb1346b46df5df58663f613e6a430a8bff9f858a，管理端校验 OK；解包二进制及目标容器实测 SHA256 均为 9e6a85234a02ae577c443f973234a6d9b35d8fc19263a14985bc16cb512d6160。
- E00/B07 已验收的专用 amd64 Incus 容器。E01 独立 namespace 内 loopback MTU 65536；E02 两个独立 namespace 及 veth MTU 1500，IPv4 10.200.0.1/24 与 10.200.0.2/24，端口 19001/19002。IPv4/IPv6 路由快照无默认路由；qdisc noqueue，无故障注入。未修改实例配置。
- 100 PPS 名义发送间隔，1000 个数据报/活跃方向，20 s 接收窗口，3 s 发送延迟，种子每次重复 (2,3)/(4,5)/(6,7)，反向校验种子互换。最早端点开始 08:07:53.016651574Z，最后端点结束 08:10:53.494505308Z，约 180.48 s；包含等待窗口，非吞吐或延迟测量。

## 全部轮次

| 用例 | 重复 | A→B 唯一有效 | B→A 唯一有效 | 两端 exit | 结论 |
|---|---:|---:|---:|---|---|
| E01 单向 random 64 B | 1 | 1000 | 不适用 | 0/0 | PASS |
| E01 双向 frame 1514 B | 1 | 1000 | 1000 | 0/0 | PASS |
| E01 单向 random 64 B | 2 | 1000 | 不适用 | 0/0 | PASS |
| E01 双向 frame 1514 B | 2 | 1000 | 1000 | 0/0 | PASS |
| E01 单向 random 64 B | 3 | 1000 | 不适用 | 0/0 | PASS |
| E01 双向 frame 1514 B | 3 | 1000 | 1000 | 0/0 | PASS |
| E02 双向 frame 1514 B | 1 | 1000 | 1000 | 0/0 | PASS |
| E02 双向 frame 1514 B | 2 | 1000 | 1000 | 0/0 | PASS |
| E02 双向 frame 1514 B | 3 | 1000 | 1000 | 0/0 | PASS |

| 汇总 | E01 单向 | E01 双向 | E02 双向 | 合计 |
|---|---:|---:|---:|---:|
| attempted / api_ok | 3000/3000 | 6000/6000 | 6000/6000 | 15000/15000 |
| expected / raw_received | 3000/3000 | 6000/6000 | 6000/6000 | 15000/15000 |
| valid_received / unique_valid | 3000/3000 | 6000/6000 | 6000/6000 | 15000/15000 |
| api_error、duplicate、reordered、missing_unique、count_shortfall、excess_count、wrong_length、content_mismatch_or_unknown、foreign_peer（各项） | 0 | 0 | 0 | 0 |

全部 18 份报告 status PASS、exit 0；15 个活跃发送端点、15 个活跃接收端点。3 个 namespace 清理 PASS，runner exit 0。外部交付临时目录清理命令已在执行脚本中安排，但日志未单独输出其清理标记，不另宣称已独立核验。

## 观察及边界

E02 左侧 veth-a 快照记录 NO-CARRIER/LOWERLAYERDOWN 及 linkdown route；右侧 veth-b 随后记录 LOWER_UP/UP。runner 按先配置并采集左侧、再配置并采集右侧的顺序执行，符合对端尚未 up 时的初始化快照；之后 E02 三轮完整交付证明功能路径可用。没有再次采集左侧最终 link 状态，不能将初始快照当成实际传输期故障；后续 A01 应在两端都配置完成后记录链路状态。右侧 IPv6 link-local tentative 为初始化快照，本用例只发送 IPv4 UDP。

1514 B 为 UDP payload 中的模拟 Ethernet Frame（不含 FCS）；在 1500 MTU veth 上可涉及 IPv4 分片，未抓包或采集分片计数，不能认定已直接验证 IP 分片序列，更非 HY2 分片证据。真实 TAP fd/bridge 的二层读写由 P01.01 单独验收。未执行独立反向起始、空闲后反向、全零/固定/VLAN 实机、完整尺寸扫描或 HY2 传输测试，不将本次有限用例外推为全部 T01/T02/T04 或 P07 通过。无性能/资源研究。

## P01 收尾及后续

P01.01 实机 TAP、P01.02–04 单元与 CLI 功能、P01.05 干净构建身份及交付、P01.06 实机 A00 均已通过。保留测试分支及原构建证据；main 回归为独立仓库集成检查。下一阶段 A01 使用同一 dtq 与固定 Hysteria 原版二进制，设计隔离的 UDP forwarding 端到端验证；不改上游，不引入性能研究。注意 UDP forwarding 会话由客户端首个数据报建立，服务端回程目的地址取决于实际转发 socket；需先核对并建立明确会话预热与回程路径，不能直接把 A00 固定 peer 参数套入 A01。

## main 集成回归

main 与 test/p01-functional 快进至 1b138fd09be6aa8465a3b1440c44c090bc858c00。Run [48259030177](https://github.com/SiliCAT/hy2-test/actions/runs/48259030177)，job 148147886922 全步骤 success；实际日志 vcs.revision=1b138fd09be6aa8465a3b1440c44c090bc858c00 / vcs.modified=false、双工与缺帧负向 PASS、包 hash 检查 PASS。此次审核基于工作流日志，未独立下载 main 新产物；P01.06 与后续 A01 沿用已实机验收的第二轮固定二进制。P01 结项。
