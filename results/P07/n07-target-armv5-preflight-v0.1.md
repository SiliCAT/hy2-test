# N07.04.01 SandPlug ARMv5 实机只读准入

2026-12-15，用户在SandPlug执行 commit 1cbe971eaac994a81688828d8a1a49593ae7b70f 的 p07-n07-target-preflight.sh，分别inventory及带原候选。用户粘贴控制台日志为证据（未收到独立日志文件，不记录文件hash）。N07.04.01 ARMv5 inventory/native CLI CLOSED；未创建TAP、未执行数据面；arm64实际目标部署仍待。

| 项目 | 实测 |
|---|---|
| CPU | Feroceon 88FR131 rev1 (v5l), architecture 5TE, implementer0x56 part0x131 rev1 |
| Features | swp half thumb fastmult edsp |
| kernel | Linux7.1.9-kirkwood-tld-1 armv5tel |
| OS | Debian13.7 trixie |
| Python |3.13.5 GCC14.2.0 pointer4 little AF_PACKET True|
| iproute2 |6.15.0 libbpf1.5.0|
| RAM |MemTotal109964kB, MemAvailable22108/23044kB, Swap0|
| caller |silicat UID/GID1000033, CapPrm/Eff/Amb0|
| TUN |10:200 mode0666|
| config |USER_NS/NET_NS/KUSER_HELPERS/PACKET=y, BRIDGE/TUN/VETH=m|
| netns |net:[4026531833], user:[4026531837]|
| sysctl |range32768..60999, reserved empty|
| tool gaps |tc/runuser未在当前用户PATH找到；hy2-tap无查询输出；不是已确认root PATH/软件包缺失|
| ELF |37960B, SHA256 677d6cb42006fc1fd5e70c6ca673fd31cc67897b17fbfaa7860492171200d7cc, EABI5 soft-float v5TE, Thumb-2属性同N07.03.A|
| CLI |原生help exit0、无参数exit2，PASS|

真实ARMv5 CPU不具备v6/v7指令集，kuser helpers内核配置开启，原静态ELF成功初始化并退出，佐证N07.03.A运行时兼容性分析；不证明实际原子操作选择分支或所有数据路径。已有内核配置/设备/工具只是准入输入，不等于权限/模块/namespace功能实测。约22MiB可用内存且无swap，后续串行最小实验，不安装额外工具，不使用生产网络；以现有silicat非root身份代替hy2-tap，隔离netns仅lo/TAP，不创建账户、不使用tc/runuser、不写sysctl。N07.04.02独立执行器和control harness待实机；16MiB入口保护仅临时保守门禁，不是峰值内存保证。N07.04.03继续双向帧/边界及超时；N07.04.04独立资源观察。
