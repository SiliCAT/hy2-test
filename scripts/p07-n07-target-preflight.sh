#!/bin/sh
# N07.04.01 target admission: observations only, no installs, network or sysctl writes.
# Optional argument: exact frozen target ELF. No TAP attach in this phase.
set -eu
export LC_ALL=C
echo '===== N07.04.01 Target inventory ====='
uname -a
test ! -r /etc/os-release || cat /etc/os-release
arch=$(uname -m)
case "$arch" in
    armv5tel|armv5tejl)
        expected=677d6cb42006fc1fd5e70c6ca673fd31cc67897b17fbfaa7860492171200d7cc
        size=37960
        ;;
    aarch64)
        expected=bc000414032bc1f4e27a243bdc05201e39303cf13f08d8ac5089a34e72005dca
        size=67208
        ;;
    *) echo "Unsupported target for this inventory: $arch" >&2; exit 2;;
esac
printf 'arch=%s\n' "$arch"
echo '===== CPU ====='
grep -E '^(model name|Processor|CPU architecture|CPU implementer|CPU part|CPU revision|Features|Hardware|Revision)[[:space:]]*:' /proc/cpuinfo || :
echo '===== Memory ====='
grep -E '^(MemTotal|MemAvailable|SwapTotal|SwapFree):' /proc/meminfo || :
echo '===== TUN and caller ====='
id
if [ -c /dev/net/tun ]; then ls -l /dev/net/tun; else echo 'TUN device missing'; fi
grep -E '^(Uid|Gid|CapPrm|CapEff|CapAmb):' /proc/self/status || :
echo '===== Existing test identity ====='
if command -v getent >/dev/null 2>&1; then getent passwd hy2-tap || :; else grep '^hy2-tap:' /etc/passwd || :; fi
echo '===== Available tools (no installation) ====='
for cmd in bash python3 ip tc unshare nsenter runuser namei install mktemp timeout realpath sha256sum file readelf gzip zcat; do
    if p=$(command -v "$cmd" 2>/dev/null); then printf '%-16s %s\n' "$cmd" "$p"; else printf '%-16s MISSING\n' "$cmd"; fi
done
if command -v ip >/dev/null 2>&1; then ip -V 2>&1 || :; fi
if command -v python3 >/dev/null 2>&1; then
    python3 -c 'import struct,sys,socket,subprocess; print(sys.version); print("pointer_size",struct.calcsize("P"),"byteorder",sys.byteorder,"AF_PACKET",hasattr(socket,"AF_PACKET"))' || :
fi
echo '===== Namespace and kernel config (read only) ====='
ls -l /proc/self/ns/net /proc/self/ns/user 2>/dev/null || :
for p in /proc/sys/net/ipv4/ip_local_port_range /proc/sys/net/ipv4/ip_local_reserved_ports; do
    if [ -r "$p" ]; then printf '%s: ' "$p"; cat "$p"; fi
done
if [ -r /proc/config.gz ] && command -v zcat >/dev/null 2>&1; then
    zcat /proc/config.gz | grep -E '^(CONFIG_(TUN|NET_NS|USER_NS|VETH|BRIDGE|PACKET|KUSER_HELPERS)=|# CONFIG_(TUN|NET_NS|USER_NS|VETH|BRIDGE|PACKET|KUSER_HELPERS) is not set)' || :
elif [ -r "/boot/config-$(uname -r)" ]; then
    grep -E '^(CONFIG_(TUN|NET_NS|USER_NS|VETH|BRIDGE|PACKET|KUSER_HELPERS)=|# CONFIG_(TUN|NET_NS|USER_NS|VETH|BRIDGE|PACKET|KUSER_HELPERS) is not set)' "/boot/config-$(uname -r)" || :
else
    echo 'Kernel config unavailable'
fi
if [ "$#" -gt 1 ]; then echo 'Usage: sh p07-n07-target-preflight.sh [candidate-binary]' >&2; exit 2; fi
if [ "$#" -eq 1 ]; then
    bin=$1
    echo '===== Frozen candidate identity and native CLI ====='
    test -f "$bin"
    test -x "$bin"
    test "$(wc -c < "$bin" | tr -d '[:space:]')" = "$size"
    actual=$(sha256sum "$bin")
    test "${actual%% *}" = "$expected"
    printf '%s\n' "$actual"
    case "$bin" in */*) ;; *) bin=./$bin;; esac
    if command -v file >/dev/null 2>&1; then file "$bin"; fi
    if command -v readelf >/dev/null 2>&1; then readelf -h -A "$bin"; fi
    rc=0
    "$bin" --help || rc=$?
    test "$rc" = 0
    rc=0
    "$bin" || rc=$?
    test "$rc" = 2
    echo 'PASS: frozen candidate native CLI (no TAP attached)'
else
    echo 'SKIP: no candidate supplied; inventory only'
fi
echo 'DONE: N07.04.01 inventory; no network capability or dataplane PASS implied'
