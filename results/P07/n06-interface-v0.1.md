# N06.I 原生本地接口验收收尾

2026-12-15；N06.I CLOSED。执行 518c04546e713f0416f2cef93655547e14251306，runner 11771B，blob 3ce9faf37a67f4959f4ec8bb777d6a8173ac6d8d，SHA256 dcccde26f67cce48bcde8587801005949dda5465383f77e6d609110090d1675a。下载/hash/双端Python compile PASS。实测控制台由用户直接粘贴，未形成独立附件hash。被测同一42,656B amd64 musl ELF SHA256 69c549119dd7ea9f4e9383ca05abae4e53ddabeff8566d33a8a10b7ba5c6a97f，未重新编译；两端原Persistent TAP/Bridge1500，无HY2，hy2-tap UID989、CapPrm/Eff/Amb0、/proc/PID/exe匹配候选。

| 正常接口 | Client | Server |
|---|---:|---:|
| bind |34338|19002|
| tx frames/bytes |2/1578|2/1578|
| rx frames/bytes |3/1592|4/1656|
| hello/ack |1/1|2/2|
| invalid（主动拒绝数） |9 (9)|10 (10)|
| unready_drop |8|8|
| peer_changes |0|1|
| 退出 |SIGTERM / 0|SIGINT / 0|

两个角色均通过：READY前无效/数据拒绝、本地帧丢弃且不重放；入站13B拒绝，14/64/1514B逐字节一致，1515/2048/65507B拒绝，错误peer/控制拒绝；出站64/1514B逐字节一致。Server peer56559→53032，旧peer拒绝、new peer64B接收及出站定向新peer。14B系软件接口边界，不代表物理以太网最小线长。1515B接收缓冲区可拒绝上述超长UDP，未实测超长TAP出站。无效计数与预期精确吻合。unready_drop含背景帧，不能全算主动测试帧。

| 控制超时 | Client | Server |
|---|---:|---:|
| bind |51746|19002|
| peer |19002|42014|
| tx frames/bytes |5/354|5/354|
| rx frames/bytes |9/576|9/576|
| hello/ack |3/1|1/1|
| invalid/peer_changes |0/0|0/0|
| unready_drop |2|2|
| 观察耗时/退出 |33.0s / 1|33.0s / 1|

已建立控制后持续每3s注入64B有效数据，9帧均完整到达；不刷新控制时钟，按预期control timeout、exit1、SUMMARY。33.0s为3s轮询观测值，不是30s阈值改变或精确退出时间。普通测试与历史R03.I相比，新增每角色两种超长UDP拒绝（2048/65507），其余可比计数恰好一致；动态端口不同属预期。四代进程结束后Persistent TAP及Bridge身份一致，临时目录清理命令完成，最终 PASS: N06.I BOTH ROLES / RC=0。C源码不改。

下一步N06.S用原R02五组集成启动/超时/显式恢复及peer更新回归；N06.M/D、额外边界、N07仍待完成。
