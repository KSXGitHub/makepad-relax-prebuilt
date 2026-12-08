#!/usr/bin/env bash
# shellcheck source-path=SCRIPTDIR
# Build the relax binary and assemble it with its std sources into build/relax.
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/lib/tool.bash"

tool build_relax "$@"
