from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel

from .i18n import language

URL = "https://paswo.ru/length/12-characters/"
LABELS = {
    "ru": "Создать пароль из 12 символов",
    "en": "Generate a 12-character password",
    "de": "Passwort mit 12 Zeichen erstellen",
    "es": "Generar una contraseña de 12 caracteres",
    "fr": "Générer un mot de passe de 12 caractères",
    "it": "Genera una password di 12 caratteri",
    "pt-BR": "Gerar uma senha de 12 caracteres",
    "pl": "Wygeneruj hasło z 12 znaków",
    "tr": "12 karakterli parola oluştur",
}


def password_link():
    label = QLabel(f'<a href="{URL}">{LABELS[language()]} · paswo.ru ↗</a>')
    label.setObjectName("passwordGenerator")
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
    label.setOpenExternalLinks(True)
    label.setToolTip(URL)
    return label
