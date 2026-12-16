# Sourced by run.sh after entering its private scratch directory.
reject_trace() {
    if printf '%s\n' "$1" | "$bin/trace" >out 2>err; then
        echo "Unexpected success for $1" >&2
        exit 1
    fi
    grep -q "$2" err
}

test_routes() {
    for mode in "$bin/debug" "$bin"; do
        "$mode/tests/routes"
        "$mode/tests/route_gradient"
    done

    query='1 31845672 53278146'
    reject_trace "$query" 'Missing or invalid'
    printf 'keep v1 intact\n' >models/ports-v1.bin
    "$bin/train_routes"
    grep -qx 'keep v1 intact' models/ports-v1.bin
    "$bin/evaluate_routes" >metrics
    cat metrics
    awk '/^test / {
        split($2,d,"=")
        split($3,c,"=")
        split($4,n,"=")
        split($7,a,/[=\/]/)
        split($8,b,/[=\/]/)
        if (n[2] == 1024 && c[2] >= 0.95*n[2] && a[3]>0 && b[3]>0 &&
            a[2] >= 0.95*a[3] && b[2] >= 0.95*b[3]) passed[d[2]]=1
    } END {exit !(passed[2] && passed[4] && passed[8])}' metrics

    printf '%s\n' "$query" | "$bin/trace" >out
    grep -qx 'model=1 -> 3 -> 2' out
    grep -qx 'verified=yes status=connected output=2' out
    printf '1 31845672 53-78146 87654321\n' | "$bin/trace" >out
    grep -qx 'model=1 -> 3 -> -' out
    grep -qx 'verified=yes status=open splice=2' out
    printf '8 1234567- --------\n' | "$bin/trace" >out
    grep -qx 'verified=yes status=open splice=1' out
    reject_trace "$query 2" 'Expected'
    reject_trace '1 31845672 11234567' 'Expected'

    file=models/routes-v2.bin
    cp "$file" saved
    printf 'KLINML-PORTS-v1\n' | dd of="$file" conv=notrunc status=none
    reject_trace "$query" 'Missing or invalid'
    cp saved "$file"
    printf 'corruption' | dd of="$file" seek=100 bs=1 conv=notrunc status=none
    reject_trace "$query" 'Missing or invalid'
    echo 'PASS held-out paths at depths 2, 4, 8 and route CLI'
}
