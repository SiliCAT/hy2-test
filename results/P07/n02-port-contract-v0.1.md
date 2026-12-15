# N02.01/.02 三要素接口验收收尾 v0.1

2026-12-15；N02.01、N02.02 CLOSED。执行 913e63bdc26b6b690869a2536ffdf6cef0178753。候选 adapter-ports.py 5966B，Git blob ce0a02343b2055ffba2976fe8d98a4f1bd97e1e8，SHA256 5069b22ed3766505f4680be9bf3d9232abcb32f1d7779efe0884737544131f17；runner 20987B，blob 764314eb0c1328116acc3b98bb43502bf17a49bf，SHA256 6871b0fa4d6d1506dbbc4ccdbe599cab383630f5fa89a7822d78f14110ca2d0a。下载/hash/bash -n/双端Python compile及必填参数/端口0和65536拒绝均PASS。原参考 3d394ff5670ad3bafd82cc155d7a6b043fd41968 保留。上传控制台43649B SHA256 ccbaab121eae66dbfaa02a79c03ecd721eab43c36a194fee93e16e8c64547f9f；仅公开摘要。

官方HY2双端v2.14.0、Underlay1350、Overlay1500，原网络配方及HY2配置hash、设备身份保留；临时client YAML只改UDP forwarding。每场景HY2每端一个进程，Adapter以hy2-tap UID989、CapPrm/Eff/Amb0运行；双通道共四个Adapter。第二通道临时独立TAP/Bridge无配置IPv4，验收纯RAW（不声称没有内核背景流量）。

| 场景/通道 | 固定业务端口（两侧） | Client动态bind | Server学习HY2 peer | C→S帧/字节 | S→C帧/字节 | unready_drop C/S |
|---|---:|---:|---:|---|---|---|
| single |19002|45917|44880|28/16740|24/16456|0/4|
| dual A |19002|38841|58063|31/21282|28/21068|0/3|
| dual B |19012|47234|47693|29/6874|24/6412|0/5|

所有方向帧数/字节闭合，累计164帧88832B（不重复计收发端）；6个Adapter invalid=0、peer_changes=0。单通道hello/ack各2，双通道各3。主通道两场景双向RAW1514逐字节一致、ARP、DF1500各3/3、TCP/UDP双向1200B均PASS。RTT avg single 1.025/.935ms，dual A 1.098/1.092ms，仅观测。

双通道专项：两桥同时监听5s，两个方向各6个交错1514B帧（每通道3个），12/12完整字节匹配、正确目标桥、无重复/缺失/串流，18168B。两方向ISO_PASS；HY2 client日志两个UDP forwarding listen/remote，connected count1，Server单client connected；未抓包/直接解析SessionID，不将共享承载视为独立故障或带宽域。不宣称第二通道完整IP业务或长期并发隔离。背景流量导致计数高于主动探针；不推断具体类型。

最终 PASS: N02 single / PASS: N02 dual / PASS: N02 SINGLE AND DUAL / RC=0。临时服务清理、原TAP恢复NO-CARRIER、原身份及配置hash一致、临时工作目录及第二组设备清理通过；不承诺SIGKILL等异常清理。动态源端口与同号业务端口已证实；不保证任意端口/启动顺序，特别是HY2未监听且业务端口落入本地ephemeral范围的自占风险留后续实现/启动测试。保持一个Server Adapter一个逻辑对端，非安全隔离机制。

N02.01/.02收尾：采用三要素用户接口作为编译型目标；旧v1.0业务协议/行为及参考文件不变，新候选为配置接口参考。N02.03语言评审未决定；N03–07、L04.03–05、F01尚待完成。
