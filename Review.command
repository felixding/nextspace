#!/bin/bash
set -euo pipefail
export NEXTSPACE_CHECKOUT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
exec /bin/bash "$NEXTSPACE_CHECKOUT/Tests/Lima/Review.command" "$@"
