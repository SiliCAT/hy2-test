# N06.D 原生双通道回归收尾

2026-12-15；N06.D CLOSED。执行 ae862efcc9c0687d56a237abe29b9e8b38fa7c28，runner 22148B blob 6b6a3f3100665f5aabd411bab74f763260880de8，SHA256 d251557fcf6c90440bdf04c89d4b38bd84741ad99a1ad935114372980f225ce8。用户控制台附件27255B SHA256 d01461bc48425bd069055f3649ed8bfb453c149e92ebc1e1419ec4637667e4aa。下载/hash/bash -n PASS。原生42656B SHA256 69c549119dd7ea9f4e9383ca05abae4e53ddabeff8566d33a8a10b7ba5c6a97f；官方HY2 v2.14.0，每侧单一HY2进程、两个原生Adapter，全部实际exe匹配、UID989、CapPrm/Eff/Amb0。CLI必填和端口边界通过。

| 通道 | TAP/ifindex | 固定业务端口 | Client bind | Server peer | C→S帧/字节 | S→C帧/字节 | unready C/S |
|---|---|---:|---:|---:|---|---|---|
| A |tap0/3|19002|43580|53770|31/21282|29/21138|0/2|
| B |n06t156123/7|19012|44809|57095|29/6874|27/6674|0/2|

两条通道独立自动核对tx/rx帧数及字节闭合；116帧55968B（不重复计收发端）。四代hello/ack各3，invalid0、peer_changes0。主通道双向RAW1514完整比较、ARP、DF1500 ping各3/3（平均RTT .953/.656ms）、TCP/UDP双向1200B通过。第二通道使用临时独立Bridge/TAP，无配置IPv4，两个方向各6帧交错注入、两桥同时监听5s；12/12 1514B逐字节一致，正确桥、无重复/缺失/串流（18168B）。未测长期/压力或故障域隔离，不直接解析HY2 SessionID，不推断背景流量类型。两方向ISO_PASS、通道A/B counters match、原配置和设备身份检查、临时设备/目录清理及RC=0。

N06.I/S/M/D均已CLOSED；原C及Python保持不变。剩余N06.E专项：超长TAP出站、强制动态源端口自占、Server端口占用及本地监听延迟；不重新开启已验收专项。随后综合收尾及N07。
