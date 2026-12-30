## AutoTrigger V10 — v2.3.43

### Arquivos do player que ainda ficavam presos às vezes

- A correção da v2.3.42 não cobria todos os leitores: o **gatilho por TXT** (no estúdio, o próprio
  `MidiaAtual.txt`) lia o arquivo **no instante em que o player gravava**, e cada **XML** era aberto
  assim que criado (reabrindo a cada 50 ms enquanto incompleto).
- Agora o app **percebe a mudança pela lista da pasta, sem abrir o arquivo**, e só abre depois que
  o arquivo **para de mudar**. O gatilho por TXT e o RDS usam **um leitor só**.
- O XML só é aberto depois de assentar; incompleto, é relido com calma.
- Teste com um "player" simulado: gravações que falhavam por causa do app: `MidiaAtual.txt` de 3 em
  800 para **0**; XML de 14 em 2000 para **0**.
- O gatilho por TXT passa a disparar cerca de **0,3 s depois** da gravação (antes, na hora).
- Lendo a pasta **pela rede** (`\\servidor\...`), o `MidiaAtual.txt` ainda é aberto a cada 0,5 s e o
  risco de prender é maior: prefira rodar no mesmo PC do player.

## AutoTrigger V10 — v2.3.42

### O AutoTrigger não prende mais os arquivos do player

- Corrige a leitura do **`MidiaAtual.txt`**, do TXT dos gatilhos e dos **XMLs** do player: o app
  abria esses arquivos de um jeito que impedia o V10 de **apagar, renomear ou trocar** o arquivo
  enquanto o AutoTrigger lia (a gravação do player falhava com "arquivo em uso").
- Agora a leitura usa **compartilhamento total** e fecha o arquivo na hora, depois de ler tudo de
  uma vez. Vale para o TXT dos gatilhos, os XMLs, o RDS em tempo real e a retomada depois de queda.
- O RDS em tempo real **só abre o `MidiaAtual.txt` quando ele muda**, espera ~50 ms para o player
  terminar de gravar e confere de novo a cada 3 s (em pasta de rede, lê a cada 0,5 s). A atualização
  do RDS continua rápida (~0,3 s).
- Teste de estresse (1500 regravações de cada tipo com o app lendo sem parar): antes, 93 / 54 / 53
  gravações do "player" falhavam; agora, 2 / 0 / 0.

## AutoTrigger V10 — v2.3.41

### RDS em tempo real, pelo MidiaAtual.txt do player

- O RDS agora acompanha o **`LOGMIDIA\MidiaAtual.txt`** do player, que o V10 atualiza quando o
  áudio **começa**. Os XMLs do `V10MediaLog` só saem quando o áudio termina (um áudio de atraso),
  então ficam só como reserva.
- **Música:** grava o prefixo + `Artista - Título` (a parte repetida depois do `;` é descartada).
- **Arquivo vazio** (durante comercial) e **vinheta** (nome com "VINHETA"): gravam o **texto fixo**.
- Sem configuração: o app acha o `MidiaAtual.txt` na pasta `LOGMIDIA` ao lado da pasta dos XMLs
  (ou usa o TXT dos gatilhos, se ele for o `MidiaAtual.txt`). Se não achar, usa os XMLs e avisa
  no log. Funciona em pasta de rede; arquivo sumindo ou rede fora **não** conta como "vazio".
- Estado inicial: ao abrir o app, o RDS já nasce com o que está tocando.
- Quando o `MidiaAtual.txt` está em uso, um XML de comercial que chega não muda mais o texto.

## AutoTrigger V10 — v2.3.40

### Pasta do player que não apaga os XMLs: nada é reprocessado

- Corrige um defeito antigo do **log do player**: o app esquecia os XMLs já vistos depois de
  120 s, mesmo com eles ainda na pasta. Em máquinas onde o V10 **não apaga** os XMLs (a pasta
  acumula milhares), ele passava a tratar os XMLs antigos como áudios novos: disparava
  sequências de novo e o RDS percorria o histórico.
- Agora um XML que continua na pasta **nunca é reprocessado**; só se esquece o que sumiu.
- **Rede fora e de volta** (ou pasta inacessível ao abrir o app): o que já estava na pasta não
  é tratado como novo.
- A varredura se adapta a **pastas grandes na rede** (não sobrecarrega o servidor) e o monitor
  continua lendo a pasta mesmo se o aviso instantâneo do Windows falhar.

## AutoTrigger V10 — v2.3.39

### RDS: corrige o arquivo que não atualizava

- **Corrige o RDS parado** (2.3.37 e 2.3.38): o app ignorava os XMLs de "fim de áudio" (tempo
  tocado igual ao total), mas é exatamente assim que o player grava os XMLs no estúdio, então
  nada era escrito. Agora **todo XML do player atualiza o arquivo do RDS**, de início ou de fim.
- Observação: se o player gravar o XML de uma música só quando ela termina, o RDS mostra a
  música que acabou de tocar (uma faixa atrasado).
- A pasta de XMLs do player agora é verificada a cada 0,15 s (antes 0,4 s), para perder menos
  XMLs que o player apaga logo em seguida.

## AutoTrigger V10 — v2.3.38

### RDS: áudios muito curtos não são mais ignorados

- O RDS ignorava como "fim de áudio" qualquer XML em que faltasse menos de 1 s para acabar;
  em um áudio curto (jingle de 3 a 4 s) o XML de começo caía nesse caso e o RDS não mudava.
  Agora só é "fim" quando o tempo tocado é praticamente igual ao total (até 0,1 s de diferença),
  que é como o player marca o XML de fim.

## AutoTrigger V10 — v2.3.37

### RDS: arquivo TXT com o que está tocando

- Nova seção **RDS (arquivo TXT)** em Configurações Globais: a cada áudio que o V10 coloca no
  ar, o AutoTrigger grava um TXT para o codificador de RDS (RadioText).
- O tipo vem da **tag do XML** do player: `<musica>` grava **prefixo + nome do áudio**
  (ex.: `Agora: Artista - Música`); qualquer outra tag (`<comercial>`, vinhetas…) grava o
  **texto fixo** (ex.: o nome da rádio). Sem texto fixo configurado, esses áudios não mudam o arquivo.
- O nome sai limpo: sem extensão, `_` vira espaço, espaços arrumados e **cortado em 64 letras**
  (limite do RadioText; ajustável).
- **Codificação:** ASCII sem acentos (padrão, o mais seguro), ANSI Windows-1252 (com acentos)
  ou UTF-8. Opção de MAIÚSCULAS.
- O XML de **fim** de áudio (tempo tocado = total) é ignorado, para o RDS não voltar a mostrar
  um áudio que já acabou. Só regrava quando o texto muda.
- O arquivo pode ficar **no próprio PC ou numa pasta de rede**; a gravação é atômica e sem quebra
  de linha no fim. Falha de gravação vai só para o log (e avisa quando volta).
- Usa a pasta dos XMLs do player: o RDS funciona mesmo com "Disparar sequências pelos áudios"
  desligado (nesse caso só alimenta o RDS, não dispara sequências).
- Botão **Gravar o texto fixo agora** para testar o arquivo (o RDS vai mostrar de verdade).

## AutoTrigger V10 — v2.3.36

### O app não desmuta mais nada sozinho

- **Fechar o app não desmuta a linha:** ao sair pelo "Sair" da bandeja, o que está mutado
  continua mutado (antes o app desmutava tudo o que tinha mutado). A próxima abertura
  também não desmuta. O log registra o que ficou mutado.
- **Depois de uma queda**, se a sequência não for retomada (o app voltou depois do limite
  ou ela já foi retomada 2 vezes), o que ela mutou **continua mutado** e o log avisa
  ("Depois da queda: … continua(m) mutado(s)"). Antes o app desmutava.
- Quando a sequência **é retomada** depois de uma queda, nada muda: ela continua de onde
  estava e desmuta pelas próprias etapas.
- Saiu o aviso da bandeja "dispositivos foram desmutados ao fechar o app".

## AutoTrigger V10 — v2.3.35

### Atualização que não falha mais quando o Windows limpa a pasta temporária

- Corrige a atualização que falhava com **"não foi possível preparar a instalação
  ([Errno 2] No such file or directory: ...\_MEIxxxx\base_library.zip)"**. O `.exe` guarda
  suas bibliotecas numa pasta temporária (`_MEI...`); uma limpeza de temporários (Windows
  ou antivírus) pode apagá-la com o app aberto, e o app falhava ao carregar algo depois.
- O atualizador agora grava o script de instalação **sem depender dessa pasta**, e o app
  **carrega no início** o que só usaria mais tarde.
- Se a pasta temporária sumir com o app aberto, o **log avisa uma vez** (e sugere reiniciar
  o app quando puder), em vez de a atualização falhar sem explicação.
- A correção vale para as atualizações **a partir desta versão**: quem estiver numa versão
  anterior e vir esse erro deve instalar o instalador desta versão uma vez.

## AutoTrigger V10 — v2.3.34

### Tela inteira na janela

- Corrige a página inicial (detalhe da sequência) que ficava **mais larga que a janela**,
  com barra de rolagem horizontal e botões cortados ("Adicionar etapa", "Duplicar",
  "Excluir"). O que causava:
  - os textos das etapas não encolhiam: agora o que não cabe vira "…" (o texto completo
    aparece ao passar o mouse);
  - **Duplicar** e **Excluir** foram para o cabeçalho, ao lado do nome;
  - a opção "Deixar o áudio terminar antes de contar o atraso" agora encolhe com a janela.
- **Editor de etapa:** a lista de tipos de etapa exigia ~720 px de largura por causa dos nomes
  longos; agora cabe na janela.
- **Configurações Globais:** os eventos de e-mail/Telegram passaram a ficar em duas colunas,
  os botões viraram "Exportar…" e "Importar…" e os textos longos quebram linha, para a página
  caber sem rolagem horizontal.
- A janela passou a ter largura mínima de 1000 px (antes 880), para nenhuma página estourar.
- O botão **Testar liga/desliga** da Mesa X32 continua como na versão anterior.

## AutoTrigger V10 — v2.3.33

### Mesa X32: fader em 0 dB ao ligar + botão de teste

- **Ao ligar um canal, o app coloca o fader em 0 dB antes de ligar** (ligar um canal com
  o fader no mínimo não adianta). Vale para a etapa "Mesa X32 — ligar/desligar canal"
  (quando a ação é Ligar) e para o canal B da etapa "vigiar canal". O fader é ajustado
  com o canal ainda mudo e só depois ele é ligado, sem estalo.
- No editor das duas etapas há a linha **"Ao ligar, colocar o fader em [0 dB]"**: dá para
  mudar o nível ou desmarcar. Etapas já salvas passam a usar 0 dB automaticamente.
- Se a mesa não confirmar o ajuste do fader, o canal é ligado mesmo assim e o log avisa
  ("ATENÇÃO: não consegui colocar o fader em 0 dB").
- Novo botão **🧪 Testar liga/desliga** nas duas etapas: **mexe de verdade na mesa** (pede
  confirmação): desliga o canal, liga com o fader no nível escolhido e **volta ao estado
  original** (ligado/desligado e posição do fader). Se algo falhar no meio, tenta restaurar.
  Se o canal estiver no ar, fica mudo por cerca de 2 s durante o teste.
- O resumo da etapa mostra o nível ("LIGAR · Ch 03 · fader 0 dB") e o ensaio informa o fader.

## AutoTrigger V10 — v2.3.32

### Nova etapa: Mesa X32 — vigiar canal (sem áudio → ligar outro)

- Nova etapa **👂 Mesa X32 — vigiar canal**: durante a sequência, o app **ouve o nível
  de áudio de um canal da X32 (canal A)**. Enquanto o A tiver áudio, nada acontece.
  Se o A ficar **sem áudio** pelo tempo definido, o app **liga o canal B** escolhido
  (canal, bus, DCA, Main…), que **fica ligado**, e a etapa termina.
- Configurável: canal A (1–32), limite de silêncio em dB (padrão **-50 dB**), por
  quanto tempo seguido (padrão **3 s**, de 0,5 a 600 s), canal B e por quanto tempo
  vigiar. Se o tempo de vigia acabar sem o A falhar, nada é ligado.
- **Alerta por Telegram e e-mail** (com o nome do local) quando o B é ligado, ou se
  não foi possível ligá-lo (segue a opção "Erros" das notificações).
- Botão **Testar medidor** no editor: lê o nível do canal por ~1,5 s (só leitura) para
  conferir que a mesa está mandando o medidor.
- Se a mesa não enviar o medidor (rede/IP/OSC), o app avisa no log e **não liga o B**
  (sem medir, não decide). Uma queda curta, menor que o tempo definido, não dispara.
- Depois de uma queda do app, a vigia volta só pelo tempo que faltava. No ensaio, só
  registra o que faria. A etapa entra na exportação/importação de configuração.
- Observação: o formato do medidor foi implementado conforme o protocolo OSC da X32
  e testado em mesa simulada; confira com **Testar medidor** na sua mesa antes de usar.

## AutoTrigger V10 — v2.3.31

### Nova etapa: Mesa X32 — ligar/desligar canal

- Nova etapa **🎚 Mesa X32 — ligar/desligar canal**: a sequência se conecta à mesa
  Behringer X32 / Midas M32 pela rede (OSC, porta 10023) e **liga ou desliga
  (muta) um canal** na hora certa. Alvos: canal 1–32, Aux In, Retorno FX, Bus,
  Matrix, DCA, Main LR e Main Mono.
- O IP e a porta da mesa ficam em Configurações Globais, na seção **Mesa X32**,
  com o botão **Testar conexão** (mostra modelo e firmware da mesa).
- No editor da etapa, **"Ler o nome na mesa"** mostra o nome do canal escolhido
  (só leitura, não altera nada na mesa).
- Cada comando é **confirmado pela mesa** (e repetido se o pacote UDP se perder).
  Se a mesa não responder, o erro aparece no log/alertas e **a sequência continua**.
- No **ensaio** a etapa só registra o que faria, sem enviar nada para a mesa.
- O IP da mesa e as etapas entram na exportação/importação de configuração.
## AutoTrigger V10 — v2.3.30

### Atualização automática de madrugada

- O app agora **procura versão nova e instala sozinho às 4h da manhã**, sem ninguém
  na frente: baixa, troca o `.exe` e reabre. Ligado por padrão; em Configurações
  Globais dá para desligar ou mudar a hora ("Atualizar sozinho de madrugada, às").
- Tenta durante uma janela de **2 h** a partir da hora configurada, uma vez por dia.
  Se não houver rede, repete a cada 10 min; se já estiver na versão mais nova, não
  faz nada.
- **Só instala com nenhuma sequência rodando** (e confere de novo logo antes de
  trocar o `.exe`). Se houver uma rodando, espera terminar até o fim da janela; se
  não terminar, adia para a madrugada seguinte.
- Não tenta quando a pasta do app exige administrador (o UAC ficaria esperando um
  clique): nesse caso avisa e a atualização continua manual.
- A versão nova **avisa por Telegram e e-mail** (com o nome do local) que foi
  atualizada, ou que a atualização não chegou a instalar. Os avisos aparecem no log
  também.
- A atualização com clique (botão no topo) continua funcionando como antes.

## AutoTrigger V10 — v2.3.29

### Identificação do local nos alertas

- Novo campo **Local deste app** (Nome / descrição) em Configurações Globais, para
  quem roda o app em vários lugares saber de onde veio o alerta. Ex.: "Rádio Tua —
  Estúdio 2 (Marau)".
- **Telegram:** a primeira linha de cada alerta passa a ser `📍 <local>`.
  **E-mail:** o assunto ganha o prefixo `[<local>]` e o corpo começa com `Local: <local>`.
  Vale para início, fim, erro/cancelamento e queda/reconexão de stream, e também para
  os botões de teste (que usam o texto digitado, mesmo antes de salvar).
- Com o campo vazio, os alertas continuam exatamente como antes.

## AutoTrigger V10 — v2.3.28

### Atualização que não trava mais em silêncio

- Corrige a atualização que ficava parada em 100% depois de "Download concluído.
  Preparando instalação…". O script de instalação era gravado sempre com o mesmo
  nome na pasta temporária; se essa gravação falhasse (arquivo antigo bloqueado ou
  somente leitura, antivírus), a exceção só ia para o arquivo de log e a tela não
  mostrava nada.
- Agora o script tem **nome único a cada tentativa**, com a pasta de dados do app
  como alternativa; cada falha aparece no log da tela, e se nada puder ser gravado o
  log pede para instalar manualmente.
- O diálogo de atualização se recupera: se a instalação não encerrar o app, o botão
  volta como "Tentar de novo" com a explicação do problema.
- Qualquer erro inesperado em uma thread de fundo (não só na atualização) passa a
  aparecer também no log da tela, não apenas no arquivo.
- A correção vale para as atualizações **a partir desta versão**; quem está numa
  versão anterior e travar deve instalar o instalador desta versão uma vez.

## AutoTrigger V10 — v2.3.27

### Cadastro de streamings

- Nova seção **Streamings cadastrados** em Configurações Globais: cadastre cada
  streaming (nome + URL) **uma vez**.
- Na etapa de **Streaming** de qualquer sequência, escolha o streaming pelo nome na
  lista e defina só o **tempo** e o **ganho**. Dá para continuar digitando uma URL
  manual ("Outra URL").
- **Trocar a URL no cadastro vale para todas as sequências** que usam aquele streaming,
  na hora de rodar. Se você remover um cadastro, as etapas que o usavam continuam com
  a última URL que ele tinha (e o log avisa).
- As etapas que você já tem foram convertidas sozinhas na primeira abertura: URLs
  iguais viram **um** cadastro compartilhado (o nome vem do rótulo, ex.: "Streaming -
  Gaúcha" vira "Gaúcha"; renomeie à vontade). Nada precisa ser refeito.
- O cadastro vai junto na exportação/importação de configurações; ao importar "só
  adicionar as sequências", os streamings que faltam entram no cadastro.
- O resumo da etapa na lista mostra o nome do streaming, e o log mostra
  "[cadastro: nome]" quando a etapa usa um.

## AutoTrigger V10 — v2.3.26

### Duas sequências disparando juntas

- Corrige sequências que iniciavam ao mesmo tempo quando a keyword de uma é o
  começo da keyword de outra (ex.: `…3H` dentro de `…3H45`): o texto "…3H45"
  disparava a 3h **e** a 3h45. Agora, se um texto casa com várias keywords e uma
  está contida em outra, dispara só a **mais específica**. Vale para o arquivo TXT,
  para o log do player e para palavras de espera (`FIM_ESPORTE` x `ESPORTE`).
- O log avisa quando ignora uma keyword por isso ("ignorada: o texto também casa
  com '…' (mais específica)"). Keywords independentes continuam disparando juntas.

## AutoTrigger V10 — v2.3.25

### Correção da queda silenciosa do app (a causa real)

- Os `crash.log` do estúdio mostraram a causa das quedas sem aviso: uma falha
  nativa (`access violation`) quando o Python liberava objetos COM de áudio em
  uma thread diferente da que os criou. Reproduzido em teste e corrigido: esses
  objetos agora só são liberados quando o app fecha. Afetava o mute, a lista de
  placas e o vigia de áudio do stream.
- Se a proteção não puder ser aplicada, o log avisa na abertura.

### Retomada da sequência depois de uma queda

- Se o app cair no meio de uma sequência e voltar (pelo modo "sempre rodando"),
  ele **continua na etapa em que estava**: o stream segue só pelo tempo que
  faltava (com o mesmo ganho), esperas retomam o que faltava, uma espera por
  palavra-chave avança se a palavra já apareceu no TXT, e mute/hotkey repetem.
  Um áudio que estava tocando não é repetido.
- Só retoma se o app voltou em até **3 minutos** (campo novo em Configurações
  Globais; 0 = nunca retomar). Fora disso, ou se a sequência já foi retomada 2
  vezes, o log explica e o app **desmuta o que a sequência tinha mutado**.
- Sair pelo menu da bandeja nunca retoma nada.

### Vigia "sempre rodando" mais confiável

- Corrigido o vigia que reabria o app à toa (com o app vivo) e, depois de 5
  vezes, desistia para sempre. Agora só reabre se o app não der sinal de vida, e
  o contador de reaberturas zera a cada minuto de app estável.

## AutoTrigger V10 — v2.3.24

### Modo "manter sempre rodando"

- Nova opção em Configurações Globais: **Manter sempre rodando (reabrir sozinho
  se fechar)**. Com ela ligada, se o app sumir sem você pedir (queda, "Finalizar
  tarefa"...), um vigia escondido o reabre em alguns segundos. O vigia é
  separado do app e não atrapalha a atualização automática.
- Não reabre quando a saída foi pedida: **Sair** no menu da bandeja, atualização
  automática, desligar/fazer logoff do Windows ou desmarcar a opção.
- Se o app cair ao abrir 5 vezes seguidas sem ficar estável por 2 minutos, o
  vigia desiste (motivo no `keepalive.log`, na pasta de logs). O log do app
  registra "♻ Reaberto automaticamente" a cada reabertura.
- Não substitui **Iniciar com o Windows**: para o app também abrir quando o PC
  ligar, marque as duas opções.

## AutoTrigger V10 — v2.3.23

### Atualização automática sem o erro "Failed to load Python DLL"

- Corrige o erro `Failed to load Python DLL ... python313.dll` que aparecia ao
  reabrir o app depois de atualizar. Não era antivírus: o `.exe` novo herdava o
  ambiente do PyInstaller e reaproveitava a pasta temporária do app antigo, que é
  apagada quando ele fecha. O atualizador agora manda o app novo extrair a
  própria pasta.
- A troca do `.exe` também era tentada uma vez só: se o antigo ainda estivesse
  preso por um instante, a atualização era abandonada em silêncio. Agora tenta
  por até ~40 s.
- A correção vale para o app que faz a atualização: quem atualizar a partir da
  v2.3.22 ou anterior ainda pode ver o erro uma última vez (basta abrir o app de
  novo; o `.exe` novo já está instalado). As atualizações seguintes saem limpas.

### Vigia de stream mudo mais robusto

- Procura a sessão de áudio do app em todas as saídas, não só na selecionada, e
  não deixa uma sessão ilegível de outro programa interromper a busca.
- O log informa em qual placa o áudio está saindo. Se estiver saindo em outra
  que não a selecionada, avisa e tenta mover para a selecionada.
- Quando não consegue medir o áudio, o aviso agora traz o motivo.

## AutoTrigger V10 — v2.3.22

### Mute com a placa certa

- Corrige o mute/unmute que procurava uma placa diferente da selecionada. Se a
  placa gravada no passo não existir neste PC (por exemplo, configuração vinda
  de outro estúdio), o app usa a **placa padrão das Configurações Globais**
  (entrada para mute de entrada, saída para saída) e avisa no log qual usou.
  Quando a placa do passo existe, nada muda.
- O editor de etapa não mostra mais a primeira placa da lista como se fosse a
  escolhida: se a salva não existe neste PC, aparece "⚠ nome (não encontrado)",
  e salvar sem trocar mantém a placa gravada. Escolher outra e salvar corrige o
  passo de vez.

## AutoTrigger V10 — v2.3.21

### Placas de áudio achadas pelo nome

- Corrige o áudio que não saía na placa escolhida em Configurações Globais e o
  erro "Elemento não encontrado" ao mutar. O Windows troca o ID da placa ao
  reinstalar o driver, trocar a porta USB ou usar a configuração de outro PC;
  o app guardava só o ID. Agora **procura a placa pelo nome primeiro** e usa o
  ID salvo só se o nome não for achado. Vale para mute/unmute e para a saída
  do player. O log avisa quando o ID mudou ou quando a placa não está ativa.
- Configurações Globais não mostra mais a primeira placa da lista como se fosse
  a escolhida: se a salva não existe neste PC, aparece "⚠ nome (não encontrado)".

### Stream que fica mudo é reiniciado

- Se o stream ficar **10 segundos mudo**, o app faz stop + play e repete até o
  som voltar (a cada ~15 s). Também reinicia se o stream travar sem entrar em
  "Playing" por 25 s (a queda do VLC já era tratada).
- Alerta por e-mail/Telegram uma vez quando o problema começa (com o motivo) e
  outra quando o som volta. Se o app não conseguir medir o áudio numa reprodução,
  o vigia de mudo fica inativo e o log avisa.

## AutoTrigger V10 — v2.3.20

### Espelho de atualização no Cloudflare

- O app agora também consegue se atualizar pelo Cloudflare, além do GitHub —
  útil quando a rede do estúdio bloqueia o GitHub (era o caso relatado):
  se a checagem no GitHub falhar, o app tenta automaticamente um endereço
  Cloudflare alternativo, sem precisar mexer em nada na configuração.
- Continua tudo automático: se o GitHub responder normalmente, é ele que é
  usado (o Cloudflare é só reserva).

## AutoTrigger V10 — v2.3.19

### Importar configurações

- Novo botão **Importar configurações…** em Configurações Globais, ao lado de
  "Exportar configurações…". Carrega um `.json` exportado antes (ou um `config.json`)
  e pergunta como importar:
  - **Só adicionar as sequências** (padrão): acrescenta as do arquivo às atuais, sem
    mexer em mais nada; nomes repetidos ganham "(importada)".
  - **Substituir tudo:** troca as configurações globais e todas as sequências.
    Antes, salva uma cópia completa da configuração atual
    (`config.antes-da-importacao-<data>.json`, mantém as 5 mais recentes).
- Senha do e-mail e token do Telegram em branco no arquivo **não apagam** os atuais.
- Arquivo inválido (JSON quebrado, não é uma configuração, versão mais nova do app)
  mostra uma mensagem clara e não altera nada. Arquivos de versões antigas são
  convertidos automaticamente.
- Depois de importar, a lista de sequências e a tela são recarregadas e o monitor
  reinicia. Aviso na janela: dispositivos de áudio são do computador de origem e
  talvez precisem ser escolhidos de novo em outro PC.

## AutoTrigger V10 — v2.3.18

### Diagnóstico de quedas e travamentos (permanente)

- **`crash.log`** (na pasta de logs, junto do `autotrigger.log`): se o app cair de
  verdade, grava a pilha de todas as threads, mostrando em que linha do código ele
  estava. Gira sozinho ao passar de ~500 KB.
- **Aviso de sessão anterior:** se o app foi fechado sem terminar normalmente
  (queda, finalizado à força, falta de energia), a abertura seguinte registra um
  aviso no `autotrigger.log`. A atualização automática não gera esse aviso.
- **Vigia de travamento:** se a interface ficar mais de 8 s sem responder, a pilha
  das threads é gravada no `crash.log` e o `autotrigger.log` avisa quando ela volta.
- **Rastro fino no `autotrigger.log`** (linhas com `·`, só no arquivo): cada
  micro-passo do mute e do envio de hotkey (foco da janela, `keyboard.send`...).
  Se o app cair no meio, a última linha `·` mostra até onde chegou.

### Interface

- **Configurações Globais:** seções bem mais separadas (linha fina e mais espaço
  entre elas), e o arquivo TXT ganhou um título próprio ("Gatilho por arquivo TXT").

## AutoTrigger V10 — v2.3.17

- **Origem do gatilho: só "Arquivo TXT" ou "Log do player".** A opção "TXT ou log
  do player" saiu da lista. Sequências já salvas com ela continuam funcionando
  como antes; o item aparece como "(antigo — escolha um)" só enquanto a sequência
  o usa, até você escolher uma das duas.
- **Cards de sequência "suspensos":** sombra e 10 px de folga nas duas laterais,
  sem encostar nas bordas da coluna (a margem de 4 px da v2.3.16 foi desfeita).
  Nomes muito longos são cortados em vez de alargar o card.

## AutoTrigger V10 — v2.3.16

Esta versão **volta ao comportamento da v2.3.14** (gatilhos, log do player,
atraso, Telegram, volume em dB, inicialização) e acrescenta só o abaixo. As
novidades da v2.3.15 ("nome exato do arquivo", `;` no log do player e coluna de
sequências mais larga) foram **retiradas** até serem investigadas.

- **Exportar configurações:** novo botão em Configurações Globais que salva todas
  as configurações e sequências num arquivo `.json`. Pergunta se inclui a senha
  do e-mail e o token do Telegram (por padrão, não -- saem em branco).
- **Visual:** os cards da coluna de sequências ficam mais perto da lateral do app
  (margem de 10 px para 4 px).

## AutoTrigger V10 — v2.3.15

### Keyword "nome exato do arquivo"

- Nova caixa na sequência: **"Nome exato do arquivo (dispensa o ';' no fim)"**.
  Ligada, basta digitar o nome do arquivo (sem extensão e sem `;`) e a keyword
  só dispara quando for **igual ao nome inteiro** -- `ESPORTE 3h15mim` não
  dispara com `ESPORTE 3h` nem com `ESPORTE 4h`. Funciona no TXT (o nome é o
  que vem antes do `;` da linha) e no log do player.
- Desligada (padrão), tudo continua como antes: basta a keyword estar contida
  no texto, e o `;` no fim continua valendo.
- No log do player, terminar a keyword com `;` também casa só quando o nome
  termina ali (sem a extensão), igual ao TXT.
- A mesma palavra pode ter um gatilho "contém" e outro "nome exato" ao mesmo
  tempo, sem um sobrescrever o outro.

### Exportar configurações

- Novo botão **Exportar configurações…** em Configurações Globais: salva todas
  as configurações e sequências num arquivo `.json`. Pergunta se inclui a senha
  do e-mail e o token do Telegram (por padrão, não -- saem em branco).

### Interface

- A coluna de sequências abre 20 px mais larga (a janela também, para o painel
  de detalhe manter o tamanho).

## AutoTrigger V10 — v2.3.14

### Disparo pelo log do player (V10 Player Network)

- Nova origem de gatilho: o app lê os XMLs temporários que o player cria a cada
  áudio em execução e dispara as sequências pelo **nome do arquivo de áudio**.
  Configure em Configurações Globais → "Log do player" (pasta dos XMLs) e, em
  cada sequência, escolha a "Origem do gatilho": TXT, Log do player ou ambos.
- **Deixar o áudio terminar antes de contar o atraso:** a sequência dispara
  quando o áudio entra, espera ele acabar (tempo lido do XML) e só então conta
  o atraso e roda as etapas.
- O atraso das sequências agora usa relógio preciso (antes podia errar até 1 s).

### Ganho de volume no streaming

- A etapa de Streaming ganhou **Ganho de volume em dB** (-40 a +6 dB; 0 dB =
  normal; +6 dB é o máximo que o VLC amplifica).

### Telegram

- **Vários contatos**, cada um com nome, chat_id, botão de teste e opção de
  pausar. O log mostra quem recebeu ou falhou.
- **O chat_id funciona com ou sem o "-"**: se o Telegram recusar, o app tenta
  as outras formas (grupo `-ID`, supergrupo `-100ID`) e lembra a que funcionou.

### Inicialização

- Novas opções em Configurações Globais: **Iniciar com o Windows** e
  **Iniciar minimizado na bandeja**.

## AutoTrigger V10 — v2.3.13

### Alertas por Telegram para vários contatos

- Em Configurações Globais, o campo único de "Chat ID" virou uma **lista de
  contatos**: cada um com **nome** (ex.: "João — plantão"), chat_id, opção de
  pausar, botão de teste individual (📨) e remover (✕).
- O log identifica **quem recebeu ou falhou** ("Telegram enviado para João",
  "Falha ao enviar para Maria: …"). Se um contato falha, os outros continuam
  recebendo.
- Quem já tinha um chat_id configurado é migrado automaticamente para
  "Contato 1", sem perder nada.

### Ganho de volume no streaming

- A etapa de Streaming ganhou o campo **Ganho de volume (0–200%)**: 100% é o
  normal, acima disso amplifica. Aparece no resumo da etapa e no log.
- Vale só para o stream daquela etapa (áudios comuns seguem em 100%) e é
  reaplicado se o stream cair e reconectar. Etapas antigas assumem 100%.

## AutoTrigger V10 — v2.3.12

### Arrastar-e-soltar refeito

- **Alça de arraste dedicada ("≡").** Reordenar sequências/etapas agora só
  acontece segurando essa alça — clicar em qualquer outro ponto do card só
  faz a ação normal (abrir a sequência, editar a etapa) sem risco de mudar
  a ordem sem querer.
- **O card se solta de verdade da lista e acompanha o cursor** durante o
  arraste, com um espaço abrindo ao vivo entre os outros conforme você
  passa por cima deles — em vez de só uma linha indicando onde vai cair.
- **Hover só destaca a borda.** Passar o mouse por cima de um card/etapa
  não preenche mais o fundo; o preenchimento cheio (com cor própria) fica
  reservado só para o card sendo efetivamente arrastado.
- Corrigido um card ficando esticado ocupando a lista inteira quando havia
  poucas sequências.
- **Reescrita a fundo por trás dos panos:** a primeira versão desse recurso
  usava o mecanismo nativo de arrastar-e-soltar do Qt, que se mostrou
  instável nesse cenário (chegou a travar o aplicativo). A lista de
  sequências/etapas agora é controlada na mão (mouse), sem depender desse
  mecanismo — mais previsível e testado antes de publicar.

## AutoTrigger V10 — v2.3.11

### Correção (de verdade, desta vez)

- **"Failed to load Python DLL" ao reabrir sozinho após atualização.**
  A correção anterior (pausa de 3s) não fazia efeito nenhum: descobri, testando
  isoladamente, que o comando `timeout` do Windows **falha silenciosamente**
  quando roda sem um console interativo de verdade — que é exatamente como
  o script de atualização roda. Ou seja, a pausa nunca acontecia.
  Trocado por uma checagem de verdade: o script tenta renomear o `.exe`
  recém-substituído para o próprio nome, em loop — isso falha enquanto o
  antivírus estiver com o arquivo aberto para escanear, e funciona assim que
  for liberado. Testado isoladamente com um arquivo travado de propósito por
  3 segundos: o script esperou exatamente esse tempo e seguiu corretamente
  assim que destravou.

  **Observação:** como a correção está no próprio mecanismo de atualização,
  ela só entra em vigor a partir da *próxima* atualização depois desta — ou
  seja, é possível que a atualização desta versão específica (para quem
  estiver rodando a v2.3.10 ou anterior) ainda mostre o erro passageiro uma
  última vez, mas todas as atualizações futuras a partir daqui devem vir
  limpas.

### Correções anteriores (v2.3.10)

- Arrastar-e-soltar para reordenar sequências/etapas (corrigido).
- Botão "A→Z" para ordenar sequências por nome.
