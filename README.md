# <img src="assets/icon.png" width="40" align="absmiddle" alt="Discord Media Censor icon"> Discord Media Censor

Aplicativo desktop em Python para Windows que adiciona um **frame inicial de aviso** (capa censurada) em **imagens e vídeos** antes de postar no Discord.

Ideal para servidores em que alguns membros deixam a revelação automática de spoilers ativada: como o Discord exibe o 1º frame do vídeo como miniatura antes do clique, o conteúdo fica protegido e ainda mostra a classificação e um comentário opcional sobre o que há dentro.

---

## Por que este app existe?

No Discord, mesmo em canais que permitem conteúdo sensível ou adulto, muita gente deixa a **revelação automática de spoilers** ativada. Esse app nasceu para evitar que desavisados se deparem com conteúdo que não querem ver - colocando um aviso claro (e descrição opcional) já no primeiro frame antes do play.

---

## Capturas de tela

### Interface principal
![Interface do Discord Media Censor](assets/app-interface.png)

### Bandeja, Atalho Global e Fila
![Configurações de Bandeja, Atalho Global e Fila](assets/tray-hotkey-settings.png)

### Exemplos de capas geradas
![Exemplos de capas nos modos +18 Vídeo, +16, +14 e Spoiler](assets/cover-modes.png)

---

## Principais recursos

- **Imagens e vídeos na mesma fila**
  - Imagens: `.png`, `.jpg`, `.jpeg`, `.webp`, `.bmp`, `.gif`, `.tif`, `.tiff`, `.jfif`
  - Vídeos: `.mp4`, `.mov`, `.webm`, `.mkv`, `.avi`, `.m4v`, `.wmv` (preserva duração completa e trilha de áudio com silêncio sincronizado durante a capa; adiciona o selo `▶ VÍDEO • M:SS` na capa e subtítulo indicando vídeo)
- **5 modos de classificação da capa**
  - `+18` (vermelho `#da373c` - `*_18plus.mp4`)
  - `+16` (laranja `#ed7d2b` - `*_16plus.mp4`)
  - `+14` (âmbar `#f0b232` com texto escuro - `*_14plus.mp4`)
  - `Sensível` (magenta `#c83e74`, selo `!!` - `*_sensivel.mp4`)
  - `Spoiler` (azul Discord `#5865f2`, selo `!` - `*_spoiler.mp4`)
- **Layout pensado para o player do Discord**
  - Selo e título posicionados no topo (cabeçalho compacto horizontal automático em imagens mais baixas/largas).
  - Centro livre para não ficar atrás do botão de Play (`▶`).
  - Card de comentário ancorado na base, crescendo para cima conforme o número de linhas e com ajuste de fonte **automático** ou **manual** (`16–120 px`).
  - Fundo borrado ativado por padrão (também pode alternar para fundo sólido escuro).
- **Barra inferior opcional para os controles do vídeo**
  - Faixa extra abaixo da imagem/vídeo para que a barra de progresso e os botões do player do Discord não cubram o conteúdo.
  - Checkbox para ativar/desativar, seletor de cor com contraste automático (texto claro/escuro), campo de texto e menu **Presets ▾**.
- **Prévia ao vivo**
  - Mostra exatamente o 1º frame com guias translúcidos do botão `▶` e da barra inferior (os guias não são gravados no vídeo).
- **Fila com miniaturas**
  - Lista rolável com miniatura `44×44`, nome do arquivo, resolução (e duração para vídeos), indicador `▶` nos vídeos e botão `×` para remover cada item.
- **Entrada e envio rápidos no Windows**
  - Arrastar e soltar nativo via Win32 Unicode (`WM_DROPFILES`), seleção por diálogo ou `Ctrl+V` (imagens e arquivos do clipboard; colagem normal de texto continua funcionando nos campos de entrada).
  - Botão **Copiar p/ Discord (Ctrl+V)** usando `CF_HDROP` para colar o `.mp4` gerado direto no chat. Quando há mídias na fila, pergunta se deseja limpar a lista após copiar, com opção para limpar automaticamente sem exibir o popup novamente (também configurável no modal de Bandeja/Atalho).
- **Bandeja do sistema (System Tray) e atalho global customizável**
  - Minimizar a janela (quando ativado) ou clicar em **▾ Tray** envia o app para a bandeja do sistema do Windows: clique esquerdo/duplo restaura a interface, clique direito abre o menu (**Abrir Discord Media Censor**, **Abrir e colar mídia**, **Sair**) e o ícone é restaurado automaticamente se o Explorer reiniciar.
  - Atalho global do Windows (`Ctrl+Shift+V` por padrão, customizável em **⚙ Ctrl+Shift+V** → **Gravar atalho** / **Padrão**) que restaura/foca a janela e cola a mídia da área de transferência. Se já houver itens na fila, pergunta entre **Limpar e colar**, **Manter e adicionar** ou **Cancelar**.
- **Histórico de frases por modo com autocomplete**
  - Salva automaticamente até `30` frases por faixa (`+18`, `+16`, `+14`, `Sensível`, `Spoiler`) em `config.json`.
  - Popup de sugestões ao digitar, botão **Frases ▾** (`Ctrl+Espaço`), salvar manualmente, apagar frase individual (`×`) e limpar apenas o modo atual.
- **Configurações persistentes e auto-limpeza segura**
  - Todas as opções são salvas e restauradas automaticamente em `config.json`.
  - Limpeza automática ativada por padrão (`1` dia / máximo `5` arquivos), rastreando apenas os `.mp4` gerados pelo próprio app (além de arquivos legados com os sufixos conhecidos dentro de `./output`), protegendo o lote recém-gerado e sem tocar em arquivos externos.
- **Setup automático (`.venv` + FFmpeg)**
  - O `iniciar.bat` cria a `.venv`, instala `Pillow` e `imageio-ffmpeg` (FFmpeg embutido, sem exigir instalação no PATH) e inicia o app sempre pelo Python da `.venv`.

---

## Requisitos

- **Windows 10/11**
- **Python 3** instalado (com `python` ou `py -3` disponível apenas para criar a `.venv`)
- Conexão com a internet na primeira execução para instalar as dependências em `requirements.txt`

> **Nota:** o FFmpeg já é provisionado automaticamente via `imageio-ffmpeg` dentro da `.venv`. Caso nenhum binário esteja disponível (local `./bin/ffmpeg.exe`, embutido ou no PATH), o app também tenta baixar automaticamente a build oficial *essentials* para `./bin/ffmpeg.exe`.

---

## Como usar

1. Dê duplo clique em **`iniciar.bat`** (na primeira vez ele cria a `.venv` e instala `pillow` e `imageio-ffmpeg`; nas próximas abre imediatamente).
   - Você também pode arrastar imagens/vídeos diretamente sobre o `iniciar.bat`.
2. Adicione mídias arrastando para a janela, clicando na área de drop, pressionando `Ctrl+V` ou usando o atalho global `Ctrl+Shift+V` (customizável em **⚙ Ctrl+Shift+V**) para abrir/restaurar do tray e já colar direto da área de transferência.
3. Escolha o **modo da capa**, ajuste o título, o comentário opcional (e fonte `Auto`/manual), durações, fundo borrado e a barra inferior.
4. Clique em **Gerar Vídeo(s) MP4** (`Ctrl+Enter`).
5. Clique em **Copiar p/ Discord (Ctrl+V)** e cole direto no chat, ou use **Abrir Pasta**. Se houver itens na fila, você pode optar por limpá-la na hora (ou marcar para limpar automaticamente nas próximas vezes).
6. Para deixar rodando em segundo plano, minimize a janela ou clique em **▾ Tray**.

### Atalhos de teclado

| Atalho | Ação |
| --- | --- |
| `Ctrl+Shift+V` (global, customizável) | Abrir/restaurar a interface (mesmo no tray) e colar mídia do clipboard |
| `Ctrl+Enter` | Gerar vídeo(s) MP4 da fila |
| `Ctrl+V` | Colar imagem ou lista de arquivos da área de transferência |
| `Ctrl+Espaço` | Abrir frases salvas do modo atual |
| `↑` / `↓` | Navegar nas sugestões de autocomplete |
| `Tab` | Aplicar a sugestão selecionada |
| `Esc` | Fechar o popup de frases/autocomplete |

---

## Estrutura do projeto

```text
.
├── assets/
│   ├── app-interface.png        # Screenshot da interface principal
│   ├── cover-modes.png          # Exemplos de capas geradas
│   ├── icon.ico                 # Ícone do app para Windows (multi-resolução)
│   ├── icon.png                 # Ícone do app em PNG (256×256)
│   └── tray-hotkey-settings.png # Screenshot do modal de Bandeja, Atalho Global e Fila
├── .gitignore              # Regras de arquivos ignorados (Python + arquivos locais)
├── iniciar.bat             # Bootstrapper automático (.venv + pip + launcher sem console)
├── LICENSE                 # Licença MIT
├── main.py                 # Interface Tkinter, renderização Pillow, FFmpeg e helpers Win32
├── requirements.txt        # pillow>=10.0.0 e imageio-ffmpeg>=0.5.0
└── README.md               # Documentação
```

Arquivos/pastas gerados localmente em tempo de execução (não devem ser enviados ao Git): `.venv/`, `config.json`, `output/`, `bin/` e `__pycache__/`.

---

## Detalhes técnicos de saída

- **Codec de vídeo:** H.264 (`libx264`, profile `main`, level `4.0`, `yuv420p`, `+faststart`)
- **Áudio (para vídeos de entrada com áudio):** AAC `128 kbps`, estéreo `48 kHz` com silêncio inserido durante o frame de capa
- **Dimensões:** sempre pares, respeitando orientação EXIF/rotação; lado maior limitado a `1920 px` (ou ajustado para incluir a barra inferior sem ultrapassar `1920 px`)
- **Duração padrão para imagens:** `0,5 s` de capa + `3,0 s` de imagem (`30 fps`)
- **Compatibilidade Tk 9.0 / Python 3.14:** drag-and-drop nativo via subclassing `WM_DROPFILES` em `ctypes`, além de System Tray (`Shell_NotifyIconW`) e atalho global (`RegisterHotKey`) em thread Win32 dedicada desacoplada com `queue.Queue` (sem depender de `tkinterdnd2`, `windnd` ou pacotes extras).

---

## Licença

Este projeto está licenciado sob a **Licença MIT** - veja o arquivo [LICENSE](LICENSE) para detalhes.
