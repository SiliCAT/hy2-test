# N07.03.A ARMv5 链接指令集补充审核

2026-12-15，执行commit 87dd0896580d42240ef6f57a4f1ce42c1f353e1e；Run [49600676516](https://github.com/SiliCAT/hy2-test/actions/runs/49600676516)，job152742802932 全success。N07.03/A 构建及补充静态审核 CLOSED；实际ARMv5内核/转发/控制时钟仍待N07.04，不作生产准入。原C blob a7da7f6eb34e27a6e6c4a6dfacb4a97953d16aa5 不变。补充配方blob b1a56e2327ad64e264e6663cef860af691d341b0；37960B，SHA256 677d6cb42006fc1fd5e70c6ca673fd31cc67897b17fbfaa7860492171200d7cc，原首轮hash完全相同，11项QEMU arm926 CLI及ABI重新通过。

证据Artifact16907194843 ZIP124246B SHA256 d6bdc5e143cfd4ed44e7b0e8bf693698f41ba35e15d859412394775e09a4fee4；独立下载验证ZIP digest、26成员CRC全部一致。候选Artifact16908609249 ZIP20981B SHA256 6c6137bcc65413767a6868e6af9573c9e860c7f79d39daebd785ae8a58323239（API/job日志，本次未独立下载候选ZIP）；两者到期2027-01-14。

## 属性与实际链接

- adapter.o：CPU name5TE/arch v5TE，ARM Yes，Thumb-1；最终ELF v5TE/ARM Yes/Thumb-2。
- libc.a全库属性中唯一Thumb-2标记成员atomics.o（CPU name7-A/arch v4T）；libgcc及CRT记录未发现Thumb-2。link.map确认sigaction.o对__a_barrier_ptr的引用使atomics.o参与链接，.text 0x152f4 长0x9c；不是未链接的库成员。
- unstripped mapping symbols：$a 129、$t 0、$d 120。没有映射为Thumb指令的区段；不是逐条指令数量，不能据此证明全部ARM mode指令均属于v5。
- disassembly.txt中v5TE反汇编器标为UNDEFINED的7处编码均落在__a_barrier_v7（1）、__a_cas_v6（2）、__a_cas_v7（4），包括DMB及LDREX/STREX编码；__a_barrier_v6/__a_cas_v6另含CP15 barrier，__a_gettp_cp15含CP15读TLS。确实含ARMv6/v7备选机器指令，不能宣称整个ELF仅含ARMv5指令。
- __set_thread_area反汇编：先测试HWCAP bit 0x8000 (TLS)，有TLS路径设v7原子操作指针；若AT_PLATFORM为v6+数字形式则改v6；无TLS时走固定地址Linux kuser helpers，根据helper版本选择oldkuser barrier或正常helper，最终set_tls syscall。支持运行时选择而非无条件执行v6/v7路径的解释。QEMU arm926实际ABI/CLI PASS支持该机制，但没有动态跟踪全部选择或实机数据路径。ARMv5 Linux目标必须验证kuser helper可用性和实际运行。
- 因而Thumb-2属性不等于实际Thumb-2指令，来源定位已闭环，保持原ELF及属性，不改musl、C或LP64，不做全指令形式化证明。N07.04验证实际设备TLS/控制时钟/权限/TAP/UDP与边界，未覆盖的条件路径保持待验。

