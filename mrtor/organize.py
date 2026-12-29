"""Build reversible, relative libtorrent rename plans without touching the disk."""
from pathlib import Path
import re

import libtorrent as lt

from .postprocess import TV, _render, safe_relative, template_fields

LABELS = {
    "ru": "Фильмы|Сериалы|Музыка|Сезон|Медиатека|Автосортировка новых загрузок|Применить|Отменить сортировку|Нет изменений|Выберите одну полностью скачанную активную раздачу|Название|Найти|Токен чтения TMDB|Поиск передаёт название в TMDB",
    "en": "Movies|TV Shows|Music|Season|Media library|Auto-sort new downloads|Apply|Undo sorting|No changes|Select one complete, active torrent|Title|Search|TMDB read token|Search sends the title to TMDB",
    "de": "Filme|Serien|Musik|Staffel|Mediathek|Neue Downloads automatisch sortieren|Anwenden|Sortierung rückgängig machen|Keine Änderungen|Einen vollständigen aktiven Torrent auswählen|Titel|Suchen|TMDB-Lesetoken|Die Suche sendet den Titel an TMDB",
    "es": "Películas|Series|Música|Temporada|Biblioteca multimedia|Ordenar automáticamente las nuevas descargas|Aplicar|Deshacer la clasificación|Sin cambios|Selecciona un torrent completo y activo|Título|Buscar|Token de lectura de TMDB|La búsqueda envía el título a TMDB",
    "fr": "Films|Séries|Musique|Saison|Médiathèque|Trier automatiquement les nouveaux téléchargements|Appliquer|Annuler le tri|Aucun changement|Sélectionnez un torrent actif et complet|Titre|Rechercher|Jeton de lecture TMDB|La recherche envoie le titre à TMDB",
    "it": "Film|Serie TV|Musica|Stagione|Raccolta multimediale|Ordina automaticamente i nuovi download|Applica|Annulla ordinamento|Nessuna modifica|Seleziona un torrent completo e attivo|Titolo|Cerca|Token di lettura TMDB|La ricerca invia il titolo a TMDB",
    "pt-BR": "Filmes|Séries|Música|Temporada|Biblioteca de mídia|Organizar novos downloads automaticamente|Aplicar|Desfazer organização|Sem alterações|Selecione um torrent completo e ativo|Título|Pesquisar|Token de leitura do TMDB|A pesquisa envia o título ao TMDB",
    "pl": "Filmy|Seriale|Muzyka|Sezon|Biblioteka multimediów|Automatycznie sortuj nowe pobrania|Zastosuj|Cofnij sortowanie|Brak zmian|Wybierz jeden kompletny i aktywny torrent|Tytuł|Szukaj|Token odczytu TMDB|Wyszukiwanie wysyła tytuł do TMDB",
    "tr": "Filmler|Diziler|Müzik|Sezon|Medya kitaplığı|Yeni indirmeleri otomatik sırala|Uygula|Sıralamayı geri al|Değişiklik yok|Tamamlanmış ve etkin bir torrent seçin|Başlık|Ara|TMDB okuma belirteci|Arama, başlığı TMDB'ye gönderir",
}
LABELS = {k: v.split("|") for k, v in LABELS.items()}
VIDEO = set(".mkv .mp4 .avi .m4v .mov .webm .ts .m2ts .mpg .mpeg .wmv".split())
AUDIO = set(".mp3 .flac .m4a .wav .ogg .opus .aac .wma .alac .aiff".split())
SUBS = set(".srt .ass .ssa .vtt .sub .idx".split())
YEAR = re.compile(r"(?<!\d)(?:19|20)\d{2}(?!\d)")
QUALITY = re.compile(r"\b(?:\d{3,4}[pi]|blu[ -]?ray|web[ -]?(?:dl|rip)|hdtv|x26[45]|hevc|4k)\b", re.I)


def clean(text):
    return re.sub(r"\s+", " ", re.sub(r"[._]+", " ", text)).strip(" -([])")


def layout(paths, lang, title="", mask="", fields=None):
    movies, shows, music, season = LABELS[lang][:4]
    targets = {}
    videos = {}
    for i, path in paths.items():
        ext = path.suffix.lower()
        stem = clean(path.stem)
        values = dict(fields or {}, stem=stem, ext=path.suffix, index=f"{i+1:02}")
        if ext in VIDEO:
            match = TV.search(stem)
            if match:
                s, e = (match[1], match[2]) if match[1] else (match[3], match[4])
                series = clean(stem[:match.start()]) or clean(path.parent.name) or stem
                name = _render("{title}", {"title": title or series}, 90)
                folder = Path(shows, name, f"{season} {s.zfill(2)}")
                base = f"{name} S{s.zfill(2)}E{e.zfill(2)}"
                values.update(series=name, season=s.zfill(2), episode=e.zfill(2))
            else:
                year = next(reversed(list(YEAR.finditer(stem, 1))), None)
                name = clean(stem[:year.start()] if year else QUALITY.split(stem)[0]) or stem
                base = _render("{title}", {"title": title or (name + (f" ({year[0]})" if year else ""))}, 110)
                folder = Path(movies, base)
        elif ext in AUDIO:
            album = clean(path.parent.name)
            folder = Path(music)
            for part in (clean(path.parent.parent.name), album):
                if part:
                    folder /= _render("{part}", {"part": part}, 80)
            base = stem
        else:
            continue
        if mask:
            base = _render(mask, values)
            if "{ext}" in mask:
                if not base.lower().endswith(ext):
                    raise ValueError(mask)
                base = base[:-len(ext)]
        out = folder / (_render("{base}", {"base": base}, 160) + path.suffix)
        targets[i] = out
        if ext in VIDEO:
            videos[path.with_suffix("")] = out
    for i, path in paths.items():
        if path.suffix.lower() in SUBS:
            for src in sorted(videos, key=lambda p: -len(p.name)):
                if path.parent == src.parent and path.name.lower().startswith(src.name.lower() + "."):
                    out = videos[src]
                    targets[i] = out.with_name(out.stem + path.name[len(src.name):])
                    break
    return {i: safe_relative(str(out)).as_posix() for i, out in targets.items() if out != paths[i]}


def paths_for(info):
    files = info.orig_files()
    return {i: safe_relative(files.file_path(i)) for i in range(files.num_files())
            if not files.file_flags(i) & (lt.file_storage.flag_pad_file | lt.file_storage.flag_symlink)}


def plan(record, info, lang, mask, completed, title="", undo=False):
    paths = paths_for(info)
    current = {i: record.completion.renamed.get(i, p.as_posix()) for i, p in paths.items()}
    new = record.completion.before_sort if undo else layout(paths, lang, title.strip(), mask, template_fields(record, completed))
    if not new.keys() <= current.keys():
        raise ValueError(LABELS[lang][9])
    return {i: (current[i], name) for i, name in new.items() if current[i] != name}
