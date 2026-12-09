# P07-X 首轮初始化故障及回归记录

日期 2026-12-09；实机 harness 2037ae99b319ec6e0f4d73ec35bb54ee7c0520cb。依据研究者提交的控制台输出。

- Shell/Python 语法 PASS；固定 HY2 ZIP 和二进制 hash PASS；容器内 Adapter SHA256 28a4f0a34f73546695209f0857eeba28d933f2db564a558d3266d360e9430f1b，与管理端一致。
- HY2 client/server 启动，UDP enabled，SessionID=1；两端 TAP_CREATED / READY，HELLO/ACK 各 1，X01 PASS。
- X02 失败；B Adapter 写 TAP fd 抛 OSError [Errno 5] Input/output error，exit 1，rx_frames=0；A Adapter tx_frames=3、tx_bytes=254、exit 0。随后 runner 配置 B tap0 时报告 Cannot find device "tap0"。X03–X08 未执行。
- 两 HY2 进程退出 0；关闭阶段 EOF；四 namespace 与 guest delivery 清理 PASS；prototype/delivery exit 1。

## 归因及最小修订

源码核查：原代码以 HELLO/ACK 建立 established 后立即收发帧；runner 顺序 attach A 再 attach B。A 已转发 3 帧时，B TAP 尚可能未 UP；写入失败及非持久 TAP fd 关闭解释后续设备消失。具体 3 帧内容未抓包，不能断言是 IPv6 DAD/ARP 或精确证明 B 当时的内核 flags；这是与日志和代码一致的高置信度初始化时序归因，不是已证明 HY2 缺陷。

修订只针对初始化：双方共享本次临时目录的 activation file；HELLO/ACK 不受影响；屏障前 Adapter 不读 TAP fd，意外收到普通数据则明确失败；runner 在两个 attach 完成、链接检查及双方进程仍存活后创建文件，等待两个 DATA_ENABLED，再进入原 X03–X08。保留正常 EIO/短写错误，不改权限、MTU、HY2、帧格式、60s timeout、保活间隔或资源策略。不使用 sleep 来赌初始化时间。此修订依赖测试床共享 mount namespace 视图，仅为原型启动协调，不是跨主机部署协议。

回归待实测。原始 X01 PASS 保留，X02–X08 不得标为通过。