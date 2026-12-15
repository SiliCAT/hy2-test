# R03.I 本地接口契约实测 v0.1

2026-12-15；R03.I CLOSED。实测脚本 commit a6fab50c525cd2bbd1590d4981e617551035c334，11023 B，Git blob 8c4dae4e928afad16829f8d1c326d0baa9127c84，SHA256 8efeb73788c8f71373b9284d9d8e3e863ac88c4b73240455ba24f1ab39f6d94d；下载及双端编译 PASS。证据为用户会话内联完整控制台，不伪造独立附件哈希。Adapter SHA256 3e39cb888249cb78ccdfc0ebd5e38c407339c1bc1b9ccc97ddfdb4e62a65bbe2；两独立容器，各运行对应角色，HY2不启动；测试工具root，被测程序hy2-tap零capability；原Persistent TAP、Bridge、MTU1500及设备身份保留。最终 PASS: R03.I BOTH ROLES / RC=0。

| 用例 | Client | Server |
|---|---|---|
| 正确HELLO/ACK及READY | PASS | PASS |
| 无效控制、未ready入站、错误peer拒绝 | PASS | PASS |
| 未ready本地帧丢弃、不重放 | PASS | PASS |
| UDP→TAP 13/1515B拒绝 | PASS | PASS |
| UDP→TAP 14/64/1514B完整逐字节比较 | PASS | PASS |
| TAP→UDP 64/1514B完整比较 | PASS | PASS |
| Server新HELLO更新peer、旧peer数据拒绝、出站改向 | N/A | PASS |
| 正常信号退出0 | TERM | INT |
| 已ready、有数据但无有效控制超时退出1 | PASS | PASS |

正常边界测试 SUMMARY:
| field | C | S |
|---|---:|---:|
| tx_frames/bytes | 2/1578 | 2/1578 |
| rx_frames/bytes | 3/1592 | 4/1656 |
| hello/ack | 1/1 | 2/2 |
| invalid | 7 | 8 |
| unready_drop | 8 | 8 |
| peer_changes | 0 | 1 |

Server peer 58590→45004；旧peer普通数据拒绝，新peer64B入站及两帧出站通过。当前协议信任localhost、允许合法HELLO学习/更新peer；无本地进程身份认证或防重放保证，不应宣称安全隔离。14B是TAP AF_PACKET实测完整捕获的下限，非物理以太网最小帧。出站仅测试64/1514B，未直接注入出站13/1515B，不能宣称双向完整边界矩阵。invalid与主动拒绝计数相符；unready_drop含背景帧，不能指定其类型。

控制超时专项：两端各一次有效控制后停止控制响应，9个64B数据帧全部通过，每端rx9/576B，tx5/354B（背景流量），invalid0，unready_drop2；Client hello3/ack1，Server hello1/ack1。各自然exit1并打印RuntimeError: control timeout；测试工具3秒轮询观测33.0s，非精确退出时刻，源码阈值仍30s。普通数据不续控制时钟。退出后Persistent TAP保留、身份一致。

无核心功能缺口，无源码变化。下一步R03.M：部署层MTU适应性；完成后冻结独立接口规范并评审musl静态编译路线。
