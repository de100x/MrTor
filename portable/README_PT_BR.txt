MrTor Portable · Windows 10 (1809+) / 11 · x64
English / Русский / Deutsch / Español / Türkçe / Français / Português (Brasil) / Polski / Italiano

Extraia todo o ZIP em uma pasta com permissão de gravação e execute MrTor.exe. Mantenha a pasta _internal ao lado do programa. Não é preciso instalar o Python.

Ao iniciar pela primeira vez, o MrTor usa um idioma compatível do sistema ou o inglês. A seleção abaixo do logotipo fica salva no perfil. A WebUI e o reprodutor usam o idioma do navegador e têm seu próprio seletor.

Abra um arquivo .torrent ou cole um link magnet. Confira o destino, os arquivos e o espaço livre. A pasta padrão é Downloads. Remover o torrent da lista mantém os arquivos. A exclusão do disco é permanente.

MrTor.exe --add "D:\Downloads\example.torrent"
MrTor.exe --add "magnet:?xt=urn:btih:0123456789abcdef0123456789abcdef01234567"

Para mudar de computador, saia com Ctrl+Q e copie a pasta inteira, incluindo Data e Downloads. Mantenha os caminhos absolutos dos arquivos externos. Confira antes de retomar. Configure novamente a inicialização automática e os links magnet.

Clique na versão na parte inferior. Verificação automática diária. Antes de reiniciar, o MrTor salva o progresso e as pausas e faz backup do banco em Data/Backups. Ative apenas plugins Python de confiança.

Arquitetura e recuperação → docs/architecture_PT_BR.md
WebUI / JSON API → docs/web-api_PT_BR.md
[EN] / [RU] → change.txt
MIT · Licenses · https://t.me/MrTor_channel

Selecione os torrents, clique em “Enviar pela LAN” e mantenha a janela aberta. No outro PC, clique em “Receber pela LAN”, abra a imagem do código QR e escolha uma pasta. Compartilhe o código de uso único apenas com o destinatário (validade de 5 minutos). As partes verificadas são copiadas e os originais são preservados.

Biblioteca de mídia
Ative a organização nas configurações gerais antes de adicionar torrents. Ao concluir o download, os filmes, séries e músicas são organizados na pasta de destino ou de downloads. Clique com o botão direito em um torrent ativo e completo para visualizar ou desfazer a última renomeação. A pesquisa opcional no TMDB exige um token de leitura.

Transmitir para a TV
Em Arquivos, clique com o botão direito no vídeo e escolha “Transmitir para a TV”. Selecione um receptor DLNA ou Chromecast na mesma rede IPv4 confiável. Mantenha a janela aberta. Os blocos verificados são enviados por HTTP durante o download. Parar encerra a transmissão. Sem transcodificação.

Verificar ameaças nos arquivos
Após o download, o MrTor verifica localmente nomes, cabeçalhos e entradas ZIP. Ative o Microsoft Defender em Geral. O risco alto pausa o torrent e a verificação incompleta bloqueia a organização. Clique com o botão direito para ver o relatório ou repetir a análise. Em Arquivos, o VirusTotal envia a pedido apenas o SHA-256 com sua chave de API. O hash pode identificar o arquivo. A marca de verificação não garante segurança.

VPN · Kill Switch
Conecte a VPN e selecione o adaptador em Configurações → VPN · Kill Switch. A barra de status indica vínculo ou bloqueio. Pausas manuais são mantidas. Em outro PC selecione o adaptador novamente. A proteção vale para o MrTor. Verifique firewall, DNS e rotas divididas separadamente. Selecione uma VPN IPv4 com túnel completo. As transferências pausam até a rota voltar. IPv6, RSS, busca, atualizações, APIs externas, LAN, TV e acesso remoto à WebUI ficam desativados.

MrTor · PWA / Web Push
Abra a WebUI no celular via HTTPS com certificado confiável. Adicione à tela inicial, abra o aplicativo e entre. Em Instalação e notificações, escolha downloads concluídos, erros ou alertas de segurança. Permita notificações e faça um teste. Mantenha MrTor e WebUI em execução no PC. Web Push requer Internet e fica desativado com VPN Kill Switch. Sair remove a inscrição deste dispositivo.

Telegram
Siga o MrTor para receber novidades e dicas. A inscrição é opcional. https://t.me/MrTor_channel

Crie um bot exclusivo com @BotFather. Separe os IDs numéricos com vírgulas. Envie /start no privado. O token fica vinculado ao usuário do Windows. VPN Kill Switch desativa o bot. Insira o token em Configurações → Telegram e ative o bot. /list envia nomes ao Telegram. Use o ID curto para pausar e retomar. As notificações não incluem nomes nem caminhos. Mantenha o MrTor ativo. Em outro PC digite o token novamente. Não compartilhe o token.
/start · /help · /test
/list 1 · /add magnet:?…
/pause ID · /resume ID
/limit 1024 256 · ↓ ↑ KiB/s
/limit 0 0 · Zero remove o limite adicional

Assistente RSS
Em Configurações → Regras RSS → Adicionar, abra o assistente RSS. Descreva a regra e cole um título por linha. Confira os resultados, preencha o editor, verifique feed, categoria e pasta e salve. A primeira regra correspondente é aplicada. A análise integrada funciona offline. Para usar IA, inicie o Ollama e escolha um modelo GGUF local. A busca considera seeds, qualidade, tamanho e risco no título sem analisar arquivos.
Série «Órbita», temporada 2, 1080p, sem dublagem

Agendamento inteligente
Ative os perfis semanais e o modo agendado no menu de velocidade. Escolha dias, horários e limites ou pausa. Para períodos noturnos, escolha o dia inicial. Vale o limite mais restritivo. Ative jogos e chamadas separadamente. O ditado nos navegadores listados também conta. Os limites anteriores voltam ao final. Separe os nomes .exe por vírgulas. O Windows detecta jogos em primeiro plano e uso do microfone. Horários iguais cobrem o dia inteiro. 0 indica ausência de limite.

Legendas
O OpenSubtitles recebe hashes e idiomas de todos os vídeos ativos concluídos. A chave de API é obrigatória e o login é opcional. Desativado com proteção VPN. Ative a busca nas configurações e informe os idiomas (pt-br,en). Uma correspondência de hash é salva junto ao vídeo como Film.pt-br.srt sem substituir arquivos. Consulte o registro. Em outro PC, insira a chave novamente. As cotas do serviço se aplicam.
https://www.opensubtitles.com/consumers

Sincronização de perfil · Argon2id / AES-256-GCM
No menu de torrents crie uma cópia no OneDrive ou Syncthing. A senha (mínimo de 12 caracteres) não é salva. Mescle o .mrtorprofile no segundo PC com a mesma senha e depois a nova versão no primeiro. A sincronização manual abrange aparência, limites, horários, categorias, etiquetas, RSS e torrents. Os caminhos locais são mantidos por padrão. Credenciais, VPN, WebUI e arquivos ficam no PC. Use cópias confiáveis, pois contêm URLs RSS e de rastreadores. Os backups em profile-backups usam a mesma senha. Um backup local é criado antes da mesclagem. Novos torrents ficam pausados. Regras RSS ativas podem iniciar downloads. Exclusões não são sincronizadas.

Diagnósticos de conexão
Abra o diagnóstico no menu de velocidade. Compare as portas configurada e real, TCP/UDP para IPv4 e IPv6 e os resultados UPnP/NAT-PMP. Informe o IPv4 WAN do roteador. 100.64.0.0/10 sugere CGNAT e um IP privado pode indicar NAT duplo. Confira o redirecionamento com a VPN. Copie o relatório sem IP. Mantenha um torrent ativo. Reinicie a medição e conecte um par de outra rede. A ausência de eventos não prova que a porta está fechada.

Downloads externos
Use apenas conteúdo autorizado e programas confiáveis. Arquivos HTTPS diretos são aceitos. Em Importar e exportar cole um link do Internet Archive (/details/…) ou PeerTube (/w/…). Liste os arquivos, escolha arquivo e pasta e baixe. Para yt-dlp selecione seu yt-dlp.exe. Arquivos individuais sem HLS, DRM ou combinação de faixas. Desativado com proteção VPN do MrTor. Fechar a janela não cancela o download. Os programas usam suas permissões. Para MrTor JSON v1 escolha seu executável. Argumentos e saída UTF-8 abaixo.
plugin.exe --mrtor-resolve https://example.org/item
{"version":1,"files":[{"name":"demo.mp4","url":"https://example.org/demo.mp4","size":12345,"label":"720p"}]}

Saúde dos torrents e discos
Menu de velocidade. SMART depende de permissões e drivers. Aviso após 30 minutos sem sementes nem download. SHA-256 lê arquivos do mesmo tamanho. TXT inclui caminhos locais. Confira os caminhos. Nada é excluído automaticamente.

Temas
Escolha OldSchool ou RetroAmp nas configurações de aparência.

Reprodutor
Abra áudio ou vídeo em Arquivos. F11 alterna a tela cheia. PNG salva uma imagem junto ao vídeo. A lista inclui as faixas selecionadas para download. É possível escolher áudio e legendas integrados.

Visualização WebGL opcional
A visualização integrada funciona sem Qt WebEngine. Para o efeito fluido, baixe o módulo da mesma versão em Releases do MrTor no GitHub. Feche o MrTor com Ctrl+Q. Extraia o arquivo na pasta que contém MrTor-Portable e mescle as pastas. Abra o MrTor e reproduza um áudio. O MrTor mantém o módulo compatível ao atualizar. Se for preciso substituí-lo, pede autorização para baixar. Se recusar, a versão atual será mantida.
MrTor-WebGL-2.0.0-Windows-x64.zip
https://github.com/de100x/MrTor/releases
docs/v2/PT_BR/player.md
