# R01 官方 HY2 替换实测收尾 v0.1

2026-12-15；R01 CLOSED。R01.00 历史 L04.02.03 自编译双端 PASS；新增 .01 官方/自编译、.02 自编译/官方、.03 官方/官方全部 PASS / RC0。执行 commit b9fefcbcffe77bbe8715f486c92643e39c2c126f，两端原二进制保留；新增 hysteria-official-v2.14.0 并列安装，SHA256 与官方 release API digest 一致。首次 curl 15s 超时，自动重试后成功；无实验传输失败。

官方 v2.14.0，25149602B，SHA256 fc25edff9948708cb00a4ff01f3bccde677660aca050133bb1ad46c6860362d2，BuildDate 2026-11-15T01:05:56Z，Go1.26.11；自编译 v2.14.0，25170082B，SHA256 eb4d9a6a29a04a6c6324d7e557db37f8b59a1d634df8afedf7e2ce4e2d8e587c，BuildDate 2026-12-09T07:12:20Z，Go1.26.12。两者 version 输出 commit c2b181e0b0e72b077e4b0b7297735af14d1f9929、quic-go v0.65.1-0.20261109005002-2895f039137a 相同。原Adapter SHA256 3e39cb888249cb78ccdfc0ebd5e38c407339c1bc1b9ccc97ddfdb4e62a65bbe2。

| case | C→S frames/bytes | S→C frames/bytes | unready_drop C/S | RTT avg C/S ms |
|---|---|---|---|---|
| .01 | 28/16740 | 26/16596 | 0/2 | 1.023/0.966 |
| .02 | 28/16740 | 25/16526 | 0/3 | 1.173/1.070 |
| .03 | 28/16740 | 25/16542 | 0/3 | 0.958/0.930 |

各组合：非root零capability、READY、双向1514B RAW完整字节、ARP、双向DF1500各3/3、TCP/UDP双向1200B echo、进程清理及设备身份均通过。发送/对端接收计数各方向闭合；总160帧99884B，不等于逐帧内容验收；hello/ack 各2、invalid=0、peer_changes=0，启动未ready丢弃不属于HY2丢包。RTT仅功能观测。实际同宿主双独立容器、Underlay1350、Overlay1500。

证据：上传控制台副本49903B SHA256 84caa860d32f95a3df71611d33b73109d62e77a52e4252cffe782b858f277004；matrix脚本 SHA256 dba9b6ed99c6c91e6db0709c4ba9d8764d19380946a5b52ddb8a0f91410a4afb；acceptance脚本 SHA256 52be12e03df94970b97743b70af522c0265a17dba0906a7d23e59fcef3ae7185。公开仅摘要，不提交实际地址、完整日志或私钥。

结论：同版本官方产物可替代自编译产物用于已测功能；部署不要求自行编译HY2。R02/R03优先官方v2.14.0。保留自编译研究工具和历史基线。跨版本、OpenWrt/ARM、自动故障恢复、性能未验收。无源代码或配置变更。
