# dupleecat-find RPM spec (Fedora). To build: packaging/build-rpm.sh
#
# Builds two packages:
#   dupleecat-find      command-line tool (needs only python3)
#   dupleecat-find-gui  PySide6 interface, menu entry and icons

Name:           dupleecat-find
Version:        1.1
Release:        1%{?dist}
# The default (C) texts are English (RPM/rpmlint convention); under a Turkish
# locale rpm/dnf show the "(tr)" and "-l tr" texts.
Summary:        Command-line tool that finds files with identical content
Summary(tr):    İçeriği aynı olan dosyaları bulan komut satırı aracı
License:        GPL-3.0-or-later
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch

BuildRequires:  python3-devel
BuildRequires:  desktop-file-utils

# Fedora's default is "-sP"; -P does not put the script directory on sys.path
# and breaks the "import dupleecat_find" line in gui.py. Only -s is used.
%global py3_shebang_flags s

%description
Dupleecat Find finds files with byte-identical content and lists them grouped,
largest reclaimable space first. Candidates are narrowed by size, partial
hash and full BLAKE2b hash, with optional byte-by-byte verification.
Symbolic links are not followed and hard links are not reported as
duplicates.
Output can be text, JSON or NUL-separated.

%description -l tr
Dupleecat Find, içeriği birebir aynı olan dosyaları bulur ve en çok yer
kazandıracak gruplar başta olmak üzere listeler. Boyut, kısmi özet ve tam
BLAKE2b özeti aşamalarıyla adayları eler; isteğe bağlı olarak bayt bayt
doğrulama yapar. Sembolik bağlantıları izlemez, sabit bağlantıları
(hardlink) kopya saymaz. Metin, JSON ve NUL ayraçlı çıktı verebilir.

%package gui
Summary:        Qt (PySide6) graphical interface for Dupleecat Find
Summary(tr):    Dupleecat Find için Qt (PySide6) grafik arayüzü
Requires:       %{name} = %{version}-%{release}
Requires:       python3-pyside6
Requires:       hicolor-icon-theme

%description gui
PySide6 front end for the Dupleecat Find engine: shows results grouped, opens
files and moves selected copies to the trash.

%description -l tr gui
Dupleecat Find tarama motorunun PySide6 arayüzü: sonuçları gruplar hâlinde
gösterir, dosyaları açar ve seçilen kopyaları çöp kutusuna taşır.


%prep
%autosetup
# File managers add "#!/usr/bin/env xdg-open" to a .desktop file marked as
# "trusted"; the copy in the system menu does not need it.
sed -i '1{/^#!/d}' dupleecat-find.desktop


%build
# Nothing to build (pure Python).


%install
install -d %{buildroot}%{_datadir}/%{name} %{buildroot}%{_bindir}
install -pm755 dupleecat_find.py gui.py %{buildroot}%{_datadir}/%{name}/
install -pm644 dupleecat_i18n.py %{buildroot}%{_datadir}/%{name}/
# "#!/usr/bin/env python3" → "#!/usr/bin/python3 -s" (bkz. py3_shebang_flags)
%py3_shebang_fix %{buildroot}%{_datadir}/%{name}
%py_byte_compile %{python3} %{buildroot}%{_datadir}/%{name}

# Python resolves the symlink and puts the script's real directory on sys.path,
# so gui.py finds the engine with "import dupleecat_find".
ln -s ../share/%{name}/dupleecat_find.py %{buildroot}%{_bindir}/dupleecat-find
ln -s ../share/%{name}/gui.py %{buildroot}%{_bindir}/dupleecat-find-gui

desktop-file-install --dir=%{buildroot}%{_datadir}/applications dupleecat-find.desktop
install -Dpm644 icons/dupleecat-find.svg \
    %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/dupleecat-find.svg
for s in 16 24 32 48 64 128 256; do
    install -Dpm644 icons/dupleecat-find-$s.png \
        %{buildroot}%{_datadir}/icons/hicolor/${s}x${s}/apps/dupleecat-find.png
done


%check
desktop-file-validate %{buildroot}%{_datadir}/applications/dupleecat-find.desktop
%{python3} -m unittest -v test_dupleecat_find
# The installed command must work through the symlink.
%{buildroot}%{_bindir}/dupleecat-find --help >/dev/null
# __version__ in the source must equal Version in the spec.
[ "$(%{buildroot}%{_bindir}/dupleecat-find --version)" = "dupleecat-find %{version}" ]
# gui.py imports the engine from the script directory; no -P in the shebang.
head -1 %{buildroot}%{_datadir}/%{name}/gui.py | grep -Eqx '#! ?%{python3} -s'


# dupleecat-find-gui requires the main package with the exact version, so the
# license ships only in the main package.
%files
%license LICENSE
%{_bindir}/dupleecat-find
%dir %{_datadir}/%{name}
%dir %{_datadir}/%{name}/__pycache__
%{_datadir}/%{name}/dupleecat_find.py
%{_datadir}/%{name}/dupleecat_i18n.py
%{_datadir}/%{name}/__pycache__/dupleecat_find.*
%{_datadir}/%{name}/__pycache__/dupleecat_i18n.*

%files gui
%{_bindir}/dupleecat-find-gui
%{_datadir}/%{name}/gui.py
%{_datadir}/%{name}/__pycache__/gui.*
%{_datadir}/applications/dupleecat-find.desktop
%{_datadir}/icons/hicolor/*/apps/dupleecat-find.*


%changelog
* Sun Dec 06 2026 ekinox - 1.1-1
- Show the program version at the bottom right of the GUI window.
- Added -v as a short form of --version in the command line.

* Sun Dec 06 2026 ekinox - 1.0-1
- Project renamed to "Dupleecat Find" (formerly duplicater).
- New icon: a detective cat looking through a magnifier.
- Added --version to the command line and the version number to the window title.
- Packages: dupleecat-find (CLI) and dupleecat-find-gui (PySide6).
- Multi-language support: the interface and the command line follow the system
  language (English, Turkish, German, French, Spanish; dupleecat_i18n.py).
