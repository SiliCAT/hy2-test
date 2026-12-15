#!/usr/bin/env bash
# Install official binary alongside the frozen research binary, then test 3 pairs.
set -Eeuo pipefail
trap 'rc=$?; printf "FAIL: line %s RC=%s: %s\n" "$LINENO" "$rc" "$BASH_COMMAND" >&2' ERR
A=${DTQ_CLIENT:?set DTQ_CLIENT}
B=${DTQ_SERVER:?set DTQ_SERVER}
: "${DTQ_UNDERLAY_CLIENT:?set DTQ_UNDERLAY_CLIENT}" "${DTQ_UNDERLAY_SERVER:?set DTQ_UNDERLAY_SERVER}"
export DTQ_CLIENT DTQ_SERVER DTQ_UNDERLAY_CLIENT DTQ_UNDERLAY_SERVER
[[ "$A" != "$B" ]] || { echo 'FAIL: instances must differ'; exit 1; }
DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
RUNNER="$DIR/p07-r01-l2-acceptance.sh"
test -f "$RUNNER"
bash -n "$RUNNER"
for cmd in incus curl sha256sum mktemp; do
    command -v "$cmd" >/dev/null || { echo "FAIL: missing $cmd"; exit 1; }
done
SHA=fc25edff9948708cb00a4ff01f3bccde677660aca050133bb1ad46c6860362d2
OLD=eb4d9a6a29a04a6c6324d7e557db37f8b59a1d634df8afedf7e2ce4e2d8e587c
WORK=$(mktemp -d)
trap 'rm -rf -- "$WORK"' EXIT
echo '===== Download pinned official asset ====='
curl -fL --retry 2 --connect-timeout 15 --max-time 180 \
    https://github.com/HyNetworks/hysteria/releases/download/app/v2.14.0/hysteria-linux-amd64 \
    -o "$WORK/hysteria"
printf '%s  %s\n' "$SHA" "$WORK/hysteria" | sha256sum -c -
for host in "$A" "$B"; do
    echo "===== Install side-by-side: $host ====="
    incus exec "$host" -- bash -s -- "$OLD" "$SHA" <<'EOF'
set -euo pipefail
cd /usr/local/libexec/hy2-dtq
printf '%s  hysteria\n' "$1" | sha256sum -c -
if [[ -e hysteria-official-v2.14.0 || -L hysteria-official-v2.14.0 ]]; then
    test -f hysteria-official-v2.14.0 && test ! -L hysteria-official-v2.14.0
    printf '%s  hysteria-official-v2.14.0\n' "$2" | sha256sum -c -
fi
for port in 19000 19001 19002 19003 19100; do
    test -z "$(ss -H -uan "sport = :$port")" || { echo "UDP conflict: $port"; exit 1; }
done
EOF
    remote=$(incus exec "$host" -- mktemp -d /tmp/dtq-r01.XXXXXX)
    if incus file push "$WORK/hysteria" "$host$remote/hysteria" &&
       incus exec "$host" -- bash -s -- "$remote/hysteria" "$SHA" "$OLD" <<'EOF'
set -euo pipefail
cd /usr/local/libexec/hy2-dtq
printf '%s  %s\n' "$2" "$1" | sha256sum -c -
if [[ ! -e hysteria-official-v2.14.0 && ! -L hysteria-official-v2.14.0 ]]; then
    install -o root -g root -m 0755 "$1" hysteria-official-v2.14.0
fi
test ! -L hysteria-official-v2.14.0
printf '%s  hysteria-official-v2.14.0\n%s  hysteria\n' "$2" "$3" | sha256sum -c -
./hysteria-official-v2.14.0 version
EOF
    then
        incus exec "$host" -- rm -rf -- "$remote"
    else
        incus exec "$host" -- rm -rf -- "$remote"
        exit 1
    fi
done
echo '===== R01.01 official client / research server ====='
bash "$RUNNER" official research
echo '===== R01.02 research client / official server ====='
bash "$RUNNER" research official
echo '===== R01.03 official client / official server ====='
bash "$RUNNER" official official
echo 'PASS: R01 ALL THREE COMBINATIONS'
