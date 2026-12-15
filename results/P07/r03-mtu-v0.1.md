# R03.M 部署层 MTU 适应性收尾 v0.1

2026-12-15；R03.M CLOSED。R01、R02、R03.I/M 全部完成；Python 功能参考基线冻结。执行 commit c64b16ccfdf5ce5c05b815a1936d6634b6296eda；脚本14678B，Git blob 757cba0fcc2c74508406c7ffd1e8c89d069a1ed9，SHA256 795fe7e4eb155aae161d935ea0f6dd24e67fabe16ef45fcc606c37d5e2d3b9ab，下载及 bash -n PASS。上传控制台副本71017B SHA256 663da15d794143fd2c32923ac12b7b2978f60811e686002877f76d2d4cea122d；仅公开摘要。

官方双端 HY2 v2.14.0 SHA256 fc25edff9948708cb00a4ff01f3bccde677660aca050133bb1ad46c6860362d2，原自编译产物及 Adapter SHA256 每轮校验通过。两独立非特权容器、Underlay1350、原网络配置不改；实际 Adapter UID989、CapPrm/Eff/Amb=0。每轮只临时调整 tap0/br-test MTU，启动新临时进程。

| 场景 | C/S MTU | RAW双向完整帧B | 双向DF IPv4长度 | RTT avg C/S ms | C→S帧/字节 | S→C帧/字节 | unready_drop C/S |
|---|---|---:|---:|---|---|---|---|
| M02 | 1400/1400 | 1414 | 1400 | 1.034/1.151 | 28/16040 | 26/15896 | 0/2 |
| M03 | 1280/1280 | 1294 | 1280 | .994/1.033 | 28/15200 | 26/15056 | 0/2 |
| M04 | 1500/1280 | 1294 | 1280 | .907/.945 | 36/25992 | 35/25846 | 0/3 |
| M05 | 1500/1500 | 1514 | 1500 | .975/.940 | 28/16740 | 25/16542 | 0/3 |

每组双向 RAW 自定义EtherType全帧逐字节一致；ARP、共同MTU的DF ping各3/3、TCP/UDP双向1200B echo、权限、清理、设备身份均PASS。各方向发送与接收帧/字节完全闭合，共232帧147312B（每方向仅计一次），不代表全帧内容逐一比较。各端hello/ack2/2、invalid0、peer_changes0。RTT仅附带观测，非性能对比。M01为此前历史MTU1500证据。

M04额外观测：Client1500→Server1280，ping -M do -s1472 成功2/2，RTT avg .868ms；随后共同1280的双向DF各3/3复查通过（avg .895/.767ms）。这仅证明本次IPv4 ICMP请求/应答成功，不证明回程未发生IPv4分片、不证明两端能透明双向转发超出较小MTU的完整1514B帧；没有抓包确认实际分片或较小侧出站帧大小。TAP MTU不是Adapter自己的入站长度过滤条件。保留部署层统一MTU建议，不新增MTU协商/适配逻辑。

每轮结束清理临时服务、监听端口，tap0/br-test恢复1500、NO-CARRIER、原ifindex/MAC/归属，身份比较含eth1及原配置SHA256；最终 PASS: R03.M ALL SCENARIOS / RC=0。未验收运行中动态改变MTU、完整VLAN/Jumbo、跨物理主机/公网、性能或自动恢复。

结论：同一冻结Adapter支持已测1280/1400/1500及非对称共同MTU，不需MTU参数或重新编译。R03 CLOSED，后续独立接口规范见 docs/p07-adapter-interface-v1.md；编译语言待评审，musl静态交付目标不变。原Python及网络配方不修改。
