# SPDX-License-Identifier: GPL-3.0-or-later
"""Minimal, dependency-free translation support for Dupleecat Find.

English is the source language: every user-visible string is written in
English in the code and looked up through ``_()``. ``MESSAGES`` maps each
English string to its translations; a missing entry falls back to English.

The language is taken from the environment (``DUPLEECAT_LANG``, then the
usual ``LANGUAGE`` / ``LC_ALL`` / ``LC_MESSAGES`` / ``LANG`` variables).
Strings use named ``{placeholders}`` and are formatted by the caller:
``_("{n} items").format(n=3)``. Avoid plural-dependent wording.

To add a language: add its code to ``LANGUAGES`` and a translation under it
in every ``MESSAGES`` entry (``test_i18n`` checks that nothing is missing).
"""

from __future__ import annotations

import os

LANGUAGES = ("en", "tr", "de", "fr", "es")
_current = "en"


def parse_locale(value: str) -> str | None:
    """'tr_TR.UTF-8@euro' -> 'tr'; unsupported, empty, 'C' and 'POSIX' -> None."""
    code = value.split(".")[0].split("@")[0].split("_")[0].split("-")[0].strip().lower()
    return code if code in LANGUAGES else None


def detect_language(environ=None, extra=()) -> str:
    """Pick the UI language like gettext does, then fall back to ``extra``.

    Order: ``DUPLEECAT_LANG``; the first set one of LC_ALL / LC_MESSAGES / LANG
    (``C``/``POSIX`` means English); ``LANGUAGE`` (colon-separated priority
    list) overrides the locale's language; with no locale variables at all,
    ``extra`` (e.g. Qt's UI languages) is consulted.
    """
    env = os.environ if environ is None else environ
    override = parse_locale(env.get("DUPLEECAT_LANG", ""))
    if override:
        return override
    locale = next((env[v] for v in ("LC_ALL", "LC_MESSAGES", "LANG") if env.get(v)), "")
    if locale.split(".")[0] in ("C", "POSIX"):
        return "en"
    for item in env.get("LANGUAGE", "").split(":"):
        code = parse_locale(item)
        if code:
            return code
    if locale:
        return parse_locale(locale) or "en"
    for item in extra:
        code = parse_locale(str(item))
        if code:
            return code
    return "en"


def set_language(code: str) -> None:
    global _current
    _current = code if code in LANGUAGES else "en"


def get_language() -> str:
    return _current


def _(text: str) -> str:
    if _current == "en":
        return text
    entry = MESSAGES.get(text)
    return entry[_current] if entry else text


# Order of each tuple: (tr, de, fr, es). Keys are the English source strings.
_ORDER = ("tr", "de", "fr", "es")


def _m(en: str, tr: str, de: str, fr: str, es: str) -> tuple[str, dict[str, str]]:
    return en, dict(zip(_ORDER, (tr, de, fr, es)))


MESSAGES: dict[str, dict[str, str]] = dict([
    # ------------------------------------------------------------ engine / CLI
    _m("{path}: could not be read or changed during the scan ({stage})",
       "{path}: okunamadı veya tarama sırasında değişti ({stage})",
       "{path}: konnte nicht gelesen werden oder hat sich während des Scans geändert ({stage})",
       "{path} : illisible ou modifié pendant l'analyse ({stage})",
       "{path}: no se pudo leer o cambió durante el análisis ({stage})"),
    _m("{files} files scanned, candidates with matching size: {candidates}",
       "{files} dosya tarandı, boyutu eşleşen aday: {candidates}",
       "{files} Dateien durchsucht, Kandidaten mit gleicher Größe: {candidates}",
       "{files} fichiers analysés, candidats de même taille : {candidates}",
       "{files} archivos analizados, candidatos del mismo tamaño: {candidates}"),
    _m("candidates after partial hash: {candidates}",
       "kısmi özet sonrası aday: {candidates}",
       "Kandidaten nach Teil-Hash: {candidates}",
       "candidats après le hachage partiel : {candidates}",
       "candidatos tras el hash parcial: {candidates}"),
    _m("duplicate groups after full hash: {groups}",
       "tam özet sonrası kopya grubu: {groups}",
       "Duplikatgruppen nach vollständigem Hash: {groups}",
       "groupes de doublons après le hachage complet : {groups}",
       "grupos de duplicados tras el hash completo: {groups}"),
    _m("[{index}] {count} files × {size}  (wasted: {wasted})",
       "[{index}] {count} dosya × {size}  (boşa giden: {wasted})",
       "[{index}] {count} Dateien × {size}  (verschwendet: {wasted})",
       "[{index}] {count} fichiers × {size}  (gaspillé : {wasted})",
       "[{index}] {count} archivos × {size}  (desperdiciado: {wasted})"),
    _m("Total — groups: {groups}, files: {files}, reclaimable space: {space}",
       "Toplam: {groups} grup, {files} dosya, geri kazanılabilir alan: {space}",
       "Gesamt — Gruppen: {groups}, Dateien: {files}, Einsparpotenzial: {space}",
       "Total — groupes : {groups}, fichiers : {files}, espace récupérable : {space}",
       "Total — grupos: {groups}, archivos: {files}, espacio recuperable: {space}"),
    _m("invalid size: {text}",
       "geçersiz boyut: {text}",
       "ungültige Größe: {text}",
       "taille invalide : {text}",
       "tamaño no válido: {text}"),
    _m("size cannot be negative: {text}",
       "boyut negatif olamaz: {text}",
       "die Größe darf nicht negativ sein: {text}",
       "la taille ne peut pas être négative : {text}",
       "el tamaño no puede ser negativo: {text}"),
    _m("Dupleecat Find: lists files with identical content in the home directory "
       "(or in the given directories).",
       "Dupleecat Find: ev dizininde (veya verilen dizinlerde) içeriği aynı olan dosyaları listeler.",
       "Dupleecat Find: listet Dateien mit identischem Inhalt im Home-Verzeichnis "
       "(oder in den angegebenen Verzeichnissen) auf.",
       "Dupleecat Find : liste les fichiers au contenu identique dans le dossier personnel "
       "(ou dans les dossiers indiqués).",
       "Dupleecat Find: lista los archivos con contenido idéntico en el directorio personal "
       "(o en los directorios indicados)."),
    _m("directories to scan (default: ~)",
       "taranacak dizinler (varsayılan: ~)",
       "zu durchsuchende Verzeichnisse (Standard: ~)",
       "dossiers à analyser (par défaut : ~)",
       "directorios a analizar (predeterminado: ~)"),
    _m("SIZE", "BOYUT", "GRÖSSE", "TAILLE", "TAMAÑO"),
    _m("PATTERN", "DESEN", "MUSTER", "MOTIF", "PATRÓN"),
    _m("skip files smaller than this (e.g. 1K, 10M; default: 1, 0 with --include-empty)",
       "bu boyuttan küçük dosyaları atla (örn. 1K, 10M; varsayılan: 1, --include-empty ile 0)",
       "Dateien unterhalb dieser Größe überspringen (z. B. 1K, 10M; Standard: 1, mit --include-empty 0)",
       "ignorer les fichiers plus petits que cette taille (ex. 1K, 10M ; par défaut : 1, 0 avec --include-empty)",
       "omitir archivos menores que este tamaño (p. ej. 1K, 10M; predeterminado: 1, 0 con --include-empty)"),
    _m("skip files larger than this",
       "bu boyuttan büyük dosyaları atla",
       "Dateien oberhalb dieser Größe überspringen",
       "ignorer les fichiers plus grands que cette taille",
       "omitir archivos mayores que este tamaño"),
    _m("also include empty (0-byte) files",
       "boş (0 bayt) dosyaları da dahil et",
       "auch leere (0 Byte) Dateien einbeziehen",
       "inclure aussi les fichiers vides (0 octet)",
       "incluir también los archivos vacíos (0 bytes)"),
    _m("skip files and directories starting with '.'",
       "'.' ile başlayan dosya ve dizinleri atla",
       "Dateien und Verzeichnisse überspringen, die mit '.' beginnen",
       "ignorer les fichiers et dossiers commençant par '.'",
       "omitir archivos y directorios que empiezan por '.'"),
    _m("exclude glob patterns matching the name or the full path (repeatable), "
       "e.g. -x .cache -x node_modules -x '*.pyc'",
       "ad ya da tam yolla eşleşen glob deseni hariç tut (tekrarlanabilir), "
       "örn. -x .cache -x node_modules -x '*.pyc'",
       "Glob-Muster ausschließen, die auf den Namen oder den vollständigen Pfad passen "
       "(wiederholbar), z. B. -x .cache -x node_modules -x '*.pyc'",
       "exclure les motifs glob correspondant au nom ou au chemin complet (répétable), "
       "ex. -x .cache -x node_modules -x '*.pyc'",
       "excluir patrones glob que coincidan con el nombre o la ruta completa (repetible), "
       "p. ej. -x .cache -x node_modules -x '*.pyc'"),
    _m("do not cross into other file systems (mount points)",
       "başka dosya sistemlerine (bağlama noktalarına) geçme",
       "nicht in andere Dateisysteme (Einhängepunkte) wechseln",
       "ne pas traverser d'autres systèmes de fichiers (points de montage)",
       "no cruzar a otros sistemas de archivos (puntos de montaje)"),
    _m("compare byte by byte after the hashes match",
       "özet eşleşmesinden sonra bayt bayt karşılaştırma yap",
       "nach übereinstimmenden Hashes Byte für Byte vergleichen",
       "comparer octet par octet après la correspondance des hachages",
       "comparar byte a byte tras coincidir los hashes"),
    _m("number of parallel read threads",
       "paralel okuma iş parçacığı sayısı",
       "Anzahl paralleler Lese-Threads",
       "nombre de threads de lecture parallèles",
       "número de hilos de lectura en paralelo"),
    _m("JSON output", "JSON çıktı", "JSON-Ausgabe", "sortie JSON", "salida JSON"),
    _m("NUL-separated output (double NUL between groups)",
       "NUL ayrılmış çıktı (gruplar arası çift NUL)",
       "NUL-getrennte Ausgabe (doppeltes NUL zwischen Gruppen)",
       "sortie séparée par NUL (double NUL entre les groupes)",
       "salida separada por NUL (doble NUL entre grupos)"),
    _m("hide progress and read-error messages (exit code is still 1)",
       "ilerleme ve okuma hatası mesajlarını gösterme (çıkış kodu yine 1 olur)",
       "Fortschritts- und Lesefehlermeldungen unterdrücken (Exit-Code bleibt 1)",
       "masquer la progression et les erreurs de lecture (le code de sortie reste 1)",
       "ocultar el progreso y los errores de lectura (el código de salida sigue siendo 1)"),
    _m("show this help message and exit",
       "bu yardım iletisini göster ve çık",
       "diese Hilfe anzeigen und beenden",
       "afficher ce message d'aide et quitter",
       "mostrar este mensaje de ayuda y salir"),
    _m("show the version number and exit",
       "sürüm numarasını göster ve çık",
       "Versionsnummer anzeigen und beenden",
       "afficher le numéro de version et quitter",
       "mostrar el número de versión y salir"),
    _m("usage: ", "kullanım: ", "Verwendung: ", "usage : ", "uso: "),
    _m("positional arguments", "konumsal argümanlar", "Positionsargumente",
       "arguments positionnels", "argumentos posicionales"),
    _m("options", "seçenekler", "Optionen", "options", "opciones"),
    _m("--jobs must be at least 1",
       "--jobs en az 1 olmalı",
       "--jobs muss mindestens 1 sein",
       "--jobs doit valoir au moins 1",
       "--jobs debe ser al menos 1"),
    _m("{root}: no such file or directory",
       "{root}: böyle bir dosya ya da dizin yok",
       "{root}: Datei oder Verzeichnis nicht gefunden",
       "{root} : fichier ou dossier introuvable",
       "{root}: no existe el archivo o directorio"),
    _m("interrupted", "kesildi", "abgebrochen", "interrompu", "interrumpido"),
    _m("{count} items could not be read (permission/access error):",
       "{count} öğe okunamadı (izin/erişim hatası):",
       "{count} Einträge konnten nicht gelesen werden (Berechtigungs-/Zugriffsfehler):",
       "{count} éléments illisibles (erreur de permission/d'accès) :",
       "no se pudieron leer {count} elementos (error de permisos/acceso):"),
    _m("… and {count} more",
       "… ve {count} tane daha",
       "… und {count} weitere",
       "… et {count} de plus",
       "… y {count} más"),

    # --------------------------------------------------------------------- GUI
    _m("Duplicate File Finder", "Kopya Dosya Bulucu", "Duplikat-Finder",
       "Chasseur de doublons", "Buscador de archivos duplicados"),
    _m("Scanning folders", "Dizinler taranıyor", "Ordner werden durchsucht",
       "Analyse des dossiers", "Analizando carpetas"),
    _m("Computing partial hash", "Kısmi özet hesaplanıyor", "Teil-Hash wird berechnet",
       "Calcul du hachage partiel", "Calculando hash parcial"),
    _m("Computing full hash", "Tam özet hesaplanıyor", "Vollständiger Hash wird berechnet",
       "Calcul du hachage complet", "Calculando hash completo"),
    _m("Verifying byte by byte", "Bayt bayt doğrulanıyor", "Byte-für-Byte-Prüfung",
       "Vérification octet par octet", "Verificando byte a byte"),
    _m("Folders to scan", "Taranacak klasörler", "Zu durchsuchende Ordner",
       "Dossiers à analyser", "Carpetas a analizar"),
    _m("Add…", "Ekle…", "Hinzufügen…", "Ajouter…", "Añadir…"),
    _m("Remove", "Kaldır", "Entfernen", "Retirer", "Quitar"),
    _m("Home folder", "Ev dizini", "Home-Ordner", "Dossier personnel", "Carpeta personal"),
    _m("Folders", "Klasörler", "Ordner", "Dossiers", "Carpetas"),
    _m("e.g. 1K, 10M (empty = 1 byte)", "örn. 1K, 10M (boş = 1 bayt)",
       "z. B. 1K, 10M (leer = 1 Byte)", "ex. 1K, 10M (vide = 1 octet)",
       "p. ej. 1K, 10M (vacío = 1 byte)"),
    _m("empty = unlimited", "boş = sınırsız", "leer = unbegrenzt", "vide = illimité",
       "vacío = sin límite"),
    _m("One pattern per line:\n.cache\nnode_modules\n*.pyc",
       "Her satıra bir desen:\n.cache\nnode_modules\n*.pyc",
       "Ein Muster pro Zeile:\n.cache\nnode_modules\n*.pyc",
       "Un motif par ligne :\n.cache\nnode_modules\n*.pyc",
       "Un patrón por línea:\n.cache\nnode_modules\n*.pyc"),
    _m("Scan hidden files/folders", "Gizli dosya/klasörleri tara",
       "Versteckte Dateien/Ordner durchsuchen", "Analyser les fichiers/dossiers cachés",
       "Analizar archivos/carpetas ocultos"),
    _m("Exclude the trash", "Çöp kutusunu dahil etme", "Papierkorb ausschließen",
       "Exclure la corbeille", "Excluir la papelera"),
    _m("Trash folders (~/.local/share/Trash, .Trash-UID) are not scanned",
       "Çöp kutusu dizinleri (~/.local/share/Trash, .Trash-UID) taranmaz",
       "Papierkorb-Verzeichnisse (~/.local/share/Trash, .Trash-UID) werden nicht durchsucht",
       "Les dossiers de corbeille (~/.local/share/Trash, .Trash-UID) ne sont pas analysés",
       "Las carpetas de la papelera (~/.local/share/Trash, .Trash-UID) no se analizan"),
    _m("Include empty files", "Boş dosyaları dahil et", "Leere Dateien einbeziehen",
       "Inclure les fichiers vides", "Incluir archivos vacíos"),
    _m("Don't cross into other file systems", "Diğer dosya sistemlerine geçme",
       "Nicht in andere Dateisysteme wechseln", "Ne pas traverser d'autres systèmes de fichiers",
       "No cruzar a otros sistemas de archivos"),
    _m("Verify byte by byte (slower)", "Bayt bayt doğrula (daha yavaş)",
       "Byte für Byte prüfen (langsamer)", "Vérifier octet par octet (plus lent)",
       "Verificar byte a byte (más lento)"),
    _m("Options", "Seçenekler", "Optionen", "Options", "Opciones"),
    _m("Minimum size:", "En küçük boyut:", "Mindestgröße:", "Taille minimale :", "Tamaño mínimo:"),
    _m("Maximum size:", "En büyük boyut:", "Maximalgröße:", "Taille maximale :", "Tamaño máximo:"),
    _m("Exclude:", "Hariç tut:", "Ausschließen:", "Exclure :", "Excluir:"),
    _m("Threads:", "İş parçacığı:", "Threads:", "Threads :", "Hilos:"),
    _m("Start Scan", "Taramayı Başlat", "Scan starten", "Lancer l'analyse", "Iniciar análisis"),
    _m("Stop", "Durdur", "Stopp", "Arrêter", "Detener"),
    _m("Search in results (within path)…", "Sonuçlarda ara (yol içinde)…",
       "In Ergebnissen suchen (im Pfad)…", "Rechercher dans les résultats (dans le chemin)…",
       "Buscar en los resultados (dentro de la ruta)…"),
    _m("Auto-select", "Otomatik seç", "Automatisch auswählen", "Sélection automatique",
       "Selección automática"),
    _m("Keep the oldest in each group", "Her grupta en eskiyi tut",
       "In jeder Gruppe die älteste behalten", "Garder le plus ancien de chaque groupe",
       "Conservar el más antiguo de cada grupo"),
    _m("Keep the newest in each group", "Her grupta en yeniyi tut",
       "In jeder Gruppe die neueste behalten", "Garder le plus récent de chaque groupe",
       "Conservar el más reciente de cada grupo"),
    _m("Keep the shortest path in each group", "Her grupta en kısa yolu tut",
       "In jeder Gruppe den kürzesten Pfad behalten",
       "Garder le chemin le plus court de chaque groupe",
       "Conservar la ruta más corta de cada grupo"),
    _m("Keep the alphabetically first in each group", "Her grupta alfabetik ilkini tut",
       "In jeder Gruppe die alphabetisch erste behalten",
       "Garder le premier par ordre alphabétique de chaque groupe",
       "Conservar el primero alfabéticamente de cada grupo"),
    _m("Clear selection", "Seçimi temizle", "Auswahl aufheben", "Effacer la sélection",
       "Borrar la selección"),
    _m("Move Selected to Trash", "Seçilenleri Çöpe Taşı", "Auswahl in den Papierkorb",
       "Mettre la sélection à la corbeille", "Mover la selección a la papelera"),
    _m("Export…", "Dışa aktar…", "Exportieren…", "Exporter…", "Exportar…"),
    _m("Errors ({count})", "Hatalar ({count})", "Fehler ({count})", "Erreurs ({count})",
       "Errores ({count})"),
    _m("File", "Dosya", "Datei", "Fichier", "Archivo"),
    _m("Folder", "Klasör", "Ordner", "Dossier", "Carpeta"),
    _m("Size", "Boyut", "Größe", "Taille", "Tamaño"),
    _m("Modified", "Değiştirilme", "Geändert", "Modifié", "Modificado"),
    _m("Ready", "Hazır", "Bereit", "Prêt", "Listo"),
    _m("Select folder to scan", "Taranacak klasörü seç", "Zu durchsuchenden Ordner wählen",
       "Choisir le dossier à analyser", "Seleccionar carpeta a analizar"),
    _m("Add at least one folder.", "En az bir klasör ekleyin.",
       "Fügen Sie mindestens einen Ordner hinzu.", "Ajoutez au moins un dossier.",
       "Añada al menos una carpeta."),
    _m("Folders not found:\n{paths}", "Bulunamayan klasörler:\n{paths}",
       "Ordner nicht gefunden:\n{paths}", "Dossiers introuvables :\n{paths}",
       "Carpetas no encontradas:\n{paths}"),
    _m("The maximum size cannot be smaller than the minimum size.",
       "En büyük boyut, en küçük boyuttan küçük olamaz.",
       "Die Maximalgröße darf nicht kleiner als die Mindestgröße sein.",
       "La taille maximale ne peut pas être inférieure à la taille minimale.",
       "El tamaño máximo no puede ser menor que el tamaño mínimo."),
    _m("Starting scan…", "Tarama başlıyor…", "Scan wird gestartet…",
       "Démarrage de l'analyse…", "Iniciando el análisis…"),
    _m("Stopping…", "Durduruluyor…", "Wird angehalten…", "Arrêt en cours…", "Deteniendo…"),
    _m("{label}: {done}/{total}", "{label}: {done}/{total}", "{label}: {done}/{total}",
       "{label} : {done}/{total}", "{label}: {done}/{total}"),
    _m("{label}: {done} files found", "{label}: {done} dosya bulundu",
       "{label}: {done} Dateien gefunden", "{label} : {done} fichiers trouvés",
       "{label}: {done} archivos encontrados"),
    _m("Listing results ({count} files)…", "Sonuçlar listeleniyor ({count} dosya)…",
       "Ergebnisse werden aufgelistet ({count} Dateien)…",
       "Affichage des résultats ({count} fichiers)…",
       "Mostrando resultados ({count} archivos)…"),
    _m("Could not display results: {error}", "Sonuçlar gösterilemedi: {error}",
       "Ergebnisse konnten nicht angezeigt werden: {error}",
       "Impossible d'afficher les résultats : {error}",
       "No se pudieron mostrar los resultados: {error}"),
    _m("Done ({secs:.1f} s)", "Tamamlandı ({secs:.1f} sn)", "Fertig ({secs:.1f} s)",
       "Terminé ({secs:.1f} s)", "Completado ({secs:.1f} s)"),
    _m("Scan stopped", "Tarama durduruldu", "Scan angehalten", "Analyse arrêtée",
       "Análisis detenido"),
    _m("Error", "Hata", "Fehler", "Erreur", "Error"),
    _m("Scan failed:\n{error}", "Tarama başarısız oldu:\n{error}",
       "Scan fehlgeschlagen:\n{error}", "L'analyse a échoué :\n{error}",
       "El análisis falló:\n{error}"),
    _m("Group {number} — files: {count}", "Grup {number} — {count} dosya",
       "Gruppe {number} — Dateien: {count}", "Groupe {number} — fichiers : {count}",
       "Grupo {number} — archivos: {count}"),
    _m("wasted: {size}", "boşa giden: {size}", "verschwendet: {size}", "gaspillé : {size}",
       "desperdiciado: {size}"),
    _m("Groups: <b>{groups}</b> · Files: <b>{files}</b> · Reclaimable: <b>{space}</b> · "
       "Selected: <b>{selected}</b> ({selected_size})",
       "<b>{groups}</b> grup, <b>{files}</b> dosya · geri kazanılabilir: <b>{space}</b> · "
       "seçili: <b>{selected}</b> dosya ({selected_size})",
       "Gruppen: <b>{groups}</b> · Dateien: <b>{files}</b> · Einsparpotenzial: <b>{space}</b> · "
       "Ausgewählt: <b>{selected}</b> ({selected_size})",
       "Groupes : <b>{groups}</b> · Fichiers : <b>{files}</b> · Récupérable : <b>{space}</b> · "
       "Sélectionnés : <b>{selected}</b> ({selected_size})",
       "Grupos: <b>{groups}</b> · Archivos: <b>{files}</b> · Recuperable: <b>{space}</b> · "
       "Seleccionados: <b>{selected}</b> ({selected_size})"),
    _m(" · groups hidden by the filter: {count}", " · filtreyle gizlenen grup: {count}",
       " · durch den Filter ausgeblendete Gruppen: {count}",
       " · groupes masqués par le filtre : {count}",
       " · grupos ocultos por el filtro: {count}"),
    _m("Open file", "Dosyayı aç", "Datei öffnen", "Ouvrir le fichier", "Abrir archivo"),
    _m("Open containing folder", "İçeren klasörü aç", "Übergeordneten Ordner öffnen",
       "Ouvrir le dossier contenant", "Abrir carpeta contenedora"),
    _m("Copy path", "Yolu kopyala", "Pfad kopieren", "Copier le chemin", "Copiar ruta"),
    _m("Mark duplicates in this folder and its subfolders\n  {folder}",
       "Bu klasör ve alt klasörlerindeki kopyaları işaretle\n  {folder}",
       "Duplikate in diesem Ordner und seinen Unterordnern markieren\n  {folder}",
       "Cocher les doublons de ce dossier et de ses sous-dossiers\n  {folder}",
       "Marcar los duplicados de esta carpeta y sus subcarpetas\n  {folder}"),
    _m("Clear marks in this folder and its subfolders",
       "Bu klasör ve alt klasörlerindeki işaretleri kaldır",
       "Markierungen in diesem Ordner und seinen Unterordnern entfernen",
       "Décocher dans ce dossier et ses sous-dossiers",
       "Quitar las marcas de esta carpeta y sus subcarpetas"),
    _m("This file name is not valid UTF-8; it cannot be opened with Qt.",
       "Bu dosya adı UTF-8 değil; Qt ile açılamıyor.",
       "Dieser Dateiname ist kein gültiges UTF-8; er kann mit Qt nicht geöffnet werden.",
       "Ce nom de fichier n'est pas de l'UTF-8 valide ; il ne peut pas être ouvert avec Qt.",
       "Este nombre de archivo no es UTF-8 válido; no se puede abrir con Qt."),
    _m("Groups with every copy marked: {count}. At least one file must be kept in each "
       "group; unmark one file in these groups.",
       "Tüm kopyaları işaretli grup sayısı: {count}. Her gruptan en az bir dosya "
       "bırakılmalı; bu gruplar için işaretlerden birini kaldırın.",
       "Gruppen mit vollständig markierten Kopien: {count}. In jeder Gruppe muss mindestens "
       "eine Datei behalten werden; entfernen Sie in diesen Gruppen eine Markierung.",
       "Groupes dont toutes les copies sont cochées : {count}. Il faut garder au moins un "
       "fichier par groupe ; décochez-en un dans ces groupes.",
       "Grupos con todas las copias marcadas: {count}. Debe conservarse al menos un archivo "
       "por grupo; quite una marca en estos grupos."),
    _m("\n\nNote: {count} of them are in groups hidden by the search filter.",
       "\n\nDikkat: bunların {count} tanesi arama filtresiyle gizlenmiş gruplarda.",
       "\n\nHinweis: {count} davon liegen in Gruppen, die durch den Suchfilter ausgeblendet sind.",
       "\n\nAttention : {count} d'entre eux se trouvent dans des groupes masqués par le filtre.",
       "\n\nAtención: {count} de ellos están en grupos ocultos por el filtro de búsqueda."),
    _m("Files to move to the trash: {count} ({size}).{note}\nContinue?",
       "Çöp kutusuna taşınacak dosya: {count} ({size}).{note}\nDevam edilsin mi?",
       "Dateien, die in den Papierkorb verschoben werden: {count} ({size}).{note}\nFortfahren?",
       "Fichiers à mettre à la corbeille : {count} ({size}).{note}\nContinuer ?",
       "Archivos que se moverán a la papelera: {count} ({size}).{note}\n¿Continuar?"),
    _m("{path}: no intact copy is kept outside the trash in this group; skipped",
       "{path}: grupta çöp kutusu dışında saklanan sağlam kopya yok; atlandı",
       "{path}: in dieser Gruppe bleibt keine intakte Kopie außerhalb des Papierkorbs; übersprungen",
       "{path} : aucune copie intacte conservée hors de la corbeille dans ce groupe ; ignoré",
       "{path}: no queda ninguna copia intacta fuera de la papelera en este grupo; omitido"),
    _m("{path}: non-UTF-8 name, skipped", "{path}: UTF-8 olmayan ad, atlandı",
       "{path}: Name ist nicht UTF-8, übersprungen", "{path} : nom non UTF-8, ignoré",
       "{path}: nombre no UTF-8, omitido"),
    _m("{path}: changed since the scan, skipped", "{path}: tarama sonrası değişmiş, atlandı",
       "{path}: seit dem Scan geändert, übersprungen", "{path} : modifié depuis l'analyse, ignoré",
       "{path}: modificado desde el análisis, omitido"),
    _m("{path}: could not be moved to the trash", "{path}: çöpe taşınamadı",
       "{path}: konnte nicht in den Papierkorb verschoben werden",
       "{path} : impossible de le mettre à la corbeille",
       "{path}: no se pudo mover a la papelera"),
    _m("Files moved to the trash: {count}", "Çöpe taşınan dosya: {count}",
       "In den Papierkorb verschobene Dateien: {count}", "Fichiers mis à la corbeille : {count}",
       "Archivos movidos a la papelera: {count}"),
    _m("Files that could not be moved: {count}\n{list}",
       "Taşınamayan dosya: {count}\n{list}",
       "Dateien, die nicht verschoben werden konnten: {count}\n{list}",
       "Fichiers non déplacés : {count}\n{list}",
       "Archivos que no se pudieron mover: {count}\n{list}"),
    _m("Export results", "Sonuçları dışa aktar", "Ergebnisse exportieren",
       "Exporter les résultats", "Exportar resultados"),
    _m("duplicates.json", "kopyalar.json", "duplikate.json", "doublons.json", "duplicados.json"),
    _m("JSON (*.json);;Text (*.txt)", "JSON (*.json);;Metin (*.txt)",
       "JSON (*.json);;Text (*.txt)", "JSON (*.json);;Texte (*.txt)",
       "JSON (*.json);;Texto (*.txt)"),
    _m("Could not write: {error}", "Yazılamadı: {error}", "Schreiben fehlgeschlagen: {error}",
       "Écriture impossible : {error}", "No se pudo escribir: {error}"),
    _m("Exported: {path}", "Dışa aktarıldı: {path}", "Exportiert: {path}", "Exporté : {path}",
       "Exportado: {path}"),
])
