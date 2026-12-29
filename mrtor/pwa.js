const mobileText = {
ru:'Установка и уведомления|Установить MrTor|В меню браузера выберите «На главный экран». На iPhone откройте «Поделиться» и запустите приложение с экрана «Домой».|Загрузка завершена|Ошибка загрузки|Событие безопасности|Включить уведомления|Сохранить|Отключить|Уведомления включены|Уведомления отключены|Разрешите уведомления в браузере или настройках телефона.|Нужны доверенный HTTPS и поддержка Web Push.|Не удалось сохранить. Проверьте подключение и войдите снова.|Отключено в режиме VPN|Нет связи с MrTor|Повторить',
en:'Install and notifications|Install MrTor|Choose Add to Home Screen in your browser menu. On iPhone use Share, then open the app from the Home Screen.|Download complete|Download error|Security alert|Enable notifications|Save|Turn off|Notifications on|Notifications off|Allow notifications in browser or phone settings.|Trusted HTTPS and Web Push support are required.|Could not save. Check the connection and sign in again.|Disabled in VPN mode|MrTor is offline|Retry',
de:'Installation und Benachrichtigungen|MrTor installieren|Im Browsermenü zum Startbildschirm hinzufügen. Auf dem iPhone über Teilen hinzufügen und dort öffnen.|Download abgeschlossen|Downloadfehler|Sicherheitsmeldung|Benachrichtigungen aktivieren|Speichern|Deaktivieren|Benachrichtigungen aktiv|Benachrichtigungen aus|Benachrichtigungen im Browser oder auf dem Telefon erlauben.|Vertrauenswürdiges HTTPS und Web Push erforderlich.|Verbindung prüfen und erneut anmelden.|Im VPN-Modus deaktiviert|MrTor nicht erreichbar|Erneut versuchen',
es:'Instalación y notificaciones|Instalar MrTor|Elige Añadir a pantalla de inicio. En iPhone usa Compartir y abre la aplicación desde la pantalla de inicio.|Descarga completada|Error de descarga|Alerta de seguridad|Activar notificaciones|Guardar|Desactivar|Notificaciones activadas|Notificaciones desactivadas|Permite las notificaciones en el navegador o el teléfono.|Se necesitan HTTPS de confianza y Web Push.|Comprueba la conexión e inicia sesión de nuevo.|Desactivado en modo VPN|Sin conexión con MrTor|Reintentar',
fr:'Installation et notifications|Installer MrTor|Choisissez Sur l’écran d’accueil. Sur iPhone utilisez Partager puis ouvrez l’application depuis l’écran d’accueil.|Téléchargement terminé|Erreur de téléchargement|Alerte de sécurité|Activer les notifications|Enregistrer|Désactiver|Notifications activées|Notifications désactivées|Autorisez les notifications dans le navigateur ou sur le téléphone.|HTTPS de confiance et Web Push requis.|Vérifiez la connexion et reconnectez-vous.|Désactivé en mode VPN|MrTor hors ligne|Réessayer',
it:'Installazione e notifiche|Installa MrTor|Scegli Aggiungi alla schermata Home. Su iPhone usa Condividi e apri l’app dalla schermata Home.|Download completato|Errore di download|Avviso di sicurezza|Attiva notifiche|Salva|Disattiva|Notifiche attivate|Notifiche disattivate|Consenti le notifiche nel browser o sul telefono.|Servono HTTPS attendibile e Web Push.|Verifica la connessione e accedi di nuovo.|Disattivato in modalità VPN|MrTor non raggiungibile|Riprova',
'pt-BR':'Instalação e notificações|Instalar MrTor|Escolha Adicionar à tela inicial. No iPhone, use Compartilhar e abra o aplicativo pela tela inicial.|Download concluído|Erro no download|Alerta de segurança|Ativar notificações|Salvar|Desativar|Notificações ativadas|Notificações desativadas|Permita notificações no navegador ou no celular.|Requer HTTPS confiável e Web Push.|Confira a conexão e entre novamente.|Desativado no modo VPN|MrTor offline|Tentar novamente',
pl:'Instalacja i powiadomienia|Zainstaluj MrTor|Wybierz Dodaj do ekranu głównego. Na iPhonie użyj Udostępnij i otwórz aplikację z ekranu głównego.|Pobieranie zakończone|Błąd pobierania|Alert bezpieczeństwa|Włącz powiadomienia|Zapisz|Wyłącz|Powiadomienia włączone|Powiadomienia wyłączone|Zezwól na powiadomienia w przeglądarce lub telefonie.|Wymagany zaufany HTTPS i Web Push.|Sprawdź połączenie i zaloguj się ponownie.|Wyłączone w trybie VPN|Brak połączenia z MrTor|Ponów',
tr:'Kurulum ve bildirimler|MrTor uygulamasını yükle|Ana ekrana ekle seçeneğini kullanın. iPhone’da Paylaş menüsünden ekleyip ana ekrandan açın.|İndirme tamamlandı|İndirme hatası|Güvenlik uyarısı|Bildirimleri etkinleştir|Kaydet|Kapat|Bildirimler açık|Bildirimler kapalı|Tarayıcı veya telefon ayarlarından bildirimlere izin verin.|Güvenilir HTTPS ve Web Push gereklidir.|Bağlantıyı kontrol edip tekrar giriş yapın.|VPN modunda kapalı|MrTor çevrimdışı|Tekrar dene'
};
const pushTest = {
  ru:'Пробное уведомление|Запрос принят push-службой|Доставка не подтверждена',
  en:'Test notification|Accepted by push service|Delivery not confirmed',
  de:'Testbenachrichtigung|Vom Push-Dienst angenommen|Zustellung nicht bestätigt',
  es:'Notificación de prueba|Aceptada por el servicio push|Entrega sin confirmar',
  fr:'Notification de test|Acceptée par le service push|Livraison non confirmée',
  it:'Notifica di prova|Accettata dal servizio push|Consegna non confermata',
  pl:'Powiadomienie testowe|Usługa push przyjęła żądanie|Brak potwierdzenia dostarczenia',
  'pt-BR':'Notificação de teste|Aceita pelo serviço push|Entrega não confirmada',
  tr:'Test bildirimi|Bildirim servisi kabul etti|Teslimat doğrulanmadı'
};
function mobileWords(tag) {
  return (mobileText[tag] || mobileText[tag?.split('-')[0]] || mobileText.en).split('|');
}
if (typeof document !== 'undefined') (async () => {
  const language = document.documentElement.lang;
  const w = mobileWords(language);
  const el = id => document.getElementById(id);
  const status = n => { if (el('push-status')) el('push-status').textContent = w[n]; };
  const button = el('install');
  if (button) {
    el('push-title').textContent = w[0];
    if (!matchMedia('(display-mode: standalone)').matches && !navigator.standalone)
      el('install-guide').textContent = w[2];
    window.addEventListener('beforeinstallprompt', event => {
      event.preventDefault();
      button.textContent = w[1];
      button.hidden = false;
      button.onclick = async () => { button.hidden = true; await event.prompt(); };
    });
  }
  if (!isSecureContext || !navigator.serviceWorker) return status(12);
  await navigator.serviceWorker.register('/sw.js', {updateViaCache:'none'});
  if (!button) return;
  if (!window.PushManager || !window.Notification) return status(12);
  const reg = await navigator.serviceWorker.ready;
  const save = el('subscribe'), remove = el('unsubscribe'), options = el('push-options');
  const test = el('test-push'), messages = (pushTest[language] || pushTest.en).split('|');
  test.textContent = messages[0];
  const api = async data => {
    const response = await fetch('/push', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)});
    if (!response.ok) throw Error(response.status);
    return response.json();
  };
  let sub = await reg.pushManager.getSubscription();
  const config = await api({action:'status',endpoint:sub?.endpoint || ''});
  const kinds = ['complete','error','security'];
  const selected = () => [...options.querySelectorAll('input:checked')].map(i => i.value);
  const controls = active => {
    test.hidden = !active || !config.enabled;
    remove.hidden = !active;
    save.hidden = options.hidden = !config.enabled;
    save.textContent = w[active ? 7 : 6];
    remove.textContent = w[8];
    status(!config.enabled ? 14 : active ? 9 : 10);
  };
  kinds.forEach((value,i) => {
    const label = document.createElement('label'), box = document.createElement('input');
    box.type = 'checkbox'; box.value = value;
    box.checked = !config.kinds.length || config.kinds.includes(value);
    box.onchange = () => { save.disabled = !selected().length; };
    label.append(box,w[i+3]); options.append(label);
  });
  controls(config.kinds.length > 0);
  test.onclick = async () => {
    test.disabled = true;
    try {
      const {status:code} = await api({action:'test',endpoint:sub.endpoint});
      if (code === 404 || code === 410) {
        await sub.unsubscribe(); sub = null; controls(false);
      }
      el('push-status').textContent = code >= 200 && code < 300 ? messages[1] : messages[2] + (code ? ' · HTTP '+code : '');
    } catch { status(13); }
    finally { test.disabled = false; }
  };
  const key = Uint8Array.from(atob(config.key.replace(/-/g,'+').replace(/_/g,'/').padEnd(88,'=')), c => c.charCodeAt(0));
  save.onclick = async () => {
    save.disabled = remove.disabled = true;
    try {
      if (await Notification.requestPermission() !== 'granted') return status(11);
      if (sub && sub.options.applicationServerKey &&
          String(new Uint8Array(sub.options.applicationServerKey)) !== String(key)) {
        await sub.unsubscribe(); sub = null;
      }
      sub ||= await reg.pushManager.subscribe({userVisibleOnly:true, applicationServerKey:key});
      await api({action:'subscribe', subscription:sub.toJSON(), lang:language, kinds:selected()});
      controls(true);
    } catch { status(13); }
    finally { save.disabled = !selected().length; remove.disabled = false; }
  };
  window.mrtorUnsubscribe = async () => {
    if (sub) {
      try { await api({action:'remove', endpoint:sub.endpoint}); }
      finally { await sub.unsubscribe(); sub = null; }
    }
    controls(false);
  };
  remove.onclick = () => window.mrtorUnsubscribe().catch(() => status(13));
})().catch(() => {
  const status = document.getElementById('push-status');
  if (status) status.textContent = mobileWords(document.documentElement.lang)[13];
});
