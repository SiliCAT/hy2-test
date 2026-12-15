# N07.01 候选身份准入收尾

2026-12-15；执行commit 64980c455c1fda3f5c0c273c158cc962153888fb。冻结Run49596565729/job152728100921 七门禁success；新候选Run49596565982 build job152728102257/test job152728843336 全success。N07.01 CLOSED。N04原ELF与独立新构建42656B SHA256均为69c549119dd7ea9f4e9383ca05abae4e53ddabeff8566d33a8a10b7ba5c6a97f；源SHA256 c51b871a0ee2bd5ece0f7aa5e06ebcacec6207eb5f9bfb6579e9094d096dac3e；GCC13.3.0/musl1.2.4-2，pointer8 ifreq40 flags_offset16 IFNAMSIZ16，TUNSETIFF0x400454ca TUNGETIFF0x800454d2 SIOCGIFFLAGS0x8913。仅本次两次构建字节相同，不宣称任意工具链可复现。新构建身份、ZIP/manifest/ELF及两套W01/N06.I/E PASS。负向错误预期hash在验证器manifest gate、两个shell入口均拒绝，两个入口显式空值拒绝。新旧N06.I正常C tx2/1578 rx3/1592 invalid9 peer0；S tx2/1578 rx4/1656 invalid10 peer1；两套C/S timeout tx1/90 rx9/576 exit1，33.0~33.01s轮询观测；E双角色invalid3/tx2/3028，端口/延迟/清理均PASS。原C不变。

| Artifact | ID | ZIP大小 | SHA256 |
|---|---:|---:|---|
| 冻结回归证据 |16908520676|13492|e6626d3a94c11eef86a5cdd25d80abb8ebe7eb45ebdc949a3e2eabfcda09a384|
| 新候选 |16907991679|19191|8e6a2a284910311f16a28e1b183665fa0919942e1aa3184d3849c387af1af37a|
| 新构建证据 |16906547669|6518|2115e8e9fd741441bca116e2a0b6ed1642b17ec1cf1cd66774d72d960cb30051|
| 新回归证据 |16908241031|15047|362b5217621c0e7d8a0cc854a277bab7eb3a0db92885bf1418eaa9657baec3fe|

依据实际job日志与API元数据，未独立下载ZIP；Artifact到期2027-01-14。信任同仓库构建Job，不宣称独立签名。
