# P07-L 首轮观测故障记录 R01

日期 2026-12-09；harness 445b022d68da7d9a1f90264001b61f1b99832012；用户提交控制台文本副本 48182 B，SHA256 a47031b8d7347fc20567784439c2678f44c6e84f909a66f9299fb763b168d315（不是各 tee 日志文件的 hash）。runner SHA256 f7263f70675289ad05e7fa2b7ab75ba869d8869f5f49a8a37744de0c66b2471e；冻结 Adapter SHA256 77f5edea27d39a9bcafc7117e91151ae87d165179600e82e9c4a081bdfcd440b；原版 HY2 SHA256 eb4d9a6a29a04a6c6324d7e557db37f8b59a1d634df8afedf7e2ce4e2d8e587c。语法及产物校验 PASS。

| 用例 | HY2 idle | session 存续约 | HELLO/ACK | A TX/RX frames | B TX/RX frames | runner exit |
|---|---|---:|---|---|---|---|
| L01 | 60s | 1.302s | 1/1 | 2/1 | 1/2 | 1 |
| L02.01 | 60s | 1.320s | 1/1 | 1/1 | 1/1 | 1 |
| L02.02 | 12s | 1.053s | 1/1 | 1/1 | 1/1 | 1 |

三个用例 X01/X02、DATA_ENABLED、初始 TAP ifindex [4,3]、监控器 HELLO/ACK 观测成功。每组仅一对 HY2 连接事件、一项 UDP request/sessionID 1、一项 UDP forwarding connect；清理阶段各一项 disconnect/UDP closed。均报告 QUIC reconnected unexpectedly。未执行基线 RAW、75s idle 或 SIGSTOP 注入；正式 L01/L02.01/L02.02 判为未执行，不能据此否定被测 Adapter。三个 monitor、六个 Adapter、六个 HY2 退出 0；12 namespace 和三次 guest delivery cleanup PASS。Adapter invalid/unready_drop/peer_changes 全 0。初始 54 B 普通帧仍存在，禁用 IPv6 不等于无背景流量；未识别协议，保留原 DATA=0 判据。

## 归因与回放

固定 HY2 源码 app/cmd/root.go (c2b181e0b0e72b077e4b0b7297735af14d1f9929) 确认 zap OutputPaths/ErrorOutputPaths 为 stderr。start() 分别记录 stdout 与 stderr，ready() 检查两个流，旧 rows() 只查 stdout；因而未获得 HY2 事件时错误归为重连。修订 rows() 读取两流中的完整 JSON 行，不改变单连接/单会话要求；same_quic() 明确区分未取得事件、额外事件与断开。回放用户日志：按用例提取 HY2 JSON，依据固定源码重建 stderr 布局，截去主动清理阶段；三组初始连接及 session 断言通过。附加负向：缺失、额外连接、断开仍被拒绝；并发写入的末尾未完成 JSON 行忽略。该回放为本地解析验证，不是目标容器运行。无需修改被测 Adapter 或 HY2，等待 R02 实机执行。