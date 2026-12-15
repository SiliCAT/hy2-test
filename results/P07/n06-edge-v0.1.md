# N06.E / W02 边界验收收尾

2026-12-15，执行 commit 0786d6be7b3afcb68396834ad7d0b6d602b93b7b，Run [49520864455](https://github.com/SiliCAT/hy2-test/actions/runs/49520864455)，job152459712348 全步骤 success。W01 core/topology复测通过；W02 candidate/local/collision success。证据 [Artifact16869301948](https://github.com/SiliCAT/hy2-test/actions/runs/49520864455/artifacts/16869301948)，7709B，SHA256 dead6ba6be12a3a400118b7d9756434585f24b5515ffdd8cc6604cdd082762df，9文件，到期2027-01-14。依据实际job日志及Artifact API元数据，未独立下载本次ZIP。历史首轮FAIL保留，第二轮namei证实/home/runner为0750；独立root:root临时目录及ELF 0755、复制后二次hash、hy2-tap help、清理全部通过。原C blob a7da7f6eb34e27a6e6c4a6dfacb4a97953d16aa5、原edge.py blob ecdc0eb7dfdd113e72de3e8f1a61b8d25212ca73 不变。原生42656B SHA256 69c549119dd7ea9f4e9383ca05abae4e53ddabeff8566d33a8a10b7ba5c6a97f，取原N04 Artifact16862224379，未重编译。

| E01 TAP出站 | Client | Server |
|---|---|---|
| bind |37061|19002|
| 1514,1515,2048,4096,1514 B | PASS/reject/reject/reject/PASS | 同左 |
| tx_frames/bytes |2/3028|2/3028|
| rx_frames/bytes |0/0|0/0|
| hello/ack |1/1|1/1|
| invalid |3|3|
| peer_changes/unready_drop |0/0|0/0|

实际AF_PACKET注入与出站观察完整一致；UDP peer收合法帧逐字节一致，超长帧未观察到转发，拒绝计数精确为3，随后合法帧通过。两角色实际exe、非root及零capability检查通过；SIGTERM正常退出0，MTU4096临时Persistent TAP身份保留，最终删除。结合N06.I入站1515/2048/65507B拒绝，1515B缓冲在已测试双方向边界通过。不是任意长度/压力/VLAN支持声明。

E02 强制动态端口自占：隔离netns中range40000..40001，占40001，独立bind(0)探针得到40000；Client安全exit1，bind UDP: Address in use，所有SUMMARY计数0，无TAP_ATTACHED/READY，40000可重新bind。随后占40000作为真实peer，Client实际bind40001，HELLO/ACK各1，READY/DATA_ENABLED，SIGINT exit0，TAP身份保持。16次重试由源码规定，未逐次strace；非所有跨通道端口冲突均自动解决。

E03 Server 19002已占用：exit1，bind UDP: Address in use，全部SUMMARY计数0，无READY，Persistent TAP保留。

E04 Client先启、无本地UDP listener：bind48860，约1s后listener建立，第二次HELLO得到ACK，约10s内建立控制，hello2/ack1，其余计数0，SIGTERM exit0。仅本地UDP模拟，不代表真实HY2服务延迟启动或自动恢复已验收。

两模式分别在新netns执行（内核可复用namespace inode编号），父netns/sysctl不变、临时二进制清理、最终PASS W01 NETWORK LAB ADMISSION与PASS N06.E ALL EDGE CASES。W02/N06.E CLOSED。
