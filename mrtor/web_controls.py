"""Desktop-only controls. Access changes take effect when the settings are saved."""
from datetime import datetime
import sqlite3
import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QPlainTextEdit, QPushButton, QVBoxLayout)
import pyotp

from .i18n import language
from .web_security import fingerprint, identity, issue_token, recent_events


# Hint, enable, disable, setup, invalid, issue, revoke, history, trust, token notice.
LABELS = {
    "ru": ("Только HTTPS. Для телефона укажите локальный IP компьютера и разрешите IP телефона. Изменения вступят в силу после сохранения.",
           "Включить 2FA", "Отключить 2FA", "Добавьте ключ вручную в приложение-аутентификатор (TOTP). Введите шестизначный код.",
           "Неверный код", "Создать токен на 24 ч", "Отозвать токен", "Журнал входов",
           "Сверьте отпечаток сертификата перед входом", "Скопируйте сейчас. Токен заменит прежний и даёт полный доступ к API без 2FA."),
    "en": ("HTTPS only. For phone access bind to the PC’s LAN IP and allow the phone’s IP. Save to apply changes.",
           "Enable 2FA", "Disable 2FA", "Add this key manually to your authenticator (TOTP). Enter the six-digit code.",
           "Invalid code", "Issue 24h token", "Revoke token", "Sign-in history",
           "Verify the certificate fingerprint before signing in", "Copy now. This replaces the previous token and grants full API access without 2FA."),
    "de": ("Nur HTTPS. LAN-IP des PCs eintragen und Handy-IP zulassen. Änderungen speichern.",
           "2FA aktivieren", "2FA deaktivieren", "Schlüssel in der Authenticator-App (TOTP) hinzufügen und sechsstelligen Code eingeben.",
           "Ungültiger Code", "Token für 24 h erstellen", "Token widerrufen", "Anmeldeprotokoll",
           "Vor der Anmeldung Zertifikatsfingerabdruck prüfen", "Jetzt kopieren. Ersetzt das alte Token und gewährt vollen API-Zugriff ohne 2FA."),
    "es": ("Solo HTTPS. Indica la IP local del PC y permite la IP del móvil. Guarda los cambios.",
           "Activar 2FA", "Desactivar 2FA", "Añade la clave al autenticador (TOTP) e introduce los seis dígitos.",
           "Código incorrecto", "Crear token de 24 h", "Revocar token", "Historial de acceso",
           "Verifica la huella del certificado antes de entrar", "Copia ahora. Sustituye al token anterior y da acceso completo a la API sin 2FA."),
    "tr": ("Yalnızca HTTPS. PC’nin yerel IP adresini girip telefon IP’sine izin verin ve kaydedin.",
           "2FA aç", "2FA kapat", "Anahtarı doğrulayıcıya (TOTP) ekleyip altı haneli kodu girin.",
           "Geçersiz kod", "24 saatlik belirteç oluştur", "Belirteci iptal et", "Giriş geçmişi",
           "Girişten önce sertifika parmak izini doğrulayın", "Şimdi kopyalayın. Önceki belirteci değiştirir ve 2FA olmadan tam API erişimi sağlar."),
    "fr": ("HTTPS uniquement. Indiquez l’IP locale du PC et autorisez celle du téléphone. Enregistrez les modifications.",
           "Activer la 2FA", "Désactiver la 2FA", "Ajoutez la clé dans votre application TOTP et saisissez les six chiffres.",
           "Code incorrect", "Créer un jeton de 24 h", "Révoquer le jeton", "Journal des connexions",
           "Vérifiez l’empreinte du certificat avant la connexion", "Copiez maintenant. Remplace le jeton précédent et donne un accès complet à l’API sans 2FA."),
    "pt-BR": ("Somente HTTPS. Informe o IP local do PC e permita o IP do celular. Salve as alterações.",
              "Ativar 2FA", "Desativar 2FA", "Adicione a chave ao autenticador (TOTP) e digite os seis números.",
              "Código inválido", "Criar token de 24 h", "Revogar token", "Histórico de acesso",
              "Confira a impressão digital do certificado antes de entrar", "Copie agora. Substitui o token anterior e dá acesso total à API sem 2FA."),
    "pl": ("Tylko HTTPS. Podaj lokalny adres IP komputera i zezwól na IP telefonu. Zapisz zmiany.",
           "Włącz 2FA", "Wyłącz 2FA", "Dodaj klucz w aplikacji TOTP i wpisz sześciocyfrowy kod.",
           "Nieprawidłowy kod", "Utwórz token na 24 h", "Unieważnij token", "Historia logowań",
           "Przed logowaniem sprawdź odcisk certyfikatu", "Skopiuj teraz. Token zastąpi poprzedni i da pełny dostęp do API bez 2FA."),
    "it": ("Solo HTTPS. Indica l’IP locale del PC e autorizza quello del telefono. Salva le modifiche.",
           "Attiva 2FA", "Disattiva 2FA", "Aggiungi la chiave all’app TOTP e inserisci il codice di sei cifre.",
           "Codice non valido", "Crea token di 24 ore", "Revoca token", "Registro accessi",
           "Verifica l’impronta del certificato prima di accedere", "Copia ora. Sostituisce il token precedente e dà pieno accesso all’API senza 2FA.")
}


def secret_dialog(parent, title, prompt, secret, *, verify=False):
    box = QDialog(parent)
    box.setWindowTitle(title)
    box.resize(500, 180)
    layout = QVBoxLayout(box)
    note = QLabel(prompt)
    note.setWordWrap(True)
    layout.addWidget(note)
    field = QLineEdit(secret)
    field.setReadOnly(True)
    field.setAccessibleName(title)
    layout.addWidget(field)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
    if verify:
        code = QLineEdit()
        code.setMaxLength(6)
        code.setPlaceholderText("000000")
        code.setAccessibleName("TOTP")
        layout.addWidget(code)
        buttons.addButton(QDialogButtonBox.StandardButton.Cancel)
        buttons.rejected.connect(box.reject)

        def confirm():
            value = code.text()
            if value.isascii() and value.isdigit() and pyotp.TOTP(secret).verify(value, valid_window=1):
                box.accept()
            else:
                QMessageBox.warning(box, "TOTP", LABELS[language()][4])
        buttons.accepted.connect(confirm)
    else:
        buttons.accepted.connect(box.accept)
    layout.addWidget(buttons)
    result = box.exec()
    field.clear()
    box.deleteLater()
    return result


def add_controls(dialog, panel, settings):
    strings = LABELS[language()]
    profile = dialog.parent().profile
    entries = dialog.entries
    layout = panel.layout()
    row = QHBoxLayout()
    otp = QPushButton()
    issue = QPushButton(strings[5])
    revoke = QPushButton(strings[6])
    history = QPushButton(strings[7])
    for button in (otp, issue, revoke):
        row.addWidget(button)
    layout.insertLayout(layout.count() - 1, row)
    status = QLabel()
    layout.insertWidget(layout.count() - 1, status)
    layout.insertWidget(layout.count() - 1, history)

    def update():
        otp.setText(strings[2] if entries["web_otp_secret"] else strings[1])
        until = entries["web_token_expires"]
        active = bool(entries["web_token_digest"]) and until > time.time()
        revoke.setEnabled(active)
        status.setText("Bearer · " + datetime.fromtimestamp(until).strftime("%Y-%m-%d %H:%M") if active else "")
        status.setVisible(active)

    def toggle():
        if entries["web_otp_secret"]:
            entries["web_otp_secret"] = ""
        else:
            secret = pyotp.random_base32()
            if secret_dialog(dialog, "MrTor · TOTP", strings[3], secret, verify=True):
                entries["web_otp_secret"] = secret
        update()

    def create():
        raw, digest, expiry = issue_token()
        if secret_dialog(dialog, "Authorization: Bearer", strings[9], raw):
            entries["web_token_digest"], entries["web_token_expires"] = digest, expiry
            update()

    def remove():
        entries["web_token_digest"], entries["web_token_expires"] = "", 0
        update()

    def show_events():
        box = QDialog(dialog)
        box.setWindowTitle(strings[7])
        box.resize(660, 430)
        view = QPlainTextEdit()
        view.setReadOnly(True)
        QVBoxLayout(box).addWidget(view)
        try:
            view.setPlainText("\n".join("   ".join(event) for event in recent_events(profile)) or "—")
        except (OSError, sqlite3.Error) as exc:
            view.setPlainText(str(exc))
        box.exec()
        box.deleteLater()

    otp.clicked.connect(toggle)
    issue.clicked.connect(create)
    revoke.clicked.connect(remove)
    history.clicked.connect(show_events)
    update()
    if settings.web_enabled:
        try:
            cert, _ = identity(profile, settings.web_host)
            if cert.is_file():
                label = QLabel(strings[8] + " · SHA-256\n" + fingerprint(cert))
                label.setWordWrap(True)
                label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                layout.insertWidget(layout.count() - 1, label)
        except (OSError, ValueError):
            pass
