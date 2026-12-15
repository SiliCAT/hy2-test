# P07 L04.00 独立实例基础环境准入 v0.1

2026-12-15；判定：PASS（基础环境与冻结二进制准入）。接续 [L04 断点](../../docs/p07-l04-resume.md)，原分支基线 6cea313cf1a33ae7a33f7b01bd2b0ac3da1cb941。用户已部署两个独立的非特权 Incus 容器，未修改原 Adapter 或 HY2。

## 验收证据

用户提供控制台文本副本，12484 B，SHA256 `f87a83bf67dff08a3ac85deb877a5a6738e03ae26504249386eb92039565fe29`。此为附件字节校验，不是 tee 原始日志；公开仓库不保存全文、实际管理网络地址及 MAC。

| 项目 | Client | Server |
|---|---|---|
| cloud-init | done，无错误，无需重启 | 同左 |
| 系统 | Debian 13.8 / amd64 / 6.12.118+deb13-amd64 | 同左 |
| PID1 / systemd | systemd 257.13，running，0 failed units | 同左 |
| Python | 3.13.5 | 同左 |
| 权限 | 容器内 root，UID 0 映射到宿主非零 UID | 同左 |
| TUN | 字符设备 10:200，0666 | 同左 |
| 管理与 underlay | 两独立接口，默认路由在管理接口；对端路由在 underlay | 同左 |
| MTU | 管理 1500，underlay 1350 | 同左 |
| 普通 IPv4 Ping | 3/3，平均 0.062 ms | 3/3，平均 0.056 ms |
| DF Ping 1322 B payload | 3/3，平均 0.050 ms | 3/3，平均 0.043 ms |
| 临时 Persistent TAP | 创建、Netlink 校验、删除 PASS / RC0 | 同左 |

TAP 观测：type=tap、persist=true、pi=false、vnet_hdr=false、multi_queue=false、MTU1500。两端实际 UTC 时钟正常，cloud-init 1970 last_update 不代表当前时钟异常。工具 ip/ping/python3/openssl/tcpdump/socat/jq/curl/systemctl 均存在。无需为已测功能新增特权或设备映射。普通服务用户接入及 Bridge 创建尚未验证。

## 构建基线

原 P00 Artifact 16258009559 ZIP 在原 /tmp 路径缺失；用户基础设施工作区保留原 hysteria-linux-amd64，SHA256 `eb4d9a6a29a04a6c6324d7e557db37f8b59a1d634df8afedf7e2ce4e2d8e587c`，与 L03 冻结值完全一致。允许以此二进制继续，不重编译；部署到两端时再校验实际文件。未复核整个 ZIP 或重新下载。

## 范围与下一步

L04.00 基础环境收尾。尚未部署正式 Overlay、HY2/TLS 或 Adapter，不宣称已通过证书、服务身份、attach-only、自动恢复或 MTU1350 underlay 上的实际 HY2 帧传输。现有 underlay 为共享内网，不将其描述为专用隔离物理网络；后续 Overlay Bridge 不连接管理或 underlay 接口，故障注入限于实验端点，不操作宿主生产桥。

下一步 L04.01.01 比较 Linux 原生网络管理方式；随后再实施 TAP/Bridge 配置、普通服务用户权限及重启重建。保持原 Adapter、原 HY2 和 main 不变。
