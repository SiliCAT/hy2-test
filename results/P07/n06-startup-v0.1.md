# N06.S 原生生命周期回归收尾

2026-12-15；N06.S CLOSED。执行 6f3d83e796d1f7c2ad7935d733aa421066af19c6，runner 19694B blob 8a2e6ae11bbfdae2bf886723242da6d070d12f97 SHA256 3dd02fd21e564a1e704e10e9416dbef5e90d6753d450c9967b24aacb35d6fd25，下载/hash/bash -n PASS。用户控制台附件 83698B SHA256 d5b66998c57aecc9266f625b35cde9db6af06bad1d3a640e249201f331edb65d。双端官方 HY2 v2.14.0、同一42656B原生候选 SHA256 69c549119dd7ea9f4e9383ca05abae4e53ddabeff8566d33a8a10b7ba5c6a97f，临时 client YAML 同号19002；原配置、网络身份保留。所有12代Adapter均实际exe匹配、UID989、CapPrm/Eff/Amb0，TAP ifindex3。

| 场景 | Client bind | Server peer | C→S 帧/字节 | S→C 帧/字节 | hello/ack C,S | unready C/S | RTT avg C/S ms |
|---|---:|---|---|---|---|---|---|
| client-first |56274|35274|21/16242|21/16242|4/2,2/2|7/7|1.030/.928|
| server-first |47657|39607|28/16740|21/16242|2/2,2/2|0/7|.979/.737|
| client-timeout gen2 |59530|34038|28/16740|21/16242|2/2,2/2|0/7|.849/.877|
| server-timeout gen2 |44080|40143|28/16740|21/16242|2/2,2/2|0/7|.929/1.008|
| peer-change |52287|53676→33652|28/16740|22/16296|3/3,3/3|0/6|.884/.803|

所有方向tx/rx帧数及字节数闭合，共239帧164466B（每方向仅计一次），12代invalid0。五组各双向RAW1514完整比较、ARP、DF1500 ping 3/3各方向（30/30）、TCP/UDP双向1200B。两种先启动12s active/not-ready。两种第一代超时均Result=exit-code ExecMainCode1 ExecMainStatus1，control timeout、SUMMARY、tx/rx0、ack0、invalid0、unready7，Client hello3/Server hello0；原Persistent TAP保留，显式第二代恢复，无HY2重启。未测精确退出时间。S05仅重启HY2 Client，脚本检查两侧Adapter PID不变，Server PEER_CHANGED 53676→33652、peer_changes1，Client bind52287保持，业务恢复。HY2日志另有旧QUIC断开时 api.hy2.io:443 TCP WARN Application error 0x100(remote)，新连接正常；类似R02历史观察，未追踪来源，不归因为Adapter故障。五组最终正常停止、清理、配置及设备身份一致，PASS N06.S ALL FIVE SCENARIOS / RC=0。

限制：HY2先启动；未测本地HY2未监听、自动服务重启、长时中断、实际性能。短时重启后的功能恢复不等于无损切换。N06.M/D、额外边界、N07仍待完成。
