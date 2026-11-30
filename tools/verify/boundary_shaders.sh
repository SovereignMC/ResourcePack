#!/usr/bin/env bash
# Compiles the SovereignBoundaries wall shaders (all client versions, all define variants)
# against each client's own include files with glslangValidator (1.21 - 26.2) and glslc
# (26.3, Vulkan 1.2), and fails when the committed files differ from the generator output.
#
# Usage: tools/verify/boundary_shaders.sh [extra boundary_shaders.py --check args]
#   e.g. --includes 1.21.8=/path/to/shaders/include --includes 26.2=/path/to/26.2.jar --strict
# Client jars default to ~/.minecraft/versions/<v>/<v>.jar; a version without one is skipped.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.."

gen=tools/generate/boundaries/boundary_shaders.py
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT

# committed files must be the generator's output
for d in . format_84 format_88 format_97; do mkdir -p "$tmp/gen/$d"; done
python3 -I "$gen" --root "$tmp/gen" >/dev/null
stale=0
while IFS= read -r f; do
    rel=${f#"$tmp/gen/"}
    if ! cmp -s "$f" "$rel"; then
        echo "boundary-shaders: $rel is stale; rerun python3 -I $gen" >&2
        stale=1
    fi
done < <(find "$tmp/gen" -type f)
[[ $stale == 0 ]] || exit 1

exec python3 -I "$gen" --check "$@"
