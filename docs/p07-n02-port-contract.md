# N02 三要素配置接口专项（候选）

2026-12-15 用户批准角色、TAP名称、UDP业务端口三个必填要素；client|server --tap NAME --port PORT。IPv4 127.0.0.1固定，port 1..65535。Client bind port0由内核分配，peer为业务端口；Server bind业务端口，仍由合法HELLO自动学习peer。两侧可用相同业务端口（不同网络命名空间），HY2 client forwarding listen/remote均配置该端口，HY2 Server不增专用配置。一个进程一个TAP/peer，不能混入多个独立逻辑client。端口区分通道而非新增线上协议。原v1.0参考不改；本文件是候选补充，实测后冻结。

候选 prototypes/external-tap/adapter-ports.py 仅改CLI、client bind与peer/server bind及说明，保留既有协议、事件、计数、MTU职责、权限、超时。未进行C/Nim移植。

N02.01 scripts/p07-n02-port-acceptance.sh single <candidate>：冻结官方HY2、原tap0/br-test、MTU1500、业务端口19002两侧一致；检查必填/非法端口、动态bind与server固定bind，双向完整RAW1514/ARP/DF1500/TCP/UDP、权限和清理。N02.02 dual <candidate>：同一对HY2进程，增加19012转发及临时独立TAP/Bridge（无IP，纯RAW），两组Adapter同时READY；主通道全功能复测，双向各6个交错1514B测试帧，目标侧两桥同时监听5秒，断言每帧仅到指定桥、无重复、完整字节一致；不代表长期隔离或并发压力。临时client YAML仅改既有UDP forwarding末尾块，预期布局不符即失败；不输出原认证配置，不改原文件或服务。临时文件和设备清理，原身份/配置hash核对；SIGKILL或宿主中断不能保证清理。N02.03评审C/Nim + musl静态交付，待前两项验收。现有R01–R03不重新打开；本轮候选尚未实机或语法验证。

## N02.01/.02 收尾（2026-12-15）

[实测](../results/P07/n02-port-contract-v0.1.md) 单/双通道全部PASS，三要素正式冻结于[配置接口v1.1](p07-adapter-cli-v1.1.md)。前文候选阶段状态为历史；N02.03语言评审待完成。两份Python源码不变。
