# N07 / W04 多架构交付与候选准入（方案草案）

2026-12-15，W01–W03 CLOSED、N06 CLOSED，冻结业务源码及历史amd64 ELF。此文为下一阶段建议，尚未实现或验收任何新增架构。保留既有amd64构建/冻结回归工作流及历史hash，不用新构建覆盖旧候选。

| ID | 业务 | 准入目标 |
|---|---|---|
| N07.01 / W04.A | 候选身份与测试入口解耦 | 明确输入架构/源码commit/构建run/manifest/预期SHA256；冻结模式保留原值；新候选模式从可信构建证据取得预期值，复制前后校验，禁止仅计算输入自身hash后宣布准入；原amd64重跑作为控制 |
| N07.02 / W04.B | amd64及arm64原生musl构建 | 复用N04严格编译/UAPI隔离/静态ELF检查；架构原生Runner、实际工具链版本、目标ELF/ABI/CLI；在各自原生Linux执行W01、N06.I/E；arm64 Runner可用性及依赖实际准入，不先假定通过 |
| N07.03 / W04.C | ARMv5TE soft-float静态构建 | 先确认目标CPU、Linux EABI、little-endian、ARM指令集/软浮点musl工具链来源与版本；独立检查ELF32、ARM attributes、无动态依赖，不以armhf/ARMv7产物冒充ARMv5 |
| N07.04 | 目标设备运行准入 | ARMv5实际设备先CLI/ABI、TAP/权限，按资源与环境能力执行功能回归；QEMU user若使用仅补充CLI/ABI，不替代目标内核TAP及真实ARMv5验证；arm64真实目标部署亦与Runner验收区分 |
| N07.05 | 交付冻结 | 分架构证据、SHA256、构建配方与工具链版本、正式归档来源；按用户批准决定Release；不把Actions短期Artifact当永久档案 |

先N07.01再新增架构；已有脚本的固定SHA256和P01.01/W01 amd64 ioctl假设是实际迁移点。C使用目标UAPI，非证明其他架构无需修订。保持相同业务断言，任何ABI调整独立审核，不降低N06门禁。不预先增加VLAN、性能优化、服务管理业务。资源观察记录与后续性能研究区分。L04.03–05、F01尚未开始。N04原Artifact到期2027-01-14，优先独立保存同hash产物；未授权发布Release或合并main。
