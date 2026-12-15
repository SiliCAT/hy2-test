# N07.04.02 SandPlug ARMv5 TAP / 控制协议准入

2026-12-15，用户在SandPlug执行commit 96e826764efc7c6f14d5b4e2fbd4bf7c2318117a 的p07-n07-target-control-run.sh（2309B）及p07-n07-target-control.py（7174B）；bash -n通过，冻结候选输入及root临时副本SHA256均OK。证据为用户粘贴控制台日志，未收到独立日志文件，不记录日志hash。N07.04.02 ARMv5 CLOSED；数据面及资源专项待验。

设备承接[N07.04.01](n07-target-armv5-preflight-v0.1.md)：Feroceon 88FR131 ARMv5TE、Debian13.7、Linux7.1.9-kirkwood-tld-1、无swap。37960B SHA256 677d6cb42006fc1fd5e70c6ca673fd31cc67897b17fbfaa7860492171200d7cc，C blob a7da7f6eb34e27a6e6c4a6dfacb4a97953d16aa5 不变。

| 项目 | Client | Server |
|---|---|---|
| PID |4259|4264|
| UID/GID |1000033/1000033|1000033/1000033|
| 实际exe / CapPrm/Eff/Amb |PASS / 0|PASS / 0|
| bind |127.0.0.1:60543|127.0.0.1:19002|
| peer |127.0.0.1:19002|127.0.0.1:40115|
| READY/DATA_ENABLED |PASS|PASS|
| hello/ack |2/2|2/2|
| 观察间隔 |9.764s（Client自身HELLO）|10.002s（测试器主动HELLO）|
| tx/rx帧及字节 |全0|全0|
| invalid/peer_changes/unready_drop |0/0/0|0/0/0|
| 信号/退出 |SIGTERM/0|SIGINT/0|
| VmSize |180KiB|180KiB|
| VmRSS |52KiB|52KiB|
| RssAnon/RssFile |12/0KiB|12/0KiB|
| VmSwap/Threads |0/1|0/1|

实验netns4026532070，与parent4026531833隔离；Persistent n0704-tap ifindex2 MAC fa:a5:1f:7f:44:8b MTU1500，owner silicat，pi/vnet_hdr/multi_queue false，单TX queue。两代正常接入/LOWER_UP、退出后idle且身份保持，最终删除，netns内只剩lo；父netns及端口sysctl unchanged，临时候选清理PASS。实验前/后MemAvailable19608/20432KiB，MemTotal109964KiB，Swap0；不是峰值或精确资源成本。/proc/status RSS一次采样，52与12+0不闭合（其他RSS分类未记录或统计误差待核实）；不宣称差额具体类别，不以单次RSS推算内核buffer和系统整体成本。控制面无业务帧，N07.04.03继续双向真实帧/边界/超时，N07.04.04独立资源采样。真实CPU运行进一步佐证musl兼容机制，但未动态跟踪原子操作分支。原业务/LP64产物与生产部署不改。
