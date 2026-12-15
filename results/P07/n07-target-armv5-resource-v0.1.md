# N07.04.04 SandPlug ARMv5 运行资源基线

2026-12-15；执行commit fbba4c6c9b36ae9422f44973a00a06d8ba984274，runner blob fad43305cfaaaa15814062899c65e96c518a0fa2，harness blob b2065a4981ef1f920892c22198923b610415f15f。用户上传完整控制台日志154行、17007B，SHA256 2e96274ad47bde939573b231e9d2add99999a596c5496903508ca8efa31dd2d4（独立读取附件计算，记录的是附件内容身份，不宣称等于未提供的原始磁盘日志）。N07.04.04 ARMv5 CLOSED。原C blob a7da7f6eb34e27a6e6c4a6dfacb4a97953d16aa5；冻结37960B ELF SHA256 677d6cb42006fc1fd5e70c6ca673fd31cc67897b17fbfaa7860492171200d7cc，输入及临时副本均校验OK，实际exe/非root/零caps PASS。

## 环境及负载

承接SandPlug ARMv5TE Feroceon 88FR131、Linux7.1.9-kirkwood-tld-1、Debian13.7、MemTotal109964KiB、Swap0。CLK_TCK=100、page_size=4096。逐角色独立netns（编号4026532070被复用；父4026531833），仅lo/Persistent TAP n0704-res ifindex2 MTU1500，不使用HY2、Bridge或外部网络。Client PID4620 bind39933 peer19002；Server PID4667 bind19002 peer50691。每角色一个Python harness和一个Adapter；未READY约5s、READY空闲约10s、固定1514B双向1000对帧，名义50对/s，不追赶突发，逐帧比对。此为低速闭环负载，不是吞吐极限或拥塞测试。

## 资源实测

Client、Server各10个MEMORY采样（unready 2、ready 3、forwarding 5），所有20点数值完全一致。

| 指标 | 每角色全部采样 |
|---|---:|
| VmSize |180KiB|
| VmRSS / VmHWM |52 / 52KiB|
| RssAnon / RssFile / RssShmem |12 / 0 / 40KiB|
| smaps_rollup Rss / Pss |52 / 48KiB|
| Pss_Anon / Pss_File / Pss_Shmem |12 / 0 / 36KiB|
| Private_Clean / Private_Dirty |0 / 44KiB|
| Shared_Clean / Shared_Dirty |0 / 8KiB|
| Anonymous / Swap |12 / 0KiB|
| VmSwap / Threads |0 / 1|

RSS分类12+0+40=52；Private/Shared分类44+8=52；PSS分类12+0+36=48。RSS 13个4KiB页，匿名3页。此前N07.04.02的RSS分类差额现在闭合（RssShmem40KiB）。临时ELF位于/tmp，与tmpfs文件映射可能一致，但未实测挂载类型或逐映射smaps，不能归因其确切来源。两个阶段之间未观察到RSS、PSS或VmHWM增长，非长期内存泄漏证明；进程内存不涵盖全部内核TAP/socket/slab、页表、外部进程成本。

| Role | Phase | wall s | Adapter user/sys ticks | Adapter CPU % | Harness user/sys ticks | Harness CPU % |
|---|---|---:|---:|---:|---:|---:|
| C | unready |5.0778|0/0|0.000|1/0|0.197|
| C | ready |10.0236|0/1|0.100|1/0|0.100|
| C | forwarding |20.3667|0/32|1.571|114/49|8.003|
| S | unready |5.0088|0/0|0.000|0/0|0.000|
| S | ready |10.0260|0/0|0.000|1/0|0.100|
| S | forwarding |20.3656|0/32|1.571|113/50|8.004|

CPU来自/proc/PID/stat差分，单核等价，不是整机占用；零user ticks不等于无用户态代码，短窗口及10ms计数粒度有限。每角色forwarding进程CPU 0.32s/2000业务帧，平均约160us/frame（包含同期控制等成本）；不外推最大吞吐。Harness统计不含其所有短命子进程及系统外部处理。未做重复统计/置信区间。

## 数据面及环境闭合

| Role | 实测对/s | 单向Mbit/s | tx/rx帧 | tx/rx字节 | hello/ack |
|---|---:|---:|---:|---:|---:|
| C |49.100|0.594696|1000/1000|1514000/1514000|4/4|
| S |49.102|0.594728|1000/1000|1514000/1514000|4/4|

双向每角色约1.1894Mbit/s、2000帧、3028000B；两角色累计4000帧、6056000B。所有主动标签帧逐字节核对，计数完全闭合（无额外背景TX）；invalid/peer_changes/unready_drop均0；正常信号退出0、Persistent TAP身份保持、设备删除、父netns/sysctl不变、临时二进制清理，最终PASS BOTH ROLES。统计为Ethernet frame bytes，不含FCS/UDP/IP/QUIC开销。

系统MemAvailable C入口21148、采样范围15904..16264、退出20560KiB；S入口20652、采样范围15740..16132、退出20976KiB。最低采样15740KiB，高于8MiB采样保护；入口均高于16MiB。前后及采样波动不用于计算Adapter独立内存成本，不是连续峰值监测。Swap0。

## 结论及边界

ARMv5目标本地CLI、控制、完整N06.I/E数据面及固定低速资源观察均通过。N07.04.01–04 ARMv5 CLOSED。实际目标ARM64部署仍待（已有原生Actions LP64功能PASS，不等同用户设备），建议先现有只读preflight；N07.05多架构产物长期归档仍待，正式Release须用户确认。原C、构建、公共验收及已通过ARMv5脚本不改；不触发新构建、不修改生产机、不合并main。不将52KiB/1.571%推广为所有负载、系统总成本或完整HY2端到端指标。
