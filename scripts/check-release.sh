#!/usr/bin/env bash
# Test the exact Git index and a clean compiler. No remote writes or commits.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ $(git rev-parse --show-toplevel 2>/dev/null || true) != "$PWD" ]]; then
    echo 'Initialize Git in klin-ml and stage the files to check first.' >&2
    exit 1
fi
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
mkdir "$work/klin-ml"
git checkout-index --all --prefix="$work/klin-ml/"
revision=$(cat "$work/klin-ml/klin-compiler.rev")
[[ "$revision" =~ ^[0-9a-f]{40}$ ]] || { echo 'Expected a full compiler commit ID.' >&2; exit 1; }
case "$#" in
    0) mode=public ;;
    1) mode=$1 ;;
    *) echo 'Use no argument, --local or --pin-public-head.' >&2; exit 1 ;;
esac
case "$mode" in
    --local)
        mkdir "$work/klin"
        git -C ../klin archive "$revision" | tar -x -C "$work/klin"
        ;;
    public|--pin-public-head)
        GIT_TERMINAL_PROMPT=0 git -c credential.helper= clone -q --no-checkout \
            https://github.com/vukovicvl/klin-lang.git "$work/klin"
        if [[ "$mode" == --pin-public-head ]]; then
            revision=$(git -C "$work/klin" rev-parse HEAD)
        fi
        git -C "$work/klin" checkout --detach "$revision"
        ;;
    *) echo 'Use no argument, --local or --pin-public-head.' >&2; exit 1 ;;
esac
(
    cd "$work/klin-ml"
    sha256sum -c models/SHA256SUMS
    make -j2 test
    make recovery-evaluate
    make community-train
    sha256sum -c models/SHA256SUMS
)
if [[ "$mode" == --pin-public-head ]]; then
    printf '%s\n' "$revision" >klin-compiler.rev
    echo 'The public compiler passed. Review and stage klin-compiler.rev before committing.'
fi
echo "PASS staged Klin ML files with compiler $revision ($mode)"
