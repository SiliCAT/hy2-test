# L02.03 R01 观测故障与独立预检 v0.1

日期 2026-12-09。用户提交控制台记录；harness 9ad46801e6f64e3042e9de485f7dd68f250d363b；runner SHA256 62f8e48f04beb3efcb857fe7864d9883be2c7049cca913b0fea93101a981fa3c；Adapter SHA256 77f5edea27d39a9bcafc7117e91151ae87d165179600e82e9c4a081bdfcd440b；HY2 SHA256 eb4d9a6a29a04a6c6324d7e557db37f8b59a1d634df8afedf7e2ce4e2d8e587c。Bash/Python语法、ZIP及冻结产物校验PASS。10/30/60s参数不变。

## R01

四 namespace、HY2 client/server/QUIC、monitor 启动成功；ip tuntap add 及 attach 拓扑命令未报错。首个 persistent_snapshot 调用 ip tuntap show 输出 stderr: fopen /sys/class/net/tap0/tun_flags: No such file or directory；stdout 为空，runner 误报 RuntimeError('TAP is not persistent: ')。未启动 Adapter，未有 UDP request，T01–T10 未完成。server/client/monitor exit0，四 namespace 与 guest delivery cleanup PASS，runner/delivery exit1。归类为观测失败而非持久 TAP 或 Adapter 功能失败。

## 独立预检

目标 pve:hy2-test，iproute2-6.15.0 libbpf 1.5.0。新建临时 netns（仅 nsenter --net，不切 mount ns），ip tuntap add dev tap0 mode tap，设置 MTU1500/up，无 Adapter。ip tuntap show 复现同样 sysfs 错误。ip -details -json link show dev tap0 返回：

```json
{
  "ifindex": 2,
  "ifname": "tap0",
  "flags": ["NO-CARRIER", "BROADCAST", "MULTICAST", "UP"],
  "mtu": 1500,
  "operstate": "DOWN",
  "address": "fa:a7:fb:10:b8:d0",
  "linkinfo": {
    "info_kind": "tun",
    "info_data": {
      "type": "tap",
      "pi": false,
      "vnet_hdr": false,
      "multi_queue": false,
      "persist": true
    }
  }
}
```

以上为完整输出中的相关字段摘录。随后 ip tuntap del dev tap0 mode tap，ip -json link show 仅余 lo，Probe complete。临时 namespace 由 EXIT trap 删除，输出未独立列出 trap 后检查。证实设备可以独立创建、无 fd 时仍存在（管理 UP 而运行 DOWN/NO-CARRIER）、由系统显式删除。尚未验证 Adapter 接入及退出后的属性保持，不能替代完整 L02.03。

## 修订边界

R02 改 persistent_snapshot 使用同一目标 netns 的详细 Netlink JSON；区分缺失/非布尔持久性属性与明确 persist=false，记录 linkinfo 全部属性。继续要求原 ifindex/MAC/MTU/master/bridge/ports、接入 LOWER_UP 等判据，脱离后 carrier 只观测。冻结 Adapter、HY2、交付脚本与实验顺序不变。待完整回归。