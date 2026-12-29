# MrTor · Arquitetura e recuperação

A janela PySide6 envia comandos a uma thread de trabalho que gerencia a sessão libtorrent e salva as configurações e o estado dos torrents no SQLite. A tabela mostra instantâneos. A WebUI envia solicitações à mesma thread.

```text
PySide6 (window.py) ──┐
                      ├─ worker.py ─ engine.py ─ libtorrent
WebUI (web.py) ───────┘                 │
                                    storage.py ─ SQLite
```

## Data / Downloads

O perfil contém prioridades, caminhos e dados de retomada. O backup do perfil não inclui os arquivos baixados. Faça uma cópia separada. Após uma movimentação interrompida, confira as duas pastas antes de verificar o torrent.

Para mudar de computador, saia com Ctrl+Q e copie a pasta inteira, incluindo Data e Downloads. Mantenha os caminhos absolutos dos arquivos externos. Confira antes de retomar. Configure novamente a inicialização automática e os links magnet.

## MrTor-update.json · SHA-256

Verifique as atualizações na parte inferior da janela. Antes de reiniciar, o MrTor salva o progresso e as pausas e faz backup do banco em Data/Backups. Ative apenas plugins Python de confiança.

[WebUI / JSON API](web-api_PT_BR.md) · [README](../README_PT_BR.txt)
