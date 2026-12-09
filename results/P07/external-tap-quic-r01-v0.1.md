# L03 R01 QUIC 生命周期实测 v0.1

2026-12-09，harness a79a2fc1532ed7336d8e62050762128c2a21a3ee；runner SHA256 2bf0490f06e2e47adb348d91808e5885de411d9d2521b2fc69ca02fac22d1a7b；Adapter SHA256 77f5edea27d39a9bcafc7117e91151ae87d165179600e82e9c4a081bdfcd440b；原 HY2 SHA256 eb4d9a6a29a04a6c6324d7e557db37f8b59a1d634df8afedf7e2ce4e2d8e587c。用户提交控制台文本137284 B，SHA256 529d958d4247874618bf5cef6decfcac114e4988594f20fec015a692f7feda50（含重复grep，不是各tee文件hash）。语法及四次冻结产物校验PASS。默认UDP idle60s，Adapter 10/30s。

| 用例 | 结果 | 主要证据 |
|---|---|---|
| L03.01.01 | PASS | 12.045380735s含操作开销，A qdisc drop14/B0；ACK间隔20.026784575s；恢复后7.947542251s新ACK；A/B PID2417/2416、peer47144、QUIC源49643、SessionID1均不变 |
| L03.01.02 | PASS | 40.044714070s含操作开销，A drop25/B0；原Adapter 2578/2577 timeout exit1；HY2 PID2520/2529保持；新Adapter2626/2625；QUIC源44677→51541，B peer42114→38954，新连接内SessionID仍1 |
| L03.02 | FAIL | Server2689→2779，Client2698、Adapter2747/2746保持；新Server无connect/request；两次HELLO无ACK；25s等待到期，未执行恢复RAW/Ping |
| L03.03 | PASS | Client2831→2910，Server2821、Adapter2879/2878保持；QUIC源46964→50861，B peer36095→40908，ACK间隔10.013764365s |

全部4组初始TAP/Bridge与双向RAW PASS，成功3组恢复RAW exact及双向DF ping各4/4，原Persistent TAP身份保留，显式删除。16 namespace、4 guest cleanup PASS。runner/delivery分别0/0、0/0、1/1、0/0。L03.02 Adapter及HY2均在harness清理时exit0，不能解释为自然控制超时。成功用例的B发送数比A接收数多1，含停机附近背景帧；不作无损或丢失位置结论。

## L03.01.02 关键时间证据

故障基线ACK mono20206.043086567；loss begin20206.088686802；恢复20246.121404505；新HELLO20246.183459708（第一次）、20256.196490679（第二次）；新ACK20256.201999220。原Server断开日志1796813267835.0095ms，error timeout: no recent network activity；原Client UDP forwarding EOF1796813277823.2827ms（晚9.9882732s）；第一次新请求1796813277949.8677ms接connection closed；第二次1796813287962.9514ms，随后connected count2 (1796813287967.624ms)及新UDP request。确认按需重连而非后台自动重连，Adapter由harness显式重启。Client EOF不是精确QUIC关闭时间。

## L03.02 未解问题

旧Server shutdown1796813307179.5027ms，新server up1796813307187.346ms，差7.8433ms。基线ACK mono20275.385456341，后续HELLO20285.398485604、20295.411598420无ACK。原Client无运行期EOF/新UDP forwarding connect/connected count2；仅在harness主动SIGTERM清理时日志EOF，不能用作旧连接失效证据。原始25s验收FAIL保留，不宣称永久不能恢复。固定HY2 core/client与server默认QUIC maxIdle30s，client keepalive10s；Server默认随机StatelessResetKey，重启后可能不能发出旧连接有效reset token（源码支持假设，未抓包/验证）。待区分底层失效检测、UDP Session manager关闭及后续请求触发的两步重连。