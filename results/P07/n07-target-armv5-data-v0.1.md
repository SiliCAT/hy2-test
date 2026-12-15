# N07.04.03 SandPlug ARMv5 完整数据面及共享验收回归

2026-12-15，执行commit 13129b152a301ff5dce9dcf14186f391b9f6e328；用户上传完整日志（261行，末行无换行；21089B，SHA256 e0c8f7604dabbe86b9740f36def6614c50366a7e17fb89c3e658508738c9266e，独立核对实际附件）。N07.04.03 CLOSED。runner blob5dbc59a345f723d91adb1288c811dd50c25de3f0，I blob52d1347ca05cb32db9bba77aecc2035ca39c2c55，E blobf2d2102756240bbf25b161d1f7afd935e9f4b4e8。固定37960B ARMv5 ELF SHA256 677d6cb42006fc1fd5e70c6ca673fd31cc67897b17fbfaa7860492171200d7cc，输入和临时交付四次均OK；C blob a7da7f6eb34e27a6e6c4a6dfacb4a97953d16aa5 不变。SandPlug Feroceon 88FR131 v5TE/Linux7.1.9/Debian13.7，非root silicat UID1000033、零caps；独立netns4026532070（内核复用编号）与parent4026531833隔离，逐项清理及父sysctl不变。

| 正常N06.I | Client | Server |
|---|---:|---:|
| bind |57941|19002|
| tx_frames/bytes |2/1578|2/1578|
| rx_frames/bytes |3/1592|4/1656|
| hello/ack |1/1|2/2|
| invalid |9|10|
| peer_changes |0|1|
| unready_drop |3|3|

Bridge MTU1500，STP关闭，Persistent TAP ifindex3 owner silicat，PI/VNET_HDR/MQ false。预READY拒绝且不重放，UDP→TAP 13B拒绝、14/64/1514逐字节相等，1515/2048/65507拒绝；TAP→UDP64/1514逐字节相等，S peer54884→42686，旧拒绝/新收发。SIGTERM/SIGINT正常exit0。控制超时C bind35266/S19002，两角色tx1/90 rx9/576 invalid0 unready1 peer0，C hello/ack3/1、S1/1；轮询观察33.02/33.03s，exit1，普通数据不刷新控制时钟。

N06.E：MTU4096 TAP双角色1514通过、1515/2048/4096拒绝、最后1514通过，均tx2/3028 invalid3 rx0 peer0 hello/ack1/1，身份与清理PASS。固定19002占用exit1全0；延迟listener C hello2/ack1 成功。强制自占安全exit1全0、目标可重新bind；真实peer40000 C bind40001握手、exit0。四项全部PASS；四个前后MemAvailable KiB：20216→22396、21928→22168、21792→21900、21536→21448；Swap0，不是峰值数据。共10代进程（I4、E local4、collision2；其中2代预期bind失败未attach）。未运行HY2、不做吞吐/压力/完整端到端部署声明。

## 共享harness默认行为回归

Run49603739259 双LP64 build/test四job全success（amd64 build152753810964/test152754524235；arm64 build152753810226/test152754283151），W01/候选/负向/W02/W03均PASS；构建ELF各与既有hash一致（amd64 42656B 69c549119dd7ea9f4e9383ca05abae4e53ddabeff8566d33a8a10b7ba5c6a97f；arm64 67208B bc000414032bc1f4e27a243bdc05201e39303cf13f08d8ac5089a34e72005dca）。冻结Run49603739364/job152753810862七门禁PASS。依据实际job日志及Artifact API，未独立下载这些CI ZIP。

| Artifact | ID | ZIP B | SHA256 |
|---|---:|---:|---|
| amd64 build evidence |16911146160|6515|5fe88fa6c0c4e7d5d6f8b3640b582e30ee5e8aba046930198ce44fb1d0d75944|
| arm64 build evidence |16911086260|6368|9f83d550933f0439ebd06ece2e09fb99680e06495b8dd261d01996e0bf4e8d59|
| arm64 test evidence |16911051553|14160|a0bf66ef91ce58737aad5103b6113736a81b590f0aebfbb448ba5e42b68b53dd|
| amd64 candidate |16910726477|19191|c955a169b3d14223af633e377ca0873a5f80b1f143b82fce1e5eb49f06eef27b|
| arm64 candidate |16910631560|26741|748c4712ad0c924eeb3b293968963d5fe4e8618a5818d7645b341f6c2fcee27b|
| amd64 test evidence |16910593117|15044|52deb8b655c44e4614284b7783372d962460d45330d5d56a67de8ca0a69c3269|
| frozen evidence |16910733238|13491|412f3cf2a847985faa34f15e15da71e952f7c93960c47f05c2bd4e441342b5e8|

三架构共享N06.I/E本地功能已验收，账户参数化不破坏默认行为。ARMv5真实控制及数据运行佐证musl原子操作兼容机制；没有动态跟踪所有分支。N07.04.04资源实验、arm64实际目标部署、N07.05正式归档仍待。
