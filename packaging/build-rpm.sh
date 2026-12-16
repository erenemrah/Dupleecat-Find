#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# dupleecat-find ve dupleecat-find-gui RPM paketlerini bir Fedora konteynerinde derler.
# Ana sistemde rpmbuild gerekmez; podman (ya da docker) yeterli.
#
# Usage:   packaging/build-rpm.sh [image]
#          (default image: registry.fedoraproject.org/fedora:latest)
# Output:  dist/*.noarch.rpm and dist/*.src.rpm
set -eu

here="$(cd "$(dirname "$0")/.." && pwd)"
spec="$here/packaging/dupleecat-find.spec"
image="${1:-registry.fedoraproject.org/fedora:latest}"
version="$(sed -n 's/^Version:[[:space:]]*//p' "$spec")"

engine="$(command -v podman || command -v docker || true)"
if [ -z "$engine" ]; then
    echo "podman or docker not found." >&2
    exit 1
fi

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/SOURCES"

# Source archive: only the files that go into the package or are used by the tests.
tar -C "$here" --transform "s,^,dupleecat-find-$version/," \
    -czf "$work/SOURCES/dupleecat-find-$version.tar.gz" \
    LICENSE dupleecat_find.py dupleecat_i18n.py gui.py test_dupleecat_find.py dupleecat-find.desktop \
    icons/dupleecat-find.svg icons/dupleecat-find-*.png
cp "$spec" "$work/dupleecat-find.spec"

# Give files created as root by docker back to the user
# (with rootless podman the container root already is the user).
fix_owner=""
case "$engine" in
    *docker) fix_owner="chown -R $(id -u):$(id -g) /work" ;;
esac

"$engine" run --rm -v "$work:/work:Z" "$image" sh -euc "
    dnf -y -q install rpm-build
    dnf -y -q builddep /work/dupleecat-find.spec
    rpmbuild -ba --define '_topdir /work' /work/dupleecat-find.spec
    $fix_owner
"

mkdir -p "$here/dist"
cp "$work"/RPMS/noarch/*.rpm "$work"/SRPMS/*.src.rpm "$here/dist/"
echo
echo "Packages:"
ls -1 "$here/dist/"*"-$version-"*.rpm
