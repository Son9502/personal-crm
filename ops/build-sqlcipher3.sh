#!/usr/bin/env bash
# Build the sqlcipher3 Python module on macOS without Homebrew or OpenSSL.
#
# sqlcipher3 ships SQLCipher's source and links OpenSSL by default. This builds it
# against Apple's CommonCrypto (Security.framework) instead, which every Mac has.
# The wheel lands in ~/.local/sqlcipher/wheels, so recreating .venv is just:
#   uv pip install --python .venv/bin/python ~/.local/sqlcipher/wheels/sqlcipher3-*.whl
#
# Usage: ops/build-sqlcipher3.sh [python version, default 3.12]
# Needs: Xcode Command Line Tools (clang) and uv.
set -euo pipefail

VERSION=0.6.5
SHA256=368a77f1bc8f6a5b88a7b0774bcf681dc8127511948727a359223629efd9d634
URL="https://files.pythonhosted.org/packages/8b/89/6f67a4ea4e837f32b837808665c03b9caca82b3df699c870676b362d6df5/sqlcipher3-${VERSION}.tar.gz"
PYTHON="${1:-3.12}"
OUT="$HOME/.local/sqlcipher/wheels"

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

curl -sSfL -o "$work/sdist.tar.gz" "$URL"
echo "$SHA256  $work/sdist.tar.gz" | shasum -a 256 -c -
tar xzf "$work/sdist.tar.gz" -C "$work"
src="$work/sqlcipher3-${VERSION}"

# Switch the crypto provider from OpenSSL to CommonCrypto.
python3 - "$src/setup.py" <<'PY'
import sys
from pathlib import Path

p = Path(sys.argv[1])
t = p.read_text()
link_old = "extra_link_args.extend(['-lm', '-lcrypto'])"
link_new = "extra_link_args.extend(['-lm', '-framework', 'Security', '-framework', 'CoreFoundation'])"
codec = "        ('SQLITE_HAS_CODEC', '1'),"
if t.count(link_old) != 1 or t.count(codec) != 1:
    sys.exit("setup.py changed upstream; update this script for the new version")
p.write_text(t.replace(link_old, link_new).replace(codec, codec + "\n        ('SQLCIPHER_CRYPTO_CC', '1'),"))
PY

mkdir -p "$OUT"
uv build --wheel --python "$PYTHON" --out-dir "$OUT" "$src"
echo "Built into $OUT:"
ls "$OUT"
