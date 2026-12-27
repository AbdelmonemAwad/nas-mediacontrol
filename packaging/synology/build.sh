#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
# Makes the package for Synology DSM 7.2 on x86_64: dist/NAS-MediaControl-<version>-x86_64.spk
#
#   packaging/synology/build.sh [folder for what is downloaded]
#
# It needs Linux (the bundled Python has symbolic links), tar, curl, coreutils and python3. An .spk is a plain tar
# archive with package.tgz inside: what is in package.tgz becomes target/, everything else is for DSM itself.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
downloads=${1:-$root/build/downloads}
name=LibraryDesk

# One Python, named by its release and checked against its sum. A newer one means changing these values and the sums of
# the licence texts below.
python=3.13.18
release=20261215
python_sum=ff74eb4cbfedf13968cb04545b4626bbcd1c05bf976f7dbaa625cb5143ef44b7
python_url="https://github.com/astral-sh/python-build-standalone/releases/download/$release/cpython-$python%2B$release-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz"
# The licences of Python and of each library that is in it, as they were when it was built.
licences="
78b12c3a81360b357002334f0e70ea0e92eebf7a9b358805c03c48484945f3bb python https://raw.githubusercontent.com/python/cpython/v$python/LICENSE
952ac05720d7f1dcb63589b35eb0931b1442eb250230a4ad31198eddf0ad6abc python-parts https://raw.githubusercontent.com/python/cpython/v$python/Doc/license.rst"
while read -r sum what; do
    licences="$licences
$sum $what https://raw.githubusercontent.com/astral-sh/python-build-standalone/$release/LICENSE.$what.txt"
done << END
1f38bbc7caacafd65169276d759c0d88c991b753b643ce35d0e45ea1971dd441 bzip2
122f2c27000472a201d337b9b31f7eb2b52d091b02857061a8880371612d9534 expat
deaf3a42effb551a5b140fa9afefed183a27f1341c6d1bf430d106a5e6931fc0 libffi
9a4062de0a2c388a98cf35a35d348b62fa97c838a71c3c28ee1a2d7d0a565b02 liblzma
122ee1f7e258f2c3c0e538a75c037684f420454bf3850ddc74ce750bbf5fe86b libuuid
669512af7219f58be03a398766d7c9da11a3b3df9d3f05cb74c5ceca25c8da3b mpdecimal
7d5450cb2d142651b8afa315b5f238efc805dad827d91ba367d8516bc9d49e7a openssl-3
38bef3d28b24f145ea293bd3b6eb4b20396982abc8303128fb493986ea5bc719 sqlite
e32ff4e00d9d94930537635291da39e7e612703334bf6fde8c7f1686fe8a45a2 zlib
END
# What the app has no use for: the graphical toolkit, the installed pip, tests, headers, a second copy of the interpreter,
# and what is for a terminal. The pip that lies in ensurepip as one file stays: it gets the packages of the projects that
# are set up inside the app. Berkeley DB (_dbm) has to stay out: its licence asks for more than this package gives.
set -f
leave_out=(include share bin/idle* bin/pip* bin/pydoc* bin/*-config bin/python lib/libtcl* lib/libtk* lib/libpython* lib/tcl* lib/tk* lib/itcl* lib/thread* lib/pkgconfig
    lib/libncurses*
    lib/python3.*/{idlelib,tkinter,turtledemo,turtle.py,test,curses,config-*} lib/python3.*/site-packages/* lib/python3.*/lib-dynload/{_tkinter,_dbm,_curses,readline,_xxtestfuzz,xxsubtype}*)
mapfile -t leave_out < <(printf -- '--exclude=python/%s\n' "${leave_out[@]}")
set +f

fetch() {   # <address> <file> <sha256>
    if [ ! -s "$2" ]; then curl -fsSL --retry 8 --retry-max-time 420 -o "$2.part" "$1" && mv "$2.part" "$2"; fi
    echo "$3  $2" | sha256sum -c --quiet -
}

# DSM takes a package only when the number after the dash is higher than that of the one it has.
version=$(cd "$root" && python3 -B -c 'import mediacontrol as d; print(f"{d.__version__}-{d.BUILD:04d}")')
stamp=${SOURCE_DATE_EPOCH:-$(git -C "$root" log -1 --format=%ct 2> /dev/null || echo 0)}
pack() { GZIP=-n tar --sort=name --owner=0 --group=0 --numeric-owner --mtime="@$stamp" "$@"; }   # the same source gives the same file

mkdir -p "$downloads" "$root/build" "$root/dist"
work=$(mktemp -d)
trap 'rm -rf "${work:?}"' EXIT
target=$work/target spk=$work/spk
mkdir -p "$target/app" "$target/doc/licences" "$target/ui/images" "$target/conf" "$spk"
fetch "$python_url" "$downloads/python-$python-$release.tar.gz" "$python_sum"
while read -r sum what address; do
    [ -n "$sum" ] || continue
    fetch "$address" "$downloads/licence-$release-$what.txt" "$sum"
    cp "$downloads/licence-$release-$what.txt" "$target/doc/licences/$what.txt"
done <<< "$licences"

# ---- target/
tar -xzf "$downloads/python-$python-$release.tar.gz" -C "$target" --exclude=__pycache__ "${leave_out[@]}"
tar -C "$root" --exclude=__pycache__ -cf - library_check mediacontrol | tar -C "$target/app" -xf -
cp "$root/LICENSE" "$root/README.md" "$target/doc/"
cp "$root/mediacontrol/static/font-LICENSE.txt" "$target/doc/licences/ibm-plex.txt"
sed "s/@PYTHON@/$python/; s/@RELEASE@/$release/" "$here/THIRD-PARTY.txt" > "$target/doc/THIRD-PARTY.txt"
# DSM looks for the icon on its desktop and for the port under target/, and reads conf/ in the archive as well.
cp "$here/ui/config" "$target/ui/"
cp "$here"/icons/mediacontrol_*.png "$target/ui/images/"
cp "$here/conf/library-desk.sc" "$target/conf/"
chmod -R u=rwX,go=rX "$target"

# ---- the archive
pack -C "$target" -czf "$spk/package.tgz" .
cp -r "$here/scripts" "$here/conf" "$spk/"
sed -i 's/\r$//' "$spk"/scripts/*
chmod 755 "$spk"/scripts "$spk"/scripts/* "$spk"/conf
chmod 644 "$spk"/conf/*
cp "$here/icons/mediacontrol_64.png" "$spk/PACKAGE_ICON.PNG"
cp "$here/icons/mediacontrol_256.png" "$spk/PACKAGE_ICON_256.PNG"
{
    cat << END
package="$name"
version="$version"
os_min_ver="7.2-64561"
arch="x86_64"
displayname="NAS MediaControl"
description="One page for the films, series and music on your NAS: finds what is incomplete or only dubbed, shows what is missing and what is waiting, controls Plex, Radarr, Sonarr, Lidarr and Transmission, and sets up and runs further tools. Nothing in them changes before you press a button."
END
    cat "$here"/i18n/INFO.*   # the same in the other languages of the page; DSM takes the line with its own code, or the one without
    cat << END
maintainer="Abdelmonem Awad"
maintainer_url="https://github.com/AbdelmonemAwad/nas-mediacontrol"
support_url="https://github.com/AbdelmonemAwad/nas-mediacontrol/issues"
thirdparty="yes"
startable="yes"
ctl_stop="yes"
silent_install="yes"
silent_upgrade="yes"
silent_uninstall="yes"
install_dep_packages=""
dsmuidir="ui"
dsmappname="SYNO.SDS._ThirdParty.App.LibraryDesk"
adminprotocol="http"
adminport="8780"
adminurl="/"
checksum="$(md5sum "$spk/package.tgz" | cut -d ' ' -f 1)"
extractsize="$(du -sk "$target" | cut -f 1)"
END
} | sed 's/\r$//' > "$spk/INFO"
chmod 644 "$spk"/INFO "$spk"/*.PNG "$spk"/package.tgz
out=$root/dist/NAS-MediaControl-$version-x86_64.spk
pack -C "$spk" -cf "$out" INFO package.tgz scripts conf PACKAGE_ICON.PNG PACKAGE_ICON_256.PNG
echo "$out"
(cd "$root/dist" && sha256sum "${out##*/}" | tee "${out##*/}.sha256")
