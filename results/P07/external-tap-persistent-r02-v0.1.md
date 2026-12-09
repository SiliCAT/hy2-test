# L02.03 R02 Persistent TAP 最终验收 v0.1

2026-12-09；harness 4ea6c87c8000a629c7969c6002b101045b6cfd99；runner SHA256 4f30d0f951080bb453a9d79af8208a9ce26a4bc862680fb0c6150b0074c2d335；冻结 Adapter SHA256 77f5edea27d39a9bcafc7117e91151ae87d165179600e82e9c4a081bdfcd440b；原 HY2 SHA256 eb4d9a6a29a04a6c6324d7e557db37f8b59a1d634df8afedf7e2ce4e2d8e587c。用户控制台文本副本77194 B，SHA256 83685863b0632490f84ce22472a5e30bee215484642c640e08575d809b250261（含重复 grep 输出，非 tee 文件 hash）。语法、ZIP/二进制/Adapter 校验PASS。

T01–T10 全PASS，系统显式删除PASS，四namespace/guest清理PASS，runner/delivery exit0。原Python Adapter无修改。

| 阶段 | A carrier/operstate/bridge port | B carrier/operstate/bridge port |
|---|---|---|
| before-first-attach | NO-CARRIER/DOWN/disabled | 同A |
| first-attach | LOWER_UP/UP/forwarding | 同A |
| after-normal-exit | NO-CARRIER/DOWN/disabled | 同A |
| g2-attached | LOWER_UP/UP/forwarding | 同A |
| B-timeout-A-paused | LOWER_UP/UP/forwarding | NO-CARRIER/DOWN/disabled |
| after-both-timeout | NO-CARRIER/DOWN/disabled | 同A |
| g3-attached | LOWER_UP/UP/forwarding | 同A |
| after-timeout-recovery | LOWER_UP/UP/forwarding | 同A |
| before-explicit-delete | NO-CARRIER/DOWN/disabled | 同A |

18份原始快照（不重复grep）：A tap ifindex4 MAC22:fa:ca:ab:af:a5 br0 ifindex5 brp7；B tap ifindex3 MAC36:26:7b:7e:45:f0 br0 ifindex4 brp6。两侧bridge MAC同本侧TAP，MTU1500、master br0、管理UP、persist=true、pi/vnet_hdr/multi_queue=false始终不变。STP关闭的本实验中，内核随fd接入/脱离自动调整carrier和bridge端口状态。A SIGSTOP仍持fd、LOWER_UP但不转发；本地carrier不等同于端到端连通。设备存续、本地接入、HELLO/ACK、数据面需分别判断。

| 代 | A/B PID | exit | 各端TX/RX帧数 | 各端TX/RX字节 |
|---|---|---|---|---|
| G1 | 2230/2229 | 0/0 | 2/2 | 1568/1568 |
| G2 | 2268/2267 | 1/1 | 7/7 | 7654/7654 |
| G3 | 2294/2293 | 0/0 | 6/6 | 7612/7612 |

G2仅暂停A，B于暂停后21.554283878s自然timeout，A至少31s后恢复并timeout；均明确RuntimeError: control timeout。每代HELLO/ACK各1，peer_changes/invalid/unready_drop=0。三代B READY均127.0.0.1:52514；同一QUIC、SessionID1。server UDP request至主动关闭53.535114s。G2→G3 HELLO间隔40.068444s，最后普通DATA至G3 HELLO间隔34.353381s，未达到60s HY2 idle。两次重启均为harness显式启动，不是自动恢复。每代双向RAW 1514 B exact PASS，G2/G3双向DF 1472B ping共8/8。观察器30帧33668B：6 RAW 9084B、16 ICMP 24224B、6 ARP 252B、2 IGMP 108B；每方向15帧16834B，与summary一致；另3对控制报文48B。清理时EOF不作运行期错误。

结论：冻结程序可以直接接入外部 Persistent TAP，正常/控制超时退出后设备及拓扑保留，重新接入可恢复L2且不必重建现有HY2 Session。无fd/暂停时不承诺无损，不宣称任意网络、自动重启、非root或attach-only已验证。Persistent TAP不是跨宿主重启持久配置。