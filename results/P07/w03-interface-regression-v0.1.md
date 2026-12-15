# W03 工作流本地接口自动化回归验收

2026-12-15；W03 CLOSED。执行commit 6fde416a8c9435ea76b3925e4ff2a2020c82b440，Run [49521822064](https://github.com/SiliCAT/hy2-test/actions/runs/49521822064)，job152463054156。全部七项门禁 success（W01 core/topology、candidate、W02 local/collision、W03 client/server）。证据 [Artifact16869612044](https://github.com/SiliCAT/hy2-test/actions/runs/49521822064/artifacts/16869612044)，13252B，SHA256 610c35b4dbca4d680efdd60496ea59599d3a0fbf19fb334364b2264bb5e51503，11文件，2027-01-14到期；依据job日志和API元数据，未独立下载ZIP。

原N06.I harness blob 3ce9faf37a67f4959f4ec8bb777d6a8173ac6d8d 不变，runner blob 1c4d73d03796ae75d1a6dafe864592cf40b5ef87，工作流 blob f64cef5f7ad5ce0e9039a857df7d7d9686ba96d8。冻结42656B ELF SHA256 69c549119dd7ea9f4e9383ca05abae4e53ddabeff8566d33a8a10b7ba5c6a97f，不重编译。四代进程实际exe、UID999非root、CapPrm/Eff/Amb0；每角色独立netns、br-test/tap0 MTU1500，tap ifindex3、persist/NO_PI/no vnet/no multiqueue，原身份及idle检查通过。

| 正常接口 | Client | Server |
|---|---:|---:|
| bind |36711|19002|
| tx_frames/bytes |2/1578|2/1578|
| rx_frames/bytes |3/1592|4/1656|
| hello/ack |1/1|2/2|
| invalid |9|10|
| peer_changes |0|1|
| unready_drop |4|3|
| signal/exit |SIGTERM/0|SIGINT/0|

两端预READY拒绝/不重放、13B拒绝、14/64/1514B入站完整、1515/2048/65507B拒绝、64/1514B出站完整；Server peer48704→45834，旧peer拒绝、新peer收发通过。正常接口业务计数同Incus N06.I；unready_drop较少，背景帧来源未跟踪。

| 控制超时 | Client | Server |
|---|---:|---:|
| bind |49273|19002|
| tx_frames/bytes |1/90|1/90|
| rx_frames/bytes |9/576|9/576|
| hello/ack |3/1|1/1|
| invalid/peer_changes |0/0|0/0|
| unready_drop |1|1|
| 观察耗时/exit |33.0s/1|33.0s/1|

控制超时前九个主动64B数据报完整接收，普通数据不刷新控制时钟；33s为3s轮询观测。背景tx较Incus少，不改业务断言。两次临时TAP/Bridge、二进制目录清理，父netns及sysctl不变；日志从client步骤开始到server结束约75s，仅为本轮执行记录，不是性能指标。最终 PASS: W03 N06.I BOTH ROLES；W01/W02同步回归成功。

W03迁移正式完成。现有测试仍锁定原N04 artifact/hash，不能宣称任意新构建或arm架构自动验收；下一步N07/W04候选身份机制与多架构准入。原C/Python、双容器及main不变。
