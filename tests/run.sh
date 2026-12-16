#!/bin/sh
set -eu

bin=$(cd "$1" && pwd)
scripts=$(cd "$(dirname "$0")" && pwd)
scratch=$(mktemp -d "$bin/run-XXXXXXXX")
trap 'rm -rf "$scratch"' EXIT
cd "$scratch"
mkdir models

case "$2" in
    benchmark|routes-benchmark)
        suffix=
        if [ "$2" = routes-benchmark ]; then suffix=_routes; fi
        /usr/bin/time -f 'train_wall_s=%e train_peak_rss_kib=%M' "$bin/train$suffix"
        /usr/bin/time -f 'test_wall_s=%e test_peak_rss_kib=%M' "$bin/evaluate$suffix"
        exit 0
        ;;
    routes-test)
        . "$scripts/routes.sh"
        test_routes
        exit 0
        ;;
    test) ;;
    *) exit 1 ;;
esac

reject_query() {
    if printf '%s\n' "$1" | "$bin/predict" >out 2>err; then
        echo "Unexpected success for $1" >&2
        exit 1
    fi
    grep -q "$2" err
}

for mode in "$bin/debug" "$bin"; do
    "$mode/tests/unit"
    "$mode/tests/gradient"
    "$mode/tests/weights"
    rm models/ports-v1.bin
done

query='A 3 B 1 C 4 D 2 port B'
reject_query "$query" 'Missing or invalid'
"$bin/train"
"$bin/evaluate" >metrics
cat metrics
awk '/^test / {
    split($2,correct,"=")
    split($3,total,"=")
    if (total[2] == 1536 && correct[2] >= 0.95 * total[2]) passed = 1
} END {exit !passed}' metrics

answer=$(printf '%s\n' "$query" | "$bin/predict")
echo "$answer" | grep '^port=1 '
reject_query "$query 1" 'Expected'
reject_query 'A 3 B 3 C 4 D 2 port B' 'Expected'

file=models/ports-v1.bin
cp "$file" saved
printf 'Z' | dd of="$file" conv=notrunc status=none
reject_query "$query" 'Missing or invalid'
head -c 128 saved >"$file"
reject_query "$query" 'Missing or invalid'
cat saved saved >"$file"
reject_query "$query" 'Missing or invalid'
cp saved "$file"
printf 'corruption' | dd of="$file" seek=100 bs=1 conv=notrunc status=none
reject_query "$query" 'Missing or invalid'
echo 'PASS training, held-out accuracy, CLI and corrupt model handling'
