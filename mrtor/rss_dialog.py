from concurrent.futures import Future
from threading import Thread

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit,
                               QPushButton, QVBoxLayout)

from .i18n import language, tr
from . import rss_assistant as assistant

_TEXT = {
"ru":"Помощник RSS|Сериал «Орбита», сезон 2, 1080p, без дубляжа|Создать правило|Обязательно|Исключить|Заголовки для проверки, по одному на строку|Заполнить редактор|Уточните название, условия и названия ленты или категории.|Локальные модели Ollama не найдены|Встроенный разбор|По релевантности|Сиды, качество, размер и риск по названию|Только локально. Проверьте результат перед сохранением. Ollama получает только ваш запрос.|Совпадения",
"en":"RSS assistant|Series “Orbit”, season 2, 1080p, without dubbed|Create rule|Required|Exclude|Test titles, one per line|Fill editor|Check the title, constraints, feed and category names.|No local Ollama models found|Built-in parser|Rank by relevance|Seeds, quality, size and title risk|Local only. Review before saving. Only your prompt goes to Ollama.|Matches",
"de":"RSS-Assistent|Serie „Orbit“, Staffel 2, 1080p, ohne Dub|Regel erstellen|Erforderlich|Ausschließen|Testtitel, einer pro Zeile|Editor ausfüllen|Titel, Filter, Feed und Kategorie prüfen.|Keine lokalen Ollama-Modelle gefunden|Integrierte Analyse|Nach Relevanz|Seeds, Qualität, Größe und Risiko im Titel|Nur lokal. Vor dem Speichern prüfen. Ollama erhält nur die Eingabe.|Treffer",
"es":"Asistente RSS|Serie «Órbita», temporada 2, 1080p, sin doblaje|Crear regla|Obligatorio|Excluir|Títulos de prueba, uno por línea|Rellenar editor|Revisa el título, filtros, fuente y categoría.|No hay modelos locales de Ollama|Análisis integrado|Por relevancia|Semillas, calidad, tamaño y riesgo del título|Solo local. Revisa antes de guardar. Ollama solo recibe tu consulta.|Coincidencias",
"fr":"Assistant RSS|Série «Orbite», saison 2, 1080p, sans doublage|Créer la règle|Requis|Exclure|Titres à tester, un par ligne|Remplir l’éditeur|Vérifiez le titre, les filtres, le flux et la catégorie.|Aucun modèle Ollama local|Analyse intégrée|Par pertinence|Sources, qualité, taille et risque du titre|Uniquement en local. Vérifiez avant d’enregistrer. Seule la demande est transmise à Ollama.|Correspondances",
"it":"Assistente RSS|Serie «Orbita», stagione 2, 1080p, senza doppiaggio|Crea regola|Richiesto|Escludi|Titoli di prova, uno per riga|Compila editor|Verifica titolo, filtri, feed e categoria.|Nessun modello Ollama locale|Analisi integrata|Per rilevanza|Seed, qualità, dimensione e rischio nel titolo|Solo in locale. Verifica prima di salvare. Ollama riceve solo la richiesta.|Corrispondenze",
"pt-BR":"Assistente RSS|Série «Órbita», temporada 2, 1080p, sem dublagem|Criar regra|Obrigatório|Excluir|Títulos de teste, um por linha|Preencher editor|Confira título, filtros, feed e categoria.|Nenhum modelo local do Ollama|Análise integrada|Por relevância|Seeds, qualidade, tamanho e risco no título|Apenas local. Confira antes de salvar. O Ollama recebe apenas a solicitação.|Correspondências",
"pl":"Asystent RSS|Serial «Orbita», sezon 2, 1080p, bez dubbingu|Utwórz regułę|Wymagane|Wyklucz|Tytuły testowe, po jednym w wierszu|Wypełnij edytor|Sprawdź tytuł, filtry, kanał i kategorię.|Brak lokalnych modeli Ollama|Analiza wbudowana|Według trafności|Seedy, jakość, rozmiar i ryzyko w tytule|Tylko lokalnie. Sprawdź przed zapisaniem. Ollama otrzymuje tylko zapytanie.|Dopasowania",
"tr":"RSS asistanı|Dizi «Yörünge», sezon 2, 1080p, hariç dublaj|Kural oluştur|Gerekli|Hariç tut|Her satıra bir test başlığı|Düzenleyiciyi doldur|Başlık, filtre, akış ve kategoriyi kontrol edin.|Yerel Ollama modeli bulunamadı|Yerleşik çözümleyici|İlgililiğe göre|Kaynak, kalite, boyut ve başlık riski|Yalnızca yerel. Kaydetmeden önce kontrol edin. Ollama yalnızca isteğinizi alır.|Eşleşmeler"
}
WORDS = {lang: text.split("|") for lang,text in _TEXT.items()}


class Assistant(QDialog):
    def __init__(self, parent, entries):
        super().__init__(parent)
        self.w = w = WORDS[language()]
        self.categories = [item["name"] for item in entries["categories"]]
        self.feeds = [(item["name"],item["url"]) for item in entries["feeds"]]
        self.setWindowTitle("MrTor · " + w[0])
        self.resize(620,520)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22,18,22,18)
        layout.setSpacing(12)
        note = QLabel(w[12])
        note.setWordWrap(True)
        layout.addWidget(note)
        self.query = QLineEdit()
        self.query.setPlaceholderText(w[1])
        self.query.setMaxLength(512)
        self.query.setAccessibleName(w[0])
        layout.addWidget(self.query)
        self.example = QPushButton(w[1])
        self.example.clicked.connect(lambda: self.query.setText(w[1]))
        layout.addWidget(self.example)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.models = QComboBox()
        self.models.setAccessibleName("Ollama")
        self.models.addItem(w[9], "")
        self.load = QPushButton("Ollama…")
        self.load.clicked.connect(lambda: self.background(assistant.local_models))
        self.run = QPushButton(w[2])
        self.run.setObjectName("primary")
        self.run.clicked.connect(self.generate)
        row.addWidget(self.models, 1)
        row.addWidget(self.load)
        row.addWidget(self.run)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.summary.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.summary)
        self.samples = QPlainTextEdit()
        self.samples.setPlaceholderText(w[5])
        self.samples.setMaximumBlockCount(100)
        layout.addWidget(self.samples)
        self.results = QPlainTextEdit()
        self.results.setReadOnly(True)
        layout.addWidget(self.results)
        self.apply = QPushButton(w[6])
        self.apply.setObjectName("primary")
        self.apply.clicked.connect(self.accept)
        layout.addWidget(self.apply)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.query.textChanged.connect(self.invalidate)
        self.query.returnPressed.connect(self.generate)
        self.models.currentIndexChanged.connect(self.invalidate)
        self.samples.textChanged.connect(self.preview)
        self.run.setDefault(True)
        self.invalidate()

    def invalidate(self):
        self.draft = None
        self.summary.clear()
        self.results.clear()
        self.apply.setEnabled(False)

    def generate(self):
        if self.timer.isActive():
            return
        self.invalidate()
        text = self.query.text()
        model = self.models.currentData()
        if model:
            self.background(assistant.infer, text, model, self.categories, self.feeds)
            return
        try:
            self.show_draft(assistant.parse(text,self.categories,self.feeds))
        except ValueError:
            self.summary.setText(self.w[7])

    def background(self, func, *args):
        self.invalidate()
        self.summary.setText("Ollama · …")
        self.loading = not args
        for widget in (self.query,self.run,self.load,self.models,self.example):
            widget.setEnabled(False)
        future = self.future = Future()
        def work():
            try:
                future.set_result(func(*args))
            except Exception as exc:
                future.set_exception(exc)
        Thread(target=work, daemon=True, name="MrTor-RSS").start()
        self.timer.start(100)

    def poll(self):
        if not self.future.done():
            return
        self.timer.stop()
        for widget in (self.query,self.run,self.load,self.models,self.example):
            widget.setEnabled(True)
        try:
            result = self.future.result()
            if self.loading:
                self.models.clear()
                self.models.addItem(self.w[9],"")
                for name in result:
                    self.models.addItem("Ollama · "+name,name)
                if result:
                    self.models.setCurrentIndex(1)
                else:
                    self.summary.setText(self.w[8])
            else:
                self.show_draft(result)
        except Exception:
            self.summary.setText(self.w[8 if self.loading else 7])

    def show_draft(self, draft):
        self.draft = draft
        lines = [self.w[3]+" · "+", ".join(draft.required),
                 self.w[4]+" · "+(", ".join(draft.rejected) or "—")]
        if draft.category:
            lines.append(tr("Категория")+" · "+draft.category)
        if draft.feed:
            lines.append(tr("Лента")+" · "+next(k for k,v in self.feeds if v==draft.feed))
        self.summary.setText("\n".join(lines))
        self.apply.setEnabled(True)
        self.preview()

    def preview(self):
        if not self.draft:
            return
        samples = [s.strip()[:2048] for s in self.samples.toPlainText().splitlines()[:100] if s.strip()]
        if not samples:
            self.results.setPlainText(self.draft.include+"\n"+self.draft.exclude)
            return
        lines = [("✓  " if self.draft.matches(s) else "×  ")+s for s in samples]
        count = sum(line.startswith("✓") for line in lines)
        self.results.setPlainText(f"{self.w[13]} · {count}/{len(lines)}\n"+"\n".join(lines))

    def accept(self):
        if self.draft:
            super().accept()
