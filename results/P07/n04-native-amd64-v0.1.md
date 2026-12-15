# N03/N04 amd64 原生候选构建准入收尾

2026-12-15；N03候选实现完成、N04构建准入CLOSED；非数据面验收。首次run49509325523 FAIL保留，compiler.log证实musl ioctl request int与TUNGETIFF隐式转换触发-Werror=overflow；最小修订 commit 2527457b2eab0bb547384ca6ca85fc223056653e，新run49509725742/job152421014497全部success。源码blob a7da7f6eb34e27a6e6c4a6dfacb4a97953d16aa5，SHA256 c51b871a0ee2bd5ece0f7aa5e06ebcacec6207eb5f9bfb6579e9094d096dac3e。无协议变更。

Ubuntu24.04 amd64，GCC13.3.0，musl/musl-dev/musl-tools1.2.4-2，linux-libc-dev6.8.0-155.155，binutils2.42-4ubuntu2.12。-std=c11 -Os -Wall -Wextra -Wpedantic -Werror -fstack-protector-strong -ffunction-sections -fdata-sections -static -Wl,--gc-sections，strip。ELF64 little endian x86-64 EXEC，无INTERP、NEEDED或DYNAMIC；GNU_STACK RW。ABI pointer8 ifreq40 flags offset16 IFNAMSIZ16；TUNSETIFF0x400454ca TUNGETIFF0x800454d2 SIOCGIFFLAGS0x8913。CLI --help exit0、缺参数/非法端口/非法名称/重复项/错误角色exit2、缺失设备exit1且不创建；CI全部PASS。尚未实际TAP ioctl、传输、非root/信号/超时或跨架构运行验收。

| 产物 | bytes | SHA256 |
|---|---:|---|
| hy2-adapter-linux-amd64 |42656|69c549119dd7ea9f4e9383ca05abae4e53ddabeff8566d33a8a10b7ba5c6a97f|
| binary ZIP artifact16862224379 |18805|633fcae5f829b158d6ee614e55c7de72ec2c0b6e2f436ce8d1c46e9b9d4b4d77|
| evidence ZIP artifact16863821944 |6127|7bcc3738cbb9e23039407c32f9dfe49da9a9f864d440f32d67417522e0aaafa8|

Actions交付到期2027-01-14。助手已独立下载binary ZIP，验证ZIP digest、解压后SHA256SUMS、file/readelf及--help通过；evidence ZIP digest来自Actions API，未独立下载本次evidence ZIP，日志已审核。大小不代表RSS。非可复现构建声明，工具链待N07冻结。N05 runner使用两份已知hash的候选，临时交付，原配置不变；待实机。
