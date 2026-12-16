#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# dupleecat-find ve dupleecat-find-gui Arch paketlerini (.pkg.tar.zst) derler.
# Uses the host's makepkg if available, otherwise an Arch container (podman/docker).
#
# Usage:   packaging/build-arch.sh [image]   (default: docker.io/library/archlinux:latest)
# Output:  dist/*.pkg.tar.zst
set -eu

here="$(cd "$(dirname "$0")/.." && pwd)"
image="${1:-docker.io/library/archlinux:latest}"
version="$(sed -n 's/^Version:[[:space:]]*//p' "$here/packaging/dupleecat-find.spec")"
pkgver="$(sed -n 's/^pkgver=//p' "$here/packaging/arch/PKGBUILD")"
if [ "$version" != "$pkgver" ]; then
    echo "Version mismatch: spec=$version, PKGBUILD=$pkgver" >&2
    exit 1
fi

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

# Source archive: only the files that go into the package or are used by the tests.
tar -C "$here" --transform "s,^,dupleecat-find-$version/," \
    -czf "$work/dupleecat-find-$version.tar.gz" \
    LICENSE dupleecat_find.py dupleecat_i18n.py gui.py test_dupleecat_find.py dupleecat-find.desktop \
    icons/dupleecat-find.svg icons/dupleecat-find-*.png
cp "$here/packaging/arch/PKGBUILD" "$work/PKGBUILD"

if [ "$(id -u)" -ne 0 ] && command -v makepkg >/dev/null 2>&1; then
    # On the host, the makedepends (desktop-file-utils, python) must be installed already.
    (cd "$work" && PKGDEST="$work/out" makepkg -f --noconfirm)
else
    engine="$(command -v podman || command -v docker || true)"
    if [ -z "$engine" ]; then
        echo "makepkg, podman or docker not found." >&2
        exit 1
    fi
    # makepkg refuses to run as root: create a temporary user in the container.
    chmod 777 "$work"
    "$engine" run --rm --network=host -v "$work:/work:Z" "$image" sh -euc "
        pacman -Syu --noconfirm --needed base-devel python desktop-file-utils sudo >/dev/null
        useradd -m builder
        echo 'builder ALL=(ALL) NOPASSWD: ALL' > /etc/sudoers.d/builder
        su builder -c 'cd /work && PKGDEST=/work/out makepkg -f --syncdeps --noconfirm'
        chmod -R a+rwX /work
    "
fi

mkdir -p "$here/dist"
cp "$work"/out/*.pkg.tar.zst "$here/dist/"
echo
echo "Packages:"
ls -1 "$here/dist/"*"-$version-"*.pkg.tar.zst
