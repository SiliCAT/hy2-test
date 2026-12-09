# A01 原版 Hysteria UDP Forwarding 实机验收 v0.1

2026-12-09，目标 E00/B07 专用 Incus 测试床。Harness efa1ff364c570bc85a677c834df22c61b70c3e98。用户提供完整控制台文本副本 42743 B，SHA256 aa4291c6435f99da1ae62ee001442134c7d419b3e0b2cba9ad5fcbe09b7846a3；不是仅由 tee 产生的原始日志 hash。独立解析 18 份 JSON 端点报告。

固定 P00 Artifact 16258009559，Hysteria v2.14.0 amd64 SHA256 eb4d9a6a29a04a6c6324d7e557db37f8b59a1d634df8afedf7e2ce4e2d8e587c；P01 Artifact 16260508169，dtq SHA256 9e6a85234a02ae577c443f973234a6d9b35d8fc19263a14985bc16cb512d6160。管理端 ZIP/二进制及容器内二进制 hash 均通过。

E02 两 namespace/veth MTU 1500，LOWER_UP/UP、noqueue、无默认路由；TLS CA/SNI 校验、UDP enabled、每轮全新 HY2 连接及一个 Session；bootstrap/ACK 9/9，复用相同本地源端口，回程实际 peer 每轮捕获。100 PPS 名义速率，1000 数据报/活跃方向、25s 接收窗口、3s 发送延迟（reverse 5s），60s idle timeout。

| 用例 | 轮次 | A→B | B→A | outbound port | 结论 |
|---|---:|---:|---:|---:|---|
| forward 64 B random | 1 | 1000 | — | 53134 | PASS |
| duplex 1514 B frame | 1 | 1000 | 1000 | 49119 | PASS |
| reverse 1514 B frame | 1 | — | 1000 | 47135 | PASS |
| forward 64 B random | 2 | 1000 | — | 36744 | PASS |
| duplex 1514 B frame | 2 | 1000 | 1000 | 60125 | PASS |
| reverse 1514 B frame | 2 | — | 1000 | 53412 | PASS |
| forward 64 B random | 3 | 1000 | — | 56672 | PASS |
| duplex 1514 B frame | 3 | 1000 | 1000 | 50129 | PASS |
| reverse 1514 B frame | 3 | — | 1000 | 55786 | PASS |

全部 18 份报告 PASS/exit 0；attempted/api_ok/expected/raw_received/valid_received/unique_valid 各 12000；api_error/duplicate/reordered/missing_unique/count_shortfall/excess_count/wrong_length/content_mismatch_or_unknown/foreign_peer 各 0。1514 B 模拟帧共 9000；reverse 正式阶段 A recv/send null，B 独立 send；不是 echo，也不是服务端无 Session 主动建连。全部 9 个 EOF WARN 发生在主动关闭客户端之后，不判传输期错误。两 namespace 清理、guest delivery 清理及两个 exit 0 均确认。

A01 PASS（有限正常路径功能用例）。1514 B 完整交付支持正常分片/重组能力，但未直接观测片数/顺序，不覆盖分片交错、60s 超时重建、真实 TAP、VLAN/IPv6 或弱网；不宣称无损协议或生产准入。下一步用户决定优先验证外置 TAP Adapter，复用原版 HY2，不为 A02/A06 或性能研究增加前置门槛。
