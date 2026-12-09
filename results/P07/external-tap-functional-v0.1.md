# P07-X 第二轮真实二层 TAP 验收 v0.1

日期 2026-12-09；harness d4c26730d8cd5c6ff315112654db174fa4f39f5d。依据用户完整控制台日志。Adapter SHA256 77f5edea27d39a9bcafc7117e91151ae87d165179600e82e9c4a081bdfcd440b；runner SHA256 c050e988af76ee8e2c094afdce7138449bf848e65f5940931ddcf0eee79a3daa；原版 HY2 amd64 SHA256 eb4d9a6a29a04a6c6324d7e557db37f8b59a1d634df8afedf7e2ce4e2d8e587c。语法、ZIP、二进制与 Adapter hash PASS。

| 项目 | 结果 |
|---|---|
| X01 HELLO/ACK | PASS |
| X02 四 namespace 拓扑、TAP UP/LOWER_UP、DATA_ENABLED | PASS |
| X03/X04 两方向 1514 B 真实广播帧 exact | PASS |
| X05 双向 DF 1472 B ICMP payload，远端 MAC 正确 | 各 2/2，PASS |
| X06 TCP 1024 B + 1028 B reply 内容 | PASS |
| X07 UDP 1024 B + 1028 B reply 内容 | PASS |
| X08 非持久 TAP、进程退出 | PASS |
| 4 namespace、guest delivery cleanup、两个 exit 0 | PASS |

A TX 32 frames / 11756 B、RX 31 / 11690 B；B TX 31 / 11690 B、RX 32 / 11756 B。双方 hello=ack=1，peer_changes=invalid=unready_drop=0。累计 63 frames / 23446 B 计数匹配，包含内核背景帧，不证明所有帧逐字节相同。原始广播帧由远端 AF_PACKET 单独逐字节校验。Host A/B 的 ARP 记录分别指向 02:00:00:00:01:02 / :01，状态 REACHABLE / DELAY；underlay 10.200.0.0/24，overlay 10.201.0.0/24，独立桥接且无默认路由。TAP operstate UNKNOWN 但 UP/LOWER_UP。IPv6 link-local tentative 不等于 IPv6 验收。

首轮 EIO 未再出现。HY2 UDP SessionID 1 从 request 到 close 约 3.55s，关闭后的 EOF 属于主动停止时序。只执行首次控制交换，未到 10s heartbeat；未验证跨 60s idle、失效/恢复或独立实例部署。P07-X 功能原型 PASS，证明未修改 HY2 的真实二层 TAP 路线成立；不代表 P07 最终交付或生产准入。冻结 Adapter 及原 X runner，继续 L01/L02 专项。