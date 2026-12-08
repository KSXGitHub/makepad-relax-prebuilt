#!/usr/bin/env bash
# shellcheck source-path=SCRIPTDIR
# Pin another upstream commit, and write the pkgver that names it.
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/lib/tool.bash"

tool bump "$@"
