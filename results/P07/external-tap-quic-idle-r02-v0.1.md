# L03.02.04 R01 Server Idle Timeout 对照：最终实测 v0.1

2026-12-09；执行版本 `136100f535c4dd26fd03962580bd99908ef9885f`；runner SHA256 `ed70f5789a6648f7869dec6d24d296f18bd8b0efa572f01d5815e64cfec6f3a2`；Adapter SHA256 `77f5edea27d39a9bcafc7117e91151ae87d165179600e82e9c4a081bdfcd440b`；HY2 SHA256 `eb4d9a6a29a04a6c6324d7e557db37f8b59a1d634df8afedf7e2ce4e2d8e587c`。用户控制台文本副本 `粘贴的文本 (1)(20261209-113028).txt` 34636 B，SHA256 `5858ef957d994f17646f0c973df49b7c5cf7647926ac8ac7904e75580d039a70`（本次从附件字节独立核验，包含重复 grep，不是 tee 原始日志的 hash）。

## 判定

**PASS**。Python/Bash 语法、ZIP/二进制/Adapter 校验通过。相对原默认基线仅 Server quic.maxIdleTimeout=20s；初始及重启 Server 使用同一配置。Client 默认、ChromeParrot 开启；Client keepalive 配置10s、Adapter10/30s、UDP idle60s。协商20s为固定源码推导，非直接抓取握手。基线双向1514 B RAW exact PASS；Server 重启后两 Adapter 自然 control timeout exit1；原 Client 运行期 EOF；3s无请求/无新连接；8份TAP快照保留身份；显式删除完成；四namespace及guest cleanup PASS；runner/delivery exit0。按设计不重启 Adapter，不执行恢复后的RAW/Ping。

## 原始时间证据

| 事件 | 原始值或相对故障 anchor |
|---|---|
| 最后基线 ACK mono | 22732.765125617 |
| 故障 anchor mono | 22732.807288320 |
| 故障 anchor wall (ms) | 1796815764573.7007 |
| Server PID / Client PID | 3436→3525 / 3445 保持 |
| 新 Server ready 观测 | +0.024444354s |
| HELLO #1 mono | 22742.778190110 (+9.970901790s) |
| HELLO #2 mono | 22752.791321289 (+19.984032969s) |
| 后续 ACK | 0 |
| Adapter A/B PID | 3493 / 3492 |
| A timeout 轮询观测 | +30.013070843s |
| B timeout 轮询观测 | +30.013251522s |
| Client EOF wall (ms) | 1796815794545.5305 |
| Client EOF wall delta | 29.971829833984376s |
| Client EOF 轮询观测 | +30.013368532s |
| 被动无请求窗口 | 3.000826397s |

旧 Server 日志显示 transport closed 及 UDP closed SessionID1；原 QUIC 源53471，B peer33792。Client 仅 count1、仅原 UDP forwarding connect，运行期 EOF 后仍活着，后续才由 harness 清理。新 Server 无 client connected/UDP request。两 Adapter 退出与 EOF 在同一轮轮询附近被观察，不凭微秒级轮询顺序断言实际先后。

## 四组对照

| 用例 | Client配置 | Server配置 | 协商idle（源码推导） | EOF wall delta(s) |
|---|---|---|---|---:|
| L03.02.01 | 默认30s | 默认30s | 30s | 39.9865200 |
| L03.02.02 | 默认30s | 默认30s | 30s | 39.9841169 |
| L03.02.03 | 20s | 默认30s | 30s | 39.97406884765625 |
| L03.02.04 | 默认30s | 20s | 20s | 29.971829833984376 |

相对前三次分别提前10.014690166 / 10.012287066 / 10.002239014s；平均提前约10.009739s。最后一轮 EOF wall delta 减去第一条故障后 HELLO mono 相对值为20.000928044s（跨时钟相对量的近似比较，不等于内部QUIC Timer追踪）。结果支持固定源码的首次后续ack-eliciting发送刷新计时、随后不能持续重置的解释；不宣称直接观测到该HELLO对应QUIC包或精确计时起点。未验证Stateless Reset原因、PTO数值或任意故障下固定10+idle公式。源码链接见 [L03.02.03及依赖审核](external-tap-quic-idle-r01-v0.1.md)。

## 数据面及设备快照

A tx1/1514B rx2/1568B，B tx2/1568B rx1/1514B；A hello4/ack2，B hello2/ack2；peer_changes/invalid/unready_drop均0。观察器三普通帧3082B（2 RAW1514B + 1 IPv4 protocol2 IGMP54B），与收发对应；另4 HELLO与2 ACK共48B控制载荷。基线RAW逐字节通过，不据此主张无损或故障恢复已在本例执行。

| 设备字段 | A | B |
|---|---|---|
| TAP ifindex | 4 | 3 |
| TAP MAC | 8a:6c:fe:61:e9:bc | 4a:06:a3:75:88:23 |
| Bridge ifindex | 5 | 4 |
| Bridge MAC | 52:46:05:2c:ba:6c | 4a:06:a3:75:88:23 |
| brp ifindex | 7 | 6 |

本次从附件解析8份快照，每端4份；上述身份、MTU1500、master br0、ports、TUN info_data全部保持。创建时NO-CARRIER/DOWN/disabled，首次接入LOWER_UP/UP/forwarding，退出后及显式删除前NO-CARRIER/DOWN/disabled；persist=true、pi/vnet_hdr/multi_queue=false。全部namespace与guest清理成功。

**阶段判定：L03的原理研究与功能恢复路径达到当前项目目标，结束扩展。** 20s是实验变量，不是新的部署推荐默认值；后续L04恢复原默认参数，保持原Adapter作为对照。
