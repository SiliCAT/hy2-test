# W01 工作流网络实验环境首次准入

2026-12-15，执行commit 0f244642bcd97604c446b72b76b51801c67f7bb8，Run [49520416184](https://github.com/SiliCAT/hy2-test/actions/runs/49520416184)，job152458133406。W01 core/topology 均 success，正式判定 W01 CLOSED。W02 candidate success；local/collision 因切换服务用户后 exec 权限拒绝未执行，工作流整体 failure。失败保留，见 [实验环境及修订](../../docs/workflow-network-lab.md)。

| 项目 | 证据 |
|---|---|
| VM | Ubuntu24.04.5 LTS, Linux7.0.0-1020-azure, x86_64 |
| 工具 | iproute2 6.1.0, Python3.12.3 |
| 服务用户 | hy2-tap UID999/GID986 |
| /dev/net/tun | char 10:200 mode0666 |
| Core | 新netns、非root persistent TAP attach/零caps、AF_PACKET、MTU4096、隔离sysctl及强制临时端口 PASS |
| Topology | 复用 P01.01 双向1514B exact、TAP fd生命周期、netns清理 PASS；netem10ms/TBF10Mbit配置与删除 PASS |
| 父netns | sysctl unchanged，两次W01及两次W02均确认 |
| 冻结候选 | 原Artifact16862224379，ZIP/manifest/ELF42656B/hash/help均通过 |
| W02 | PermissionError errno13，未启动Adapter，不作业务判定 |
| 证据Artifact | 16868179076，7027B，SHA256 2ebdf9670d8c42afe1a95df7464f7c1576dce1fc97436c4115c73ad9e59be6f5（Actions日志，未独立下载） |

仅amd64、实际Runner环境准入，未覆盖时延/限速精度、跨架构、长期稳定性。无需重新建设Incus常驻容器。
