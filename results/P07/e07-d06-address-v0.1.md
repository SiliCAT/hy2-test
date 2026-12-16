# E07.D06 CLI v1.2 跨 Namespace 双架构验收 v0.1

2026-12-15，CLOSED（amd64/arm64 CI 范围）。唯一研究主体为 Adapter；本轮不运行 HY2，不代表公网、多通道或生产部署已经验收。

## 1. 固定输入和工作流

- 源码修订 dfc3c7afc91f8cfe688b853966401e52114752a2；实验提交 7218320ec3c3b37a14bf6dd35d3f558ade5bc725。
- adapter.c SHA256 dacf4f8a33e9fec89aa76079fe78a178984d8ef45dfba64881e29900bb6428e0。
- [Run 49669297567, attempt 1](https://github.com/SiliCAT/hy2-test/actions/runs/49669297567) 全部 success。amd64 build 152988796795 / test 152989036792；arm64 build 152988797282 / test 152989082700。
- W01 core/topology、候选身份、N07.01负向身份、N06.E local/collision、N06.I client/server、D06、综合判定及证据上传均实际执行成功。
- 脚本日志记录 SHA256：p07-e07-address-run.sh 8b5d641239630c83fab59d461985db867c84ecd51299dd8720ceac03b3a0cdc0；p07-e07-address.py 8c130edb4da776679bddb263adbf834e2184200a85f7676db9b01ee7e73bed0a。两架构 scripts.sha256 一致。

## 2. 独立 Artifact 回读校验

四份 ZIP 实际下载到审计环境，独立复算大小/SHA256 与 API 一致，ZIP CRC 全部通过。

| Artifact | ID | Bytes | SHA256 |
|---|---:|---:|---|
| amd64 candidate | 16938799473 | 20472 | 039ba0550def8019d7d6b620175971589c7b959021398532d8ba25c6d4a67842 |
| arm64 candidate | 16940072282 | 28313 | ce57f4400765620103c7ee6329f61fcd438517e159e27300610fffd113ecd4a9 |
| amd64 lab evidence | 16940212280 | 18209 | fbd9455a4708d8acd24dddccdb62863e18e8a59ccb8ffd5b617e04e6dfec04e7 |
| arm64 lab evidence | 16939668241 | 17305 | a7591a3802e8c35c76cca14db8de440acee09cd2be6c76027c32538f58fb35c6 |

两个 candidate ZIP 均仅含 ELF、SHA256SUMS、candidate.json；独立检查 manifest 全字段（schema、架构、文件名、大小、二进制hash、source、source hash、commit、run ID/attempt），并复算 ELF hash、readelf ELF64 little endian 对应架构、无 INTERP/NEEDED/DYNAMIC。两份 evidence 的 verdict 与对应 candidate ID/hash 一致。与 D04 构建日志中的二进制摘要完全相同。

| 架构 | ELF Bytes | SHA256 |
|---|---:|---|
| amd64 | 42656 | 1ddb2b0f5a7df6452e6049abffb12d5b89ae796758fd0071e7c586665644fdbb |
| arm64 | 67208 | 9067b63531632670dddae8e22d7b2a5759b409053e49fe6f7e66b1136873f5b8 |

D06日志 e07d06-address.log 两份各15179 B；amd64 SHA256 b8cfe6c5e7bd815b05ea353163ed48dda6481b2ca0f9bb4c8e1366055e3e75ea；arm64 SHA256 e99300f819c5c09023edfba3a37741846c5b74d394198625fea3a0f302838b83。完整 ZIP/ELF 未提交 git，仅归档审计记录与身份；Actions 30天保留，不等于永久交付。若过期需提供同hash归档或重新构建并校验，不能静默替换。构建侧 evidence ZIP 未独立下载，使用其实际 job 日志和候选 manifest。

## 3. 业务实测

隔离 outer netns 下两个子namespace，传输 veth MTU1600，192.0.2.1/29 与 .2/29，附加测试源 .3/.4。独立 persistent tap0/br-test MTU1500，AF_PACKET经end0/brp收发；无默认路由，传输网卡不入业务桥。两端同名设备、固定端口19003（不同IP）正常；动态 bind :0 获得 amd64 41687、arm64 57604。两架构 server 均由192.0.2.1:19003切换到合法新源端口（amd64 60206、arm64 44541），各一次 PEER_CHANGED。错误IP的HELLO不建立或替换peer；错误IP/端口数据不进入TAP；旧peer被拒绝，合法新peer双向恢复。错误ACK用例不额外生成READY，后续帧正常；不单独证明错误ACK未刷新计时器。各进程核验非root UID/GID、CapPrm/Eff/Amb=0、实际exe与netns、正常退出；persistent TAP ifindex保留且无载波。两个keeper回收，拓扑及临时可执行文件清理通过，父namespace和端口sysctl不变。

### 可复算的逐帧证据

以下九条 PASS exact ingress 两架构日志完全一致；独立按照源码 frame(size,token) 重建 Ethernet header 与 SHAKE256 payload，逐条复算全部相符。

| token | Bytes | SHA256 |
|---:|---:|---|
| 1 | 64 | 3063cce67a8bcf96eb7f7f3da2a62b435ff9eca5f039de8f66b6471e8eeb55aa |
| 2 | 1514 | ae7b586f9184ab2b59594c79c2c0f4634459b94b09db2adb8fb3c33cd1e8e35d |
| 3 | 64 | 4023d72ea31eb5bc1a54362fb79201054870c4fb350e83cfa55e624d233b6a00 |
| 4 | 1514 | c47a0bd9357db3b4a3cd7d117ac3fa5d22c8985f5ab0b18cf166b7fa4b103081 |
| 9 | 1514 | 8cf81a020de96249ba0fee2a64746e5ecf458d372bb4f497a74c103cc1ab5857 |
| 10 | 1514 | 574ef555d7bee99800859f7d04bed9c0311337906fd1bd3199203357fc777bcc |
| 12 | 1514 | 599535413acb818249ba6479dac98cb45afe84b2fcb6d0277aa6586a7aaa5b9b |
| 20 | 1514 | d20278c260093c9fede2e880749ece5e4ff9c7b540dd4cf19df140fa55f20a3c |
| 21 | 1514 | f922c049a1ab6adaad39a94e73715b68e392b9ccbd9a1d7fbdf5f712f98ca813 |

每架构9条明确哈希记录共10726 B；另有 token13 1514 B 的新peer反向UDP收包精确断言通过（未单独打印hash），合计10条明确业务正例、12240 B/架构。不可将这些有限用例解释为吞吐或丢包率统计。

### SUMMARY 原始计数摘录

| arch | mode | role | tx frames/B | rx frames/B | HELLO/ACK | peer_changes | invalid | unready_drop |
|---|---|---|---|---|---|---:|---:|---:|
| amd64 | fixed | C | 3/3092 | 4/3146 | 1/1 | 0 | 4 | 0 |
| amd64 | fixed | S | 5/4660 | 4/4606 | 2/2 | 1 | 5 | 1 |
| arm64 | fixed | C | 3/3092 | 5/3236 | 1/1 | 0 | 4 | 0 |
| arm64 | fixed | S | 6/4750 | 4/4606 | 2/2 | 1 | 5 | 0 |
| amd64 | dynamic | C/S各 | 1/1514 | 1/1514 | 1/1 | 0 | 0 | 0 |
| arm64 | dynamic | C/S各 | 1/1514 | 1/1514 | 1/1 | 0 | 0 | 0 |

fixed 中额外帧计数与实验预期的业务帧不同，可能为背景流量；无逐帧抓包，不归因，不将SUMMARY总数当成标记帧数。固定模式两个角色均达到断言，动态模式完全对称。没有进行长期、压力或公网实验。

## 4. 收尾与接续

E07.D04 三架构编译、D05 双LP64既有回归、D06 双LP64跨namespace CI 在各自范围收尾。ARMv5 v1.2仅此前交叉编译/QEMU CLI通过，未进行新版实机回归；原N07多架构目标/交付断点不变。E07.01原v1.1实机双端准入保留，实际容器仍为旧42656B ELF，未部署v1.2、未建立新TAP/bridge。D07下一阶段需按部署层设计共享HY2、多Adapter、独立L2，先核查传输地址/路由、MTU、HY2 ACL及来源端点；仅就Adapter需求调整部署。D07未实施。E07.02–06需按新拓扑重新安排，不默认恢复旧同容器方案。无HY2源码修改、无main合并或Release，无永久产物交付。TF暂停。
