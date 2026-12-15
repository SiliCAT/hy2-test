# N07.02 amd64 / arm64 LP64 原生构建及功能准入

2026-12-15，执行commit 75083cccd9038f438662c0719ea0f6c1f409fff5，Run [49598191569](https://github.com/SiliCAT/hy2-test/actions/runs/49598191569)，amd64 build152733854937/test152734473729、arm64 build152733855827/test152734225153全部success。冻结Run49598191590/job152733854437七门禁PASS，P01 A00 Run49598191512/job152733853940全success（该工作流构建/CLI，不声称执行真实TAP）。N07.02 CLOSED。原C blob a7da7f6eb34e27a6e6c4a6dfacb4a97953d16aa5，SHA256 c51b871a0ee2bd5ece0f7aa5e06ebcacec6207eb5f9bfb6579e9094d096dac3e；LP64 build blob e098c73c3f98ae3eecb1e0b1dd2f16c4ab0fe005；N06.I/E业务不改。

| 属性 | amd64 | arm64 |
|---|---|---|
| ELF | ELF64 LSB EXEC x86-64 static stripped | ELF64 LSB EXEC AArch64 static stripped |
| size |42656|67208|
| SHA256 |69c549119dd7ea9f4e9383ca05abae4e53ddabeff8566d33a8a10b7ba5c6a97f|bc000414032bc1f4e27a243bdc05201e39303cf13f08d8ac5089a34e72005dca|
| GCC |13.3.0|13.3.0|
| build kernel |7.0.0-1018-aws|7.0.0-1020-azure|
| test kernel |7.0.0-1020-azure|7.0.0-1020-azure|

两平台pointer8/ifreq40/flags offset16/IFNAMSIZ16，TUNSETIFF0x400454ca/TUNGETIFF0x800454d2/SIOCGIFFLAGS0x8913，编译静态断言、原生ABI运行、静态ELF及CLI均PASS。amd64第三次独立构建同原冻结hash，非任意工具链可复现声明。两个平台W01 core/topology、候选身份及负向门禁、E local/collision、I client/server全PASS。I正常C tx2/1578 rx3/1592 hello/ack1/1 invalid9 peer0；S tx2/1578 rx4/1656 hello/ack2/2 invalid10 peer1，unready C4、S4(amd64)/3(arm64)。超时两端tx1/90 rx9/576 invalid0 exit1，观察33.0–33.01s；E双角色tx2/3028 invalid3，端口自占/占用与延迟监听PASS。非root零caps、实际exe、临时拓扑及交付清理、父netns sysctl保持。仅本地功能准入，不等于arm64实际HY2部署、资源或长期验收。

| Artifact | ID | ZIP B | SHA256 |
|---|---:|---:|---|
| amd64候选 |16907657552|19192|361566ec379f8401d63d85e2951a78c709ed2c81145620dab9d7fde906fa4eb1|
| arm64候选 |16907367909|26741|5470064368a7cb8b7236b99c6e0dc8bf4f40063537a606646c53a8e9340cb6e1|
| amd64构建证据 |16908541882|6516|44620cd455eb97d18a58295255c833ef2e19753f6bfa5d706e6527e793ba9271|
| arm64构建证据 |16907302851|6372|f92086253d32bc7b1d29e4d7d8258d40b0264f4f1639823bc59f4cd2ce433a71|
| amd64回归证据 |16907163581|15054|41d2b976e50c149c102a2b3c34b94775ec8b75042427c86413f114e07b75e6e3|
| arm64回归证据 |16908831097|14167|2f443fe841e7561d4e0d31859fd8bffc087a58aa948104de93a38f9d78cb6be6|
| 冻结回归证据 |16907183176|13496|edac862718a337d9882eaa5a585ac0642db32a6c06e3610cdbad9786475955f8|
| P01证据 |16907068304|4396|503a630b39ca1efaef85baa2357fb2570f56afc9c21d1871b4a3ab4e46cbe704|

依据实际job日志/API元数据，未独立下载ZIP。Artifact 2027-01-14到期；正式归档仍待N07.05。
