#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# dupleecat-find ve dupleecat-find-gui .deb paketlerini bir Debian konteynerinde derler.
# Usage:   packaging/build-deb.sh [image]   (default: docker.io/library/debian:stable)
# Output:  dist/*.deb
set -eu

here="$(cd "$(dirname "$0")/.." && pwd)"
image="${1:-docker.io/library/debian:stable}"
version="$(sed -n 's/^Version:[[:space:]]*//p' "$here/packaging/dupleecat-find.spec")"
clver="$(sed -n '1s/^[^(]*(\([^)]*\)).*/\1/p' "$here/packaging/debian/changelog")"
if [ "$version" != "$clver" ]; then
    echo "Version mismatch: spec=$version, debian/changelog=$clver" >&2
    exit 1
fi

engine="$(command -v podman || command -v docker || true)"
if [ -z "$engine" ]; then
    echo "podman or docker not found." >&2
    exit 1
fi

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
src="$work/dupleecat-find-$version"
mkdir -p "$src/icons"
cd "$here"
cp LICENSE dupleecat_find.py dupleecat_i18n.py gui.py test_dupleecat_find.py dupleecat-find.desktop "$src/"
cp icons/dupleecat-find.svg icons/dupleecat-find-*.png "$src/icons/"
cp -r packaging/debian "$src/debian"

# Give files created as root by docker back to the user
# (with rootless podman the container root already is the user).
fix_owner=""
case "$engine" in
    *docker) fix_owner="chown -R $(id -u):$(id -g) /work" ;;
esac

"$engine" run --rm --network=host -v "$work:/work:Z" "$image" sh -euc "
    apt-get update -qq
    DEBIAN_FRONTEND=noninteractive apt-get install -y -qq build-essential debhelper dh-python \
        desktop-file-utils python3 >/dev/null
    cd /work/dupleecat-find-$version
    dpkg-buildpackage -us -uc -b
    $fix_owner
"

mkdir -p "$here/dist"
cp "$work"/*.deb "$here/dist/"
echo
echo "Packages:"
ls -1 "$here/dist/"*"_${version}_"*.deb
