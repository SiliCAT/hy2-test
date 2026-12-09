# L03.02.03 R01 Client Idle Timeout 对照实测 v0.1

2026-12-09；harness 1d0bbf571eab41de05cac576f17b83fbc83af462；runner SHA256 eba235ae1f337db25679f501781f9e59af9a69c3281a06ec2639fa85c3f65893；Adapter SHA256 77f5edea27d39a9bcafc7117e91151ae87d165179600e82e9c4a081bdfcd440b；HY2 SHA256 eb4d9a6a29a04a6c6324d7e557db37f8b59a1d634df8afedf7e2ce4e2d8e587c。用户控制台文本副本34430 B，SHA256 da4ee456d909222873fdd3f25451ca4c141b435a16e2845c20e76a7875aeb9ea（含重复grep，非tee原文件）。语法、冻结产物校验PASS。

## 实测结果

L03.02.03 功能观测 PASS，runner/delivery exit0，四namespace和guest cleanup PASS。仅Client配置maxIdleTimeout20s，Server默认30s、Client keepalive10s、Adapter10/30s、UDP idle60s。基线双向1514 B RAW exact PASS；原Server PID3287→3376，Client3297保持，Adapter A/B 3345/3344。基线ACK mono22079.907570203；故障anchor mono22079.947576517/wall1796815111713.989ms；Server ready观测+0.024339844s；后续HELLO+9.972994932/+19.986001831s，无ACK。A/B自然timeout exit1，观测+30.067823519/+30.068027812s。运行期EOF wall1796815151688.0579ms，wall delta39.97406884765625s，runner观测+40.018123989s；3.000699502s被动窗口无新UDP请求、无新QUIC连接。原QUIC源36105，B peer58771，SessionID1；新Server无连接和UDP request。每端tx/rx2帧1568B，A hello4/ack2、B hello2/ack2，peer_changes/invalid/unready_drop=0；观测4普通帧3136B（2 RAW1514 B、2 IGMP54 B），控制HELLO4/ACK2。8份原始TAP快照保持身份及TUN属性，A ifindex4、MAC d6:38:d0:f9:7e:e3、bridge ifindex5、MAC ba:f5:7b:a3:35:a4、brp7；B ifindex3、MAC 76:a0:3b:63:34:fa、bridge ifindex4、MAC 6a:b7:d1:2a:d3:ae、brp6；接入LOWER_UP/forwarding，退出NO-CARRIER/disabled，显式删除完成。本例不重启Adapter，不验收恢复后的RAW/Ping。

| 用例 | Client配置 | Server配置 | EOF wall delta(s) |
|---|---|---|---:|
| L03.02.01 | 默认30s | 默认30s | 39.9865200 |
| L03.02.02 | 默认30s | 默认30s | 39.9841169 |
| L03.02.03 | 20s | 默认30s | 39.97406884765625 |

仅提前12.451/10.048ms，未出现预测的约10s提前。功能PASS不等于成功改变有效idle值；原预测保留为历史假设。

## 固定依赖源码复核

HY2 v2.14.0 c2b181e0b0e72b077e4b0b7297735af14d1f9929 core/go.mod 固定 github.com/apernet/quic-go v0.65.1-0.20261109005002-2895f039137a。上游迁至 HyNetworks/quic-go，固定完整提交2895f039137a405a34cffbcb27510ad31717d89a。源码路径：

- [HY2 core/client/client.go L83–103](https://github.com/HyNetworks/hysteria/blob/c2b181e0b0e72b077e4b0b7297735af14d1f9929/core/client/client.go#L83-L103)：传入MaxIdleTimeout；ChromeParrot = !DisableChromeParrot，默认启用。
- [quic-go config.go L116–138](https://github.com/HyNetworks/quic-go/blob/2895f039137a405a34cffbcb27510ad31717d89a/config.go#L116-L138)：ChromeParrot覆盖idleTimeout为chromeMaxIdleTimeout，写入最终Config。
- [chrome_parrot.go L12–26](https://github.com/HyNetworks/quic-go/blob/2895f039137a405a34cffbcb27510ad31717d89a/chrome_parrot.go#L12-L26)：该常量30s。
- [connection.go L2540–2548](https://github.com/HyNetworks/quic-go/blob/2895f039137a405a34cffbcb27510ad31717d89a/connection.go#L2540-L2548)：idle取local/peer较小非零值，keepAliveInterval=min(config.KeepAlivePeriod,idle/2)。
- [connection.go L887–901](https://github.com/HyNetworks/quic-go/blob/2895f039137a405a34cffbcb27510ad31717d89a/connection.go#L887-L901)、[L947–953](https://github.com/HyNetworks/quic-go/blob/2895f039137a405a34cffbcb27510ad31717d89a/connection.go#L947-L953)：deadline=max(lastPacketReceivedTime,firstAckElicitingPacketAfterIdleSentTime)+max(idleTimeout,3*PTO)；keepalive实际间隔另受1.5*PTO下限。
- [connection.go L1853–1858](https://github.com/HyNetworks/quic-go/blob/2895f039137a405a34cffbcb27510ad31717d89a/connection.go#L1853-L1858)、[L2883–2885](https://github.com/HyNetworks/quic-go/blob/2895f039137a405a34cffbcb27510ad31717d89a/connection.go#L2883-L2885)：收到报文更新last及清除first-send，首次ack-eliciting发送设置first-send。

结论：Client配置20s被默认ChromeParrot固定为30s，源码推导有效协商仍30s，实测吻合。此前只检查HY2配置层未检查依赖最终配置，属于实验变量选取缺陷。未捕获握手参数或QUIC timer事件，不能将源码推导称为运行时直接测量。下一L03.02.04恢复Client默认，保持ChromeParrot，单独将Server maxIdleTimeout设20s（相对L03.02.01原基线仅一个配置变化）。预计协商20s、EOF约30s，实际PING时刻/PTO/计时器与reset token仍待证据；不设置速度门槛、不改Adapter及二进制。