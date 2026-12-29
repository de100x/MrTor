from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QFormLayout, QLabel,
                               QLineEdit, QMessageBox, QPushButton)

from . import profile_sync as sync
from .i18n import language, tr

TEXT = {
    "ru": "Синхронизация профиля|Пароль · от 12 символов|Повторите пароль при создании|Создать копию в общей папке|Объединить с файлом и сохранить новую версию|При совпадении предпочитать входящие настройки и правила|Оставить исходные пути раздач, категорий и RSS|Локальная резервная копия будет создана до объединения. Новые раздачи добавятся на паузе. Активные RSS-правила могут начать загрузки. Удаления не переносятся.|Объединить профили?|Проверьте пароль, файл и доступ к папке. Если профиль изменился, повторите операцию.|Профиль сохранён|Резервная копия|Изменения применены, но общая копия не записана",
    "en": "Profile sync|Password · 12 characters minimum|Repeat password when creating|Create snapshot in shared folder|Merge from file and save new version|Prefer incoming settings and rules on conflict|Keep original torrent, category and RSS paths|A local backup is saved before merging. New torrents are paused. Active RSS rules may start downloads. Deletions do not sync.|Merge profiles?|Check password, file and folder permissions. Retry if the profile changed.|Profile saved|Backup|Changes applied but shared copy was not saved",
    "de": "Profilsynchronisierung|Passwort · mindestens 12 Zeichen|Passwort beim Erstellen wiederholen|Kopie im gemeinsamen Ordner erstellen|Datei zusammenführen und neue Version speichern|Bei Konflikten eingehende Einstellungen und Regeln bevorzugen|Originalpfade für Torrents, Kategorien und RSS behalten|Vor dem Zusammenführen wird eine lokale Sicherung erstellt. Neue Torrents pausieren. Aktive RSS-Regeln können Downloads starten. Löschungen werden nicht übertragen.|Profile zusammenführen?|Passwort, Datei und Ordnerrechte prüfen. Bei Profiländerungen erneut versuchen.|Profil gespeichert|Sicherung|Änderungen übernommen, gemeinsame Kopie nicht gespeichert",
    "es": "Sincronizar perfil|Contraseña · mínimo 12 caracteres|Repetir contraseña al crear|Crear copia en carpeta compartida|Combinar archivo y guardar nueva versión|Preferir ajustes y reglas entrantes en caso de conflicto|Conservar rutas de torrents, categorías y RSS|Se crea una copia local antes de combinar. Los torrents nuevos se pausan. Las reglas RSS activas pueden iniciar descargas. No se sincronizan eliminaciones.|¿Combinar perfiles?|Comprueba la contraseña, el archivo y los permisos. Reintenta si cambió el perfil.|Perfil guardado|Copia de seguridad|Cambios aplicados sin guardar la copia compartida",
    "fr": "Synchronisation du profil|Mot de passe · 12 caractères minimum|Confirmer à la création|Créer une copie dans le dossier partagé|Fusionner le fichier et enregistrer une nouvelle version|Privilégier les paramètres et règles entrants en cas de conflit|Conserver les chemins des torrents, catégories et flux RSS|Une sauvegarde locale précède la fusion. Les nouveaux torrents sont en pause. Les règles RSS actives peuvent lancer des téléchargements. Les suppressions ne sont pas synchronisées.|Fusionner les profils ?|Vérifiez le mot de passe, le fichier et les droits. Réessayez si le profil a changé.|Profil enregistré|Sauvegarde|Modifications appliquées sans enregistrer la copie partagée",
    "it": "Sincronizzazione profilo|Password · almeno 12 caratteri|Ripeti la password alla creazione|Crea copia nella cartella condivisa|Unisci file e salva nuova versione|Preferisci impostazioni e regole in arrivo in caso di conflitto|Mantieni percorsi di torrent, categorie e RSS|Prima dell’unione viene creata una copia locale. I nuovi torrent sono in pausa. Le regole RSS attive possono avviare download. Le eliminazioni non si sincronizzano.|Unire i profili?|Verifica password, file e permessi. Riprova se il profilo è cambiato.|Profilo salvato|Backup|Modifiche applicate senza salvare la copia condivisa",
    "pt-BR": "Sincronização de perfil|Senha · mínimo de 12 caracteres|Repita a senha ao criar|Criar cópia na pasta compartilhada|Mesclar arquivo e salvar nova versão|Preferir configurações e regras recebidas em conflitos|Manter caminhos de torrents, categorias e RSS|Um backup local é criado antes da mesclagem. Novos torrents ficam pausados. Regras RSS ativas podem iniciar downloads. Exclusões não são sincronizadas.|Mesclar perfis?|Confira senha, arquivo e permissões. Tente novamente se o perfil mudou.|Perfil salvo|Backup|Alterações aplicadas sem salvar a cópia compartilhada",
    "pl": "Synchronizacja profilu|Hasło · minimum 12 znaków|Powtórz hasło przy tworzeniu|Utwórz kopię w folderze współdzielonym|Scal plik i zapisz nową wersję|W razie konfliktu preferuj przychodzące ustawienia i reguły|Zachowaj ścieżki torrentów, kategorii i RSS|Przed scaleniem powstanie lokalna kopia. Nowe torrenty zostaną wstrzymane. Aktywne reguły RSS mogą rozpocząć pobieranie. Usunięcia nie są synchronizowane.|Scalić profile?|Sprawdź hasło, plik i uprawnienia. Jeśli profil się zmienił, spróbuj ponownie.|Zapisano profil|Kopia zapasowa|Zmiany zastosowano bez zapisania kopii współdzielonej",
    "tr": "Profil eşitleme|Parola · en az 12 karakter|Oluştururken parolayı tekrarlayın|Paylaşılan klasörde kopya oluştur|Dosyayla birleştir ve yeni sürümü kaydet|Çakışmada gelen ayarları ve kuralları tercih et|Torrent, kategori ve RSS yollarını koru|Birleştirmeden önce yerel yedek alınır. Yeni torrentler duraklatılır. Etkin RSS kuralları indirme başlatabilir. Silmeler eşitlenmez.|Profiller birleştirilsin mi?|Parolayı, dosyayı ve izinleri kontrol edin. Profil değiştiyse yeniden deneyin.|Profil kaydedildi|Yedek|Değişiklikler uygulandı ancak paylaşılan kopya kaydedilmedi",
}


def words():
    return TEXT[language()].split("|")


class ProfileDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        w = self.w = words()
        self.setWindowTitle(w[0])
        self.resize(560, 340)
        form = QFormLayout(self)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        note = QLabel(w[7])
        note.setWordWrap(True)
        form.addRow(note)
        self.password, self.confirm = QLineEdit(), QLineEdit()
        for edit, label in ((self.password, w[1]), (self.confirm, w[2])):
            edit.setEchoMode(QLineEdit.EchoMode.Password)
            form.addRow(label, edit)
        from .password_link import password_link
        form.addRow(password_link())
        self.remote, self.paths = QCheckBox(w[5]), QCheckBox(w[6])
        self.remote.setChecked(True)
        form.addRow(self.remote)
        form.addRow(self.paths)
        self.create, self.merge = QPushButton(w[3]), QPushButton(w[4])
        form.addRow(self.create)
        form.addRow(self.merge)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        form.addRow(self.status)
        self.create.clicked.connect(lambda: self.start(False))
        self.merge.clicked.connect(lambda: self.start(True))
        self.pool = ThreadPoolExecutor(1, thread_name_prefix="mrtor-profile")
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.finished.connect(lambda: self.pool.shutdown(wait=False, cancel_futures=True))

    def reject(self):
        if not self.timer.isActive():
            super().reject()

    def start(self, merge):
        password = self.password.text()
        if len(password) < 12 or (not merge and self.confirm.text() != password):
            self.status.setText(self.w[9])
            return
        selected = (QFileDialog.getOpenFileName(self, self.w[4], "", "MrTor (*.mrtorprofile)")[0]
                    if merge else QFileDialog.getExistingDirectory(self, self.w[3]))
        if not selected:
            return
        self.backup = self.result = None
        self.folder = Path(selected).parent if merge else Path(selected)
        self.incoming = None
        self.setEnabled(False)
        self.status.setText("…")
        if merge:
            self.stage = "read"
            self.job = self.pool.submit(sync.read, Path(selected), password)
        else:
            self.request("capture")
        self.timer.start(100)

    def request(self, stage, args=None):
        self.stage, self.job = stage, Future()
        self.parent().command.emit("profile_sync", (self.job, args))

    def poll(self):
        if not self.job.done():
            return
        self.timer.stop()
        try:
            value = self.job.result()
            if self.stage == "read":
                self.incoming = value
                detail = f"RSS · {len(value.preferences['rules'])}     {tr('Список раздач')} · {len(value.records)}"
                if QMessageBox.question(self, self.w[0], detail + "\n" + self.w[7] + "\n" + self.w[8],
                                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                        QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                    self.finish("")
                    return
                self.request("capture")
            elif self.stage == "capture" and self.incoming:
                self.baseline = value
                self.stage = "backup"
                folder = Path(self.parent().profile) / "profile-backups"
                self.job = self.pool.submit(sync.write, folder, self.password.text(), value)
            elif self.stage == "backup":
                self.backup = value
                self.request("apply", (self.baseline, self.incoming, self.remote.isChecked(), self.paths.isChecked()))
            elif self.stage in ("capture", "apply"):
                if self.stage == "apply":
                    self.result, value = value
                self.stage = "write"
                self.job = self.pool.submit(sync.write, self.folder, self.password.text(), value)
            else:
                self.finish(self.w[10] + " · " + str(value))
                return
            self.timer.start()
        except Exception:
            self.finish(self.w[12] if self.result else self.w[9])

    def finish(self, message):
        self.setEnabled(True)
        if self.backup:
            message += "\n" + self.w[11] + " · " + str(self.backup)
        if self.result:
            added, duplicates, failures = self.result
            message += "\n" + tr("Импортировано: {0} · Дубликатов: {1} · Ошибок: {2}", added, duplicates, len(failures))
        self.status.setText(message)
        self.password.clear()
        self.confirm.clear()
        self.job = self.baseline = self.incoming = None
