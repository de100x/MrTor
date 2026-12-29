TEXT = {
"ru":"Проверить файлы на угрозы|Проверка угроз|Проверка не завершена|Высокий риск|Признаков угроз не найдено|Маскировка имени|Потенциально опасный тип|Зашифрованный ZIP|Исполняемый файл под другим расширением|Не удалось проверить|Нет отчёта|Срабатывания и подозрения|Отправить SHA-256 файла в VirusTotal? Ключ API не сохраняется.|Проверять имена, заголовки и ZIP при завершении|Предупреждение|Нужна завершённая загрузка|Отчёт о проверке",
"en":"Scan files for threats|Checking for threats|Scan incomplete|High risk|No indicators found|Disguised name|Potentially dangerous type|Encrypted ZIP|Disguised executable|Could not check|No report|Malicious and suspicious detections|Send this file’s SHA-256 to VirusTotal? The API key is not saved.|Check names, headers and ZIPs on completion|Warning|Complete the download first|Scan report",
"de":"Dateien auf Bedrohungen prüfen|Prüfung läuft|Prüfung unvollständig|Hohes Risiko|Keine Hinweise gefunden|Verschleierter Name|Potenziell gefährlicher Typ|Verschlüsselte ZIP-Datei|Getarnte ausführbare Datei|Prüfung fehlgeschlagen|Kein Bericht|Schädliche und verdächtige Funde|SHA-256 an VirusTotal senden? Der API-Schlüssel wird nicht gespeichert.|Namen, Dateiköpfe und ZIPs nach Abschluss prüfen|Warnung|Download zuerst abschließen|Prüfbericht",
"es":"Analizar archivos en busca de amenazas|Analizando amenazas|Análisis incompleto|Riesgo alto|Sin indicios detectados|Nombre engañoso|Tipo potencialmente peligroso|ZIP cifrado|Ejecutable camuflado|No se pudo analizar|Sin informe|Detecciones maliciosas y sospechosas|¿Enviar SHA-256 a VirusTotal? La clave API no se guarda.|Comprobar nombres, cabeceras y ZIP al finalizar|Advertencia|Completa la descarga primero|Informe de análisis",
"fr":"Analyser les fichiers|Analyse en cours|Analyse incomplète|Risque élevé|Aucun indice détecté|Nom trompeur|Type potentiellement dangereux|ZIP chiffré|Exécutable déguisé|Analyse impossible|Aucun rapport|Détections malveillantes et suspectes|Envoyer le SHA-256 à VirusTotal ? La clé API ne sera pas enregistrée.|Vérifier les noms, en-têtes et ZIP à la fin|Avertissement|Terminez le téléchargement|Rapport d’analyse",
"it":"Analizza i file|Analisi in corso|Analisi incompleta|Rischio elevato|Nessun indizio rilevato|Nome ingannevole|Tipo potenzialmente pericoloso|ZIP cifrato|Eseguibile camuffato|Analisi impossibile|Nessun rapporto|Rilevamenti dannosi e sospetti|Inviare SHA-256 a VirusTotal? La chiave API non viene salvata.|Controlla nomi, intestazioni e ZIP al termine|Avviso|Completa prima il download|Rapporto di analisi",
"pl":"Sprawdź pliki pod kątem zagrożeń|Trwa sprawdzanie|Niepełne skanowanie|Wysokie ryzyko|Brak oznak zagrożeń|Myląca nazwa|Potencjalnie niebezpieczny typ|Zaszyfrowany ZIP|Ukryty plik wykonywalny|Nie udało się sprawdzić|Brak raportu|Wykrycia złośliwe i podejrzane|Wysłać SHA-256 do VirusTotal? Klucz API nie zostanie zapisany.|Sprawdzaj nazwy, nagłówki i ZIP po pobraniu|Ostrzeżenie|Najpierw zakończ pobieranie|Raport skanowania",
"pt-BR":"Verificar ameaças nos arquivos|Verificando ameaças|Verificação incompleta|Alto risco|Nenhum indício encontrado|Nome disfarçado|Tipo potencialmente perigoso|ZIP criptografado|Executável disfarçado|Falha na verificação|Sem relatório|Detecções maliciosas e suspeitas|Enviar SHA-256 ao VirusTotal? A chave de API não será salva.|Verificar nomes, cabeçalhos e ZIP ao concluir|Aviso|Conclua o download primeiro|Relatório da verificação",
"tr":"Dosyaları tehditlere karşı tara|Taranıyor|Tarama tamamlanmadı|Yüksek risk|Tehdit belirtisi bulunamadı|Gizlenmiş ad|Potansiyel olarak tehlikeli tür|Şifreli ZIP|Gizlenmiş yürütülebilir dosya|Kontrol edilemedi|Rapor yok|Kötü amaçlı ve şüpheli tespitler|SHA-256 VirusTotal’a gönderilsin mi? API anahtarı kaydedilmez.|Tamamlandığında adları, başlıkları ve ZIP dosyalarını denetle|Uyarı|Önce indirmeyi tamamlayın|Tarama raporu"
}
TEXT = {lang: labels.split("|") for lang, labels in TEXT.items()}


def describe(findings, lang):
    w = TEXT[lang]
    if not findings:
        return ""
    level = max(item[0] for item in findings)
    head = ("✓ ", "⚠ ", "? ", "⚠ ")[level] + w[(4, 14, 2, 3)[level]]
    lines = [w[code] + " · " + name for _, code, name in sorted(findings, reverse=True) if name]
    return "\n".join([head, *lines])
