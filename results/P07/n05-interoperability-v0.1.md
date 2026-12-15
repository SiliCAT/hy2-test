# N05 Python/native 互通验收收尾

2026-12-15；N05 CLOSED。执行 commit 2572e74274a0d3214b7551d0396f7e7bc12f37df，runner 16483B blob 3f88bdcd23efa7aa596ffee4e93f4459b654aa0b SHA256 a1b4b464e3e5206480980e8374da1b5f7488d034636446c40af64cb2ff6e9a53。两候选SHA256校验、bash -n、临时交付、原官方HY2 v2.14.0、自编译历史产物与Python历史参考校验PASS。控制台附件49682B SHA256 9a17622bd8a16672a53c7d6eae0686062c7dee6b1688a35e5c18b563d54c0f7d。原生42656B SHA256 69c549119dd7ea9f4e9383ca05abae4e53ddabeff8566d33a8a10b7ba5c6a97f，Python SHA256 5069b22ed3766505f4680be9bf3d9232abcb32f1d7779efe0884737544131f17。

官方HY2双端，Underlay1350、Overlay1500、UDP业务端口19002同号，临时client配置，不改原配置；每端非root UID989，CapPrm/Eff/Amb=0，tap0 ifindex3，READY/DATA_ENABLED。三组双向RAW1514逐字节一致、ARP、DF1500 ping各3/3、TCP/UDP双向1200B完整内容校验。正常停止、SUMMARY、原设备身份及配置哈希一致，清理PASS。

| C/S实现 | C动态bind | S学习peer | C→S帧/字节 | S→C帧/字节 | unready_drop C/S | RTT avg C/S ms |
|---|---:|---:|---|---|---|---|
| native/python |42480|42843|28/16740|23/16382|0/5|1.093/.904|
| python/native |50735|52822|28/16740|25/16526|0/3|.985/.951|
| native/native |39223|40232|28/16740|26/16596|0/2|.957/.747|

合计158帧99724B（每方向仅计一次），所有方向tx/rx帧及字节闭合，6个进程hello/ack各2、peer_changes0、invalid0。6个RAW1514完整比较，18/18 DF ping，6方向TCP/UDP echo通过。非性能测量，未取得RSS/CPU。N05.00 Python/Python采用N02历史证据，不声称本轮重跑。最终 PASS: N05 ALL THREE COMBINATIONS / RC=0。

结论：amd64 musl候选实际TAP ioctl成功且与Python双向互通；正常路径及权限实测成立。尚未覆盖native的完整控制超时、无效/超长帧、peer变化、启动次序、MTU变化、多通道、跨架构及自动恢复；进入N06，不改候选。
