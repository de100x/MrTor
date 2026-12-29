from concurrent.futures import Future, ThreadPoolExecutor
from threading import Event
from datetime import datetime
from PySide6.QtCore import QTimer, QSaveFile, QIODevice
from PySide6.QtWidgets import QDialog, QFileDialog, QVBoxLayout, QHBoxLayout, QPushButton, QPlainTextEdit
from . import health
from .i18n import language, tr
from .diagnostic_text import TEXT
from .transfer_view import size_text

LABELS = {
"ru":"Здоровье раздач и дисков|Проверить копии SHA-256|Свободно|Нужно ещё|Освободите место или перенесите загрузки.|Нет данных|Прогноз отказа|Износ|Ошибки чтения/записи|Сделайте резервную копию и проверьте диск.|Проблемные раздачи|Без сидов и скачивания, мин|Файл отсутствует или изменён. Перепроверьте раздачу.|Проверьте отчёт защиты.|Возможные копии по имени и размеру|Перед очисткой проверьте пути. Автоматического удаления нет.",
"en":"Torrent and disk health|Verify copies with SHA-256|Free|Additional space|Free space or move downloads.|Unavailable|Failure predicted|Wear|Read/write errors|Back up and check the drive.|Torrents to review|No seeds or download activity, min|Missing or changed file. Recheck torrent.|Review security report.|Possible copies by name and size|Check paths before cleanup. No automatic deletion.",
"de":"Torrent- und Laufwerkszustand|Kopien mit SHA-256 prüfen|Frei|Zusätzlich nötig|Platz schaffen oder Downloads verschieben.|Keine Daten|Ausfall erwartet|Verschleiß|Lese-/Schreibfehler|Daten sichern und Laufwerk prüfen.|Auffällige Torrents|Keine Seeder und kein Download, Min.|Datei fehlt oder geändert. Torrent prüfen.|Sicherheitsbericht prüfen.|Mögliche Kopien nach Name und Größe|Pfade prüfen. Keine automatische Löschung.",
"es":"Estado de torrents y discos|Verificar copias SHA-256|Libre|Espacio adicional|Libera espacio o mueve las descargas.|Sin datos|Fallo previsto|Desgaste|Errores de lectura/escritura|Haz una copia y revisa el disco.|Torrents por revisar|Sin semillas ni descarga, min|Archivo ausente o modificado. Verifica el torrent.|Revisa el informe de seguridad.|Posibles copias por nombre y tamaño|Revisa las rutas. No hay eliminación automática.",
"fr":"État des torrents et disques|Vérifier les copies SHA-256|Libre|Espace supplémentaire|Libérez de la place ou déplacez les téléchargements.|Indisponible|Panne prévue|Usure|Erreurs de lecture/écriture|Sauvegardez et vérifiez le disque.|Torrents à vérifier|Sans sources ni téléchargement, min|Fichier absent ou modifié. Vérifiez le torrent.|Consultez le rapport de sécurité.|Copies possibles par nom et taille|Vérifiez les chemins. Aucune suppression automatique.",
"it":"Stato di torrent e dischi|Verifica copie SHA-256|Libero|Spazio aggiuntivo|Libera spazio o sposta i download.|Non disponibile|Guasto previsto|Usura|Errori lettura/scrittura|Esegui il backup e controlla il disco.|Torrent da verificare|Nessun seed né download, min|File mancante o modificato. Verifica il torrent.|Controlla il rapporto sicurezza.|Possibili copie per nome e dimensione|Verifica i percorsi. Nessuna eliminazione automatica.",
"pt-BR":"Saúde dos torrents e discos|Verificar cópias SHA-256|Livre|Espaço adicional|Libere espaço ou mova os downloads.|Sem dados|Falha prevista|Desgaste|Erros de leitura/gravação|Faça backup e verifique o disco.|Torrents para revisar|Sem sementes nem download, min|Arquivo ausente ou alterado. Verifique o torrent.|Confira o relatório de segurança.|Possíveis cópias por nome e tamanho|Confira os caminhos. Nada é excluído automaticamente.",
"pl":"Stan torrentów i dysków|Sprawdź kopie SHA-256|Wolne|Potrzeba jeszcze|Zwolnij miejsce lub przenieś pliki.|Brak danych|Przewidywana awaria|Zużycie|Błędy odczytu/zapisu|Zrób kopię i sprawdź dysk.|Torrenty do sprawdzenia|Brak seedów i pobierania, min|Brak lub zmiana pliku. Sprawdź torrent.|Sprawdź raport ochrony.|Możliwe kopie według nazwy i rozmiaru|Sprawdź ścieżki. Bez automatycznego usuwania.",
"tr":"Torrent ve disk sağlığı|Kopyaları SHA-256 ile doğrula|Boş|Ek alan|Yer açın veya indirmeleri taşıyın.|Veri yok|Arıza öngörüsü|Aşınma|Okuma/yazma hataları|Yedek alın ve diski denetleyin.|Kontrol edilecek torrentler|Kaynak ve indirme yok, dk|Dosya eksik veya değişmiş. Torrenti doğrulayın.|Güvenlik raporuna bakın.|Ad ve boyuta göre olası kopyalar|Yolları kontrol edin. Otomatik silme yok.",
}


def words():
    return LABELS[language()].split("|")


def render(result):
    w = words()
    lines = [w[0] + " · " + datetime.now().strftime("%Y-%m-%d %H:%M"), ""]
    for v in result.volumes.values():
        lines.append(f"{v.path}   {w[2]} {size_text(v.free)} / {size_text(v.total)}   ·   {w[3]} ≈ {size_text(v.required)}")
        if v.low:
            lines.append("⚠ " + w[4])
    lines.extend(w[5] + " · " + path for path in result.unavailable)
    lines.extend(["", "SMART / Windows"])
    if not result.disks:
        lines.append(w[5])
    for d in result.disks:
        lines.append(f"#{d['id']}  {d['media']}  {' '.join(d['volumes'])}   ·   Windows {d['state']}")
        predicted = d["predicted"]
        lines.append(w[6] + " · " + (w[5] if predicted is None else tr("Да" if predicted else "Нет")))
        metrics = [f"{label} {d[key]}{unit}" for key, label, unit in
                   (("temperature", "", " °C"), ("wear", w[7], "%"), ("hours", "", " h")) if d[key] is not None]
        if d["read"] is not None or d["write"] is not None:
            metrics.append(w[8] + " " + "/".join(str(d[k]) if d[k] is not None else "?" for k in ("read","write")))
        if metrics:
            lines.append(" · ".join(metrics))
        if health.warning(d):
            lines.append("⚠ " + w[9])
    lines.extend(["", f"{w[10]}   {len(result.issues)} / {result.count}"])
    labels = dict(error=tr("Ошибка"), stalled=w[11], missing=w[12], risk=w[13],
                  unavailable=w[5], changed=tr("Изменения раздачи"))
    for row, issues in result.issues:
        lines.append(row.name)
        lines.extend("  • " + labels[key] + (" · " + value if value else "") for key, value in issues)
    lines.extend(["", ("SHA-256" if result.verified else w[14]) + " · " + str(len(result.duplicates))])
    for size, paths in result.duplicates:
        lines.append(f"{len(paths)} × {size_text(size)}")
        lines.extend("  " + str(path) for path in paths)
    return "\n".join(lines + ["", w[15]])


class HealthDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle(words()[0])
        self.resize(790, 560)
        layout = QVBoxLayout(self)
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        layout.addWidget(self.output)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        self.buttons = []
        for title, action in ((TEXT[language()]["refresh"], lambda: self.start(False)),
                              (words()[1], lambda: self.start(True)), (tr("Сохранить"), self.save),
                              (tr("Закрыть"), self.reject)):
            button = QPushButton(title)
            button.clicked.connect(action)
            actions.addWidget(button)
            self.buttons.append(button)
        self.pool = ThreadPoolExecutor(1, thread_name_prefix="disk-health")
        self.stop = Event()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.finished.connect(self.end)
        self.start(False)

    def start(self, verify):
        self.verify = verify
        self.output.setPlainText((words()[1] if verify else words()[0]) + "…")
        for button in self.buttons[:3]:
            button.setEnabled(False)
        self.capture = Future()
        self.job = None
        self.parent().command.emit("health", self.capture)
        self.timer.start(150)

    def poll(self):
        try:
            if not self.capture.done():
                return
            if self.job is None:
                self.job = self.pool.submit(health.inspect, self.capture.result(), self.stop, self.verify)
            if not self.job.done():
                return
            self.output.setPlainText(render(self.job.result()))
            self.buttons[2].setEnabled(True)
        except Exception:
            self.output.setPlainText(tr("Ошибка") + " · " + words()[5])
        self.timer.stop()
        for button in self.buttons[:2]:
            button.setEnabled(True)

    def save(self):
        path, _ = QFileDialog.getSaveFileName(self, tr("Сохранить"), "MrTor-health.txt", "UTF-8 (*.txt)")
        if path:
            data = self.output.toPlainText().encode()
            file = QSaveFile(path)
            if not file.open(QIODevice.OpenModeFlag.WriteOnly) or file.write(data) != len(data) or not file.commit():
                self.output.appendPlainText(tr("Ошибка") + " · " + path)

    def end(self):
        self.timer.stop()
        self.stop.set()
        self.pool.shutdown(wait=False, cancel_futures=True)
