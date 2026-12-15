# P07 / N07 实验暂停与接续断点

2026-12-15，用户明确要求保存当前实验断点，暂停目标设备实验，转入独立理论讨论。基线 commit a1d09d13e2fa5dbddd5c910502ef87faf3f0e138，分支 test/p07-external-tap。本次仅文档，不改业务、测试、编译、部署，不发布Release，不合并main。

## 已完成
- N01–N06 原生业务、W01–W03 自动化网络实验、N07.01候选身份、N07.02 LP64原生验收、N07.03/A ARMv5交叉构建及ISA审计均CLOSED。
- N07.04.01–04 ARMv5 SandPlug 全CLOSED：真实CLI、TAP/控制、N06.I/E四模式、低速资源观察。设备 Debian13.7 armel，Linux7.1.9-kirkwood-tld-1，Feroceon88FR131，CONFIG_KUSER_HELPERS=y；109964KiB RAM，无swap。
- 资源结果：每角色1000对1514B帧，约49.1对/s，0.595Mbit/s/方向，CPU1.571%单核，RSS52/PSS48/Anon12/Shmem40KiB，20采样点一致，非极限性能或长期泄漏结论。参见 [资源报告](../results/P07/n07-target-armv5-resource-v0.1.md)、[数据面报告](../results/P07/n07-target-armv5-data-v0.1.md)。
- C源码 blob a7da7f6eb34e27a6e6c4a6dfacb4a97953d16aa5，SHA256 c51b871a0ee2bd5ece0f7aa5e06ebcacec6207eb5f9bfb6579e9094d096dac3e 保持冻结。

## 冻结产物与归档期限

| 架构 | ELF字节 | SHA256 | 候选Artifact |
|---|---:|---|---|
| amd64 |42656|69c549119dd7ea9f4e9383ca05abae4e53ddabeff8566d33a8a10b7ba5c6a97f|[16910726477](https://github.com/SiliCAT/hy2-test/actions/runs/49603739259/artifacts/16910726477)|
| arm64 |67208|bc000414032bc1f4e27a243bdc05201e39303cf13f08d8ac5089a34e72005dca|[16910631560](https://github.com/SiliCAT/hy2-test/actions/runs/49603739259/artifacts/16910631560)|
| armv5 |37960|677d6cb42006fc1fd5e70c6ca673fd31cc67897b17fbfaa7860492171200d7cc|[16908609249](https://github.com/SiliCAT/hy2-test/actions/runs/49600676516/artifacts/16908609249)|

以上短期Artifact预计2027-01-14到期。断点文档不等于二进制永久归档；返回项目时先检查可用性，如过期则按固定配方重建、核对原hash并重新归档（不以新hash静默代替）。正式Release待授权。

## 返回实验后的顺序
1. ARM64实际目标设备：使用现有 [p07-n07-target-preflight.sh](../scripts/p07-n07-target-preflight.sh) 及冻结ARM64候选进行只读/native CLI准入。Actions arm64已通过N06.I/E，不等于目标设备部署。按目标条件决定实际本地数据面、资源实验。不要重做已关闭的ARMv5实验。
2. N07.05 三架构长期产物与证据冻结；原候选及构建证据优先保存，Release须用户确认。
3. L04.03 systemd服务管理、L04.04 HY2启动时序、L04.05自动恢复、F01结项。仍需实际HY2端到端部署/稳定性，原双容器未修改。
4. 独立理论讨论不属于已完成验收，不修改控制协议、C、现有冻结产物或验收标准。如有新假设另行记录评审，不自动实施。

接续索引：[多架构方案](p07-n07-multiarch-plan.md)、[L04接续文档](p07-l04-resume.md)、[总体研究计划](research-plan.md)。
