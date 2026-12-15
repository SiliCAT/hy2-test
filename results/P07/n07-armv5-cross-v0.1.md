# N07.03 ARMv5TE soft-float 交叉构建首次验收

2026-12-15，执行commit 0fd30f441abbcaba4ff8efa27a9c771bc9b98968；Run [49599775158](https://github.com/SiliCAT/hy2-test/actions/runs/49599775158)，job152739563319 全步骤success。N07.03既定编译/ELF/ABI/QEMU CLI门禁PASS；额外ISA属性审计N07.03.A待完成，不将ARMv5目标设备功能或正式交付判定为已验收。原C blob a7da7f6eb34e27a6e6c4a6dfacb4a97953d16aa5，源SHA256 c51b871a0ee2bd5ece0f7aa5e06ebcacec6207eb5f9bfb6579e9094d096dac3e 不变。首次构建脚本blob b523c7e957abb6035fd91be70790385fc977b87e。

| 属性 | 实测 |
|---|---|
| 工具链 | OpenWrt 25.12.0 kirkwood/generic, arm_xscale, GCC14.3.0 r32713-f919e7899d |
| archive SHA256 | f613aae4e12197da42d4a18a8e5b729d3c6770e48c723b98c7f2090add543a1e |
| target | arm-openwrt-linux-muslgnueabi |
| libc.a SHA256 | 808e39ac2830129b70dd2f10934fc2bb18a0eab960ec83bf4643737820ea04ca |
| ELF | ELF32 LSB EXEC ARM, EABI5, static stripped |
| flags | 0x5000200, soft-float |
| CPU | Tag_CPU_name 5TE, Tag_CPU_arch v5TE |
| ISA attributes | ARM Yes; Thumb-2 (extra audit pending) |
| GNU_STACK | RW |
| pointer/ifreq/offset/IFNAMSIZ |4/32/16/16|
| time_t |8|
| TUNSETIFF/TUNGETIFF/SIOCGIFFLAGS |0x400454ca/0x800454d2/0x8913|
| QEMU |8.2.2 arm926|
| CLI |11 checks PASS|
| binary |37960 B|
| SHA256 |677d6cb42006fc1fd5e70c6ca673fd31cc67897b17fbfaa7860492171200d7cc|

Artifact16907503928 ZIP20980B SHA256 f77e9ac7fb77feec860642d10be2812711184bdb9a44c7ed74839896ecf49db9；证据Artifact16907293949 ZIP11989B SHA256 5f2edac141ed8669a14f966446c1c38530bf3170123b72970e3724209867575a（API/job日志）。独立下载候选ZIP，sha256sum、3成员、SHA256SUMS、candidate.json、file/readelf均复核一致；未独立下载证据ZIP。到期2027-01-14。

注意 readelf -A 同时报告 v5TE 与 Thumb-2。Arm ABI Addenda32 https://github.com/ARM-software/abi-aa/blob/main/addenda32/addenda32.rst 第3.3.3节相关定义：Tag_THUMB_ISA_use记录允许使用的指令集，值2为历史标记的32位Thumb许可，不证明具体指令实际出现。ARMv5TE不支持Thumb-2扩展指令；QEMU CLI只覆盖已执行路径，不能排除未执行路径。保留原属性，禁止修改ELF属性伪造兼容性。N07.03.A增加原配方链接map、未strip ELF mapping symbols及反汇编、应用对象与libc/libgcc/crt attributes，重新strip后强制比对本轮冻结hash，后续审核实际映射及来源。不改C或LP64；若存在Thumb代码区需进一步区分合法Thumb-1/不兼容指令，不将单一标签或mapping统计当作完整证明。目标设备真实TAP、控制时钟及资源验收仍归N07.04。
