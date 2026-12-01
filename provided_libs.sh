#!/bin/bash
# provided_libs.sh <dir>: colon-separated names of the shared libraries in <dir> (file names + Linux SONAMEs)
set -eo pipefail
cd "$1"
{
  ls | grep -E '\.(dylib|so)$|\.so\.' || true
  if [ "$(uname)" = Linux ]; then
    for f in *.so*; do readelf -d "$f" 2>/dev/null | sed -n 's/.*(SONAME).*\[\(.*\)\]/\1/p'; done
  fi
} | sort -u | paste -sd: -
