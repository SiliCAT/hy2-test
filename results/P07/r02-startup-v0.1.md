# R02 独立启动与状态行为收尾 v0.1

2026-12-15；R02 CLOSED。执行 commit 432b79f36bda798d8a83f9e85258af7434c9f09d；脚本16198 B、Git blob b45fafeee74f2cec27c97e2fcc9c541f3df38c4c、SHA256 dc3a0a5ff16cb85c4264b5fdfcb3e9d0ca265096f5d5af5c617f05eabee7b86a，下载与 bash -n PASS。控制台附件81376B，SHA256 32024e040672f6400a6f2803dd3bc59d1ae3e48f430255b09bb00640755def9b；不公开完整日志/地址。

官方双端HY2 v2.14.0；冻结 Python Adapter SHA256 3e39cb888249cb78ccdfc0ebd5e38c407339c1bc1b9ccc97ddfdb4e62a65bbe2；原配置、TLS、Underlay1350、Overlay1500保留。两端HY2预先ready，临时unit Restart=no。五场景 PASS / RC0，覆盖六编号。

| 场景 | C→S 帧/字节 | S→C 帧/字节 | unready_drop C/S | HELLO/ACK C;S | RTT avg C/S ms |
|---|---|---|---|---|---|
| client-first | 21/16242 | 21/16242 | 7/7 | 4/2;2/2 | .959/.944 |
| server-first | 28/16740 | 21/16242 | 0/7 | 2/2;2/2 | 1.021/1.189 |
| client-timeout (gen2) | 28/16740 | 22/16332 | 0/6 | 2/2;2/2 | 1.107/.970 |
| server-timeout (gen2) | 28/16740 | 23/16366 | 0/5 | 2/2;2/2 | .999/.975 |
| peer-change | 28/16740 | 23/16402 | 0/5 | 3/3;3/3 | 1.068/1.046 |

每场景双向RAW1514B完整逐字节比较、ARP、DF1500各3/3、TCP/UDP双向1200B、零capability、清理与设备身份均PASS；各方向帧/字节计数闭合，invalid=0。五个成功数据面合计243帧164786B；非全部帧逐字节验收。两个首端等待12s时均active但未ready，启动对端后无需协调文件。client-timeout第一代 hello3/ack0，server-timeout第一代 hello0/ack0；各unready_drop7、数据收发0、RuntimeError control timeout/Result exit-code/ExecMainStatus1；Persistent TAP保留，显式启动新一代完整恢复，未测精确30s耗时，非自动重启。

peer-change: 仅重启HY2 Client，双Adapter PID保持；Server PEER_CHANGED 39619→41989、peer_changes1，随后完整功能回归。HY2 Server原进程保留；旧连接disconnected、新连接connected；不直接观测SessionID。日志同时出现旧连接对api.hy2.io:443的TCP error Application error 0x100(remote)，未阻碍二层回归；外部请求来源尚未追踪，不认定为Adapter错误，也不宣称实验完全无外部流量。

结论：现有控制协议满足已测独立启动、超时退出、重新接入、动态peer更新；无需扩展控制协议。保留unready_drop，不添加缓存。HY2自身未就绪、任意延迟、systemd/procd自动恢复仍待L04.03–05；R03.I/M为下一步。原程序不变。