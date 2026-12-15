# N06.M 原生 MTU 适应性回归收尾

2026-12-15；N06.M CLOSED。执行 ae59ff881ad77e3f1c3cc22b1e3ce7d9adff6b9d，runner 17582B blob 82637425e63302ed3b82fea8ec6384f30354a67f SHA256 7e0b17571dd7bd83adf1e29dcf6ed5c37dc1acf8f0e58c52e4575051afc26cb7，下载/hash/bash -n PASS。控制台附件 73631B SHA256 ef88b8c094e0741ade407de810c0f48e9ee0f3d7026765a38104eea5f432af87。双端官方HY2 v2.14.0、原生42656B SHA256 69c549119dd7ea9f4e9383ca05abae4e53ddabeff8566d33a8a10b7ba5c6a97f，临时client YAML同号19002；八代Adapter均实际exe匹配、UID989、CapPrm/Eff/Amb0、tap0 ifindex3。

| MTU C/S | RAW B | DF payload B | Client bind | Server peer | C→S帧/字节 | S→C帧/字节 | unready C/S | RTT avg C/S ms |
|---|---:|---:|---:|---:|---|---|---|---|
|1400/1400|1414|1372|33187|47252|28/16040|21/15542|0/7|.801/.832|
|1280/1280|1294|1252|44703|55732|28/15200|22/14756|0/6|.773/.911|
|1500/1280|1294|1252|49205|45358|36/25992|31/25562|0/7|.914/.871|
|1500/1500|1514|1472|47058|57849|28/16740|21/16242|0/7|.753/.817|

全部方向tx/rx帧及字节闭合，共215帧146074B（不重复计两侧），八代hello/ack各2、invalid0、peer_changes0。每组双向RAW完整字节比较、ARP、共同MTU DF ping各3/3、双向TCP/UDP1200B PASS。1500/1280额外大侧1500B DF ping 2/2 RTT avg .758ms；随后共同MTU1280双向3/3 RTT avg .710/.733ms；累计32/32 ping。与历史R03.M相符，但未抓包确认回程是否分片；不宣称无分片或任意非对称业务等价。TAP MTU不是Adapter入站过滤上限；正式部署建议匹配MTU，MTU仍由部署层决定，无新参数。未测运行期MTU变化或超长TAP出站。

每组先临时设置MTU、启动HY2与Adapter、验收、正常停止、清理并恢复两侧TAP/Bridge MTU1500；原设备身份/配置hash一致。最终 PASS: N06.M ALL FOUR SCENARIOS / RC=0。C候选不变，下一步N06.D双通道回归及剩余边界审核。
