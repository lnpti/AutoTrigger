"""
Monitores de disparo (gatilhos) do AutoTrigger.

Duas origens, ambas casando o texto contra as keywords registradas
("keyword contida no texto", sem diferenciar maiúsculas):

  - "txt":      um arquivo TXT monitorado (conteúdo inteiro, só dispara quando
                o conteúdo MUDA).
  - "medialog": uma pasta onde o V10 Player Network cria, para cada áudio que
                entra em execução, um XML temporário (~2 s de vida). Cada XML
                é um evento: o texto casado é o NOME DO ARQUIVO de áudio.

v2: register/unregister de keywords em tempo de execução, por origem.
"""
import ntpath
import os
import re
import threading
import time
import xml.etree.ElementTree as ET

from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

import sharedfile

SOURCE_TXT = "txt"
SOURCE_MEDIALOG = "medialog"


class _Router:
    """Mapas keyword -> callback por origem + despacho do texto recebido."""

    def __init__(self, log):
        self._log = log
        self._lock = threading.Lock()
        self._maps = {SOURCE_TXT: {}, SOURCE_MEDIALOG: {}}

    def add(self, keyword: str, callback, source: str):
        with self._lock:
            self._maps[source][keyword.strip().upper()] = callback

    def remove(self, keyword: str, source: str | None = None):
        kw = keyword.strip().upper()
        with self._lock:
            for src, m in self._maps.items():
                if source is None or src == source:
                    m.pop(kw, None)

    def clear(self):
        with self._lock:
            for m in self._maps.values():
                m.clear()

    def dispatch(self, source: str, content_upper: str, ctx: dict | None = None):
        """Chama os callbacks casados. Na origem "medialog" o callback recebe
        `ctx` (dados do áudio: nome, remaining_s...); na "txt", nenhum argumento."""
        with self._lock:
            matched = [
                (kw, cb) for kw, cb in self._maps[source].items()
                if kw and kw in content_upper
            ]
        # Keyword contida em OUTRA keyword que também casou ("…3H" dentro de "…3H45"):
        # vale só a mais específica. Sem isso, o texto "…3H45" disparava a sequência
        # 3h E a 3h45 ao mesmo tempo (visto nos logs do estúdio: 3h+3h30min, 4h+4h15min).
        names = [kw for kw, _ in matched]
        specific = [(kw, cb) for kw, cb in matched
                    if not any(kw != other and kw in other for other in names)]
        for kw, _cb in matched:
            if all(kw != k for k, _ in specific):
                longer = next(o for o in names if o != kw and kw in o)
                self._log(f"↳ Keyword '{kw}' ignorada: o texto também casa com '{longer}' "
                          f"(mais específica).")
        matched = specific
        for kw, cb in matched:
            self._log(f"▶ Keyword: '{kw}'")
            args = (ctx or {},) if source == SOURCE_MEDIALOG else ()
            threading.Thread(target=cb, args=args, daemon=True, name=f"kw-{kw[:8]}").start()


# ── origem log do player (XMLs temporários) ───────────────────────────────────

def _decode(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")  # nomes com acento


_XML_DECL = re.compile(r"^\s*<\?xml[^>]*\?>", re.I)


def _cdata_field(text: str, tag: str) -> str:
    m = re.search(
        rf"<{tag}>\s*(?:<!\[CDATA\[(.*?)\]\]>|([^<]*))\s*</{tag}>", text, re.S)
    return ((m.group(1) if m and m.group(1) is not None else (m.group(2) if m else "")) or "").strip()


def parse_medialog_xml(data: bytes) -> dict | None:
    """Extrai {kind, name, path, played_ms, total_ms} de um XML do player.

    Retorna None se o XML ainda está incompleto (arquivo sendo gravado).
    O nome vem do CAMINHO (txt_path_med): é o único campo confiável --
    txt_nome_med às vezes vem sem extensão ou com ponto sobrando ("SPOT-L21.").
    """
    text = _XML_DECL.sub("", _decode(data)).strip()
    if not text:
        return None
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return None  # incompleto -- quem chamou tenta de novo
    path = _cdata_field(text, "txt_path_med")
    name = ntpath.basename(path) or _cdata_field(text, "txt_nome_med")

    def _ms(tag):
        try:
            return int(float(_cdata_field(text, tag)))
        except ValueError:
            return 0

    return {"kind": root.tag, "name": name, "path": path,
            "played_ms": _ms("flt_tempo_exec_med"), "total_ms": _ms("flt_tempo_med")}


class MediaLogWatcher:
    """Vigia a pasta de XMLs do player e despacha o nome do áudio de cada um.

    Watchdog (instantâneo) + varredura a cada ~0.15 s como rede de segurança. Cada
    arquivo é processado UMA vez (por caminho), mesmo que chegue por created +
    modified + varredura. XMLs que já estavam na pasta ao iniciar são ignorados.

    Em algumas máquinas o player NÃO apaga os XMLs (a pasta acumula milhares): o
    arquivo que continua na pasta nunca é reprocessado -- só se "esquece" o que sumiu.
    Pasta inacessível (rede fora) não conta como "pasta vazia".
    """

    def __init__(self, folder: str, router: _Router, log, poll_interval: float = 0.15,
                 on_audio=None, dispatch: bool = True, seen_ttl: float = 120.0):
        self._folder = os.path.abspath(folder)
        self._router = router
        self._log = log
        self._poll = poll_interval
        self._seen_ttl = seen_ttl          # quanto tempo lembrar de um arquivo que SUMIU
        self._on_audio = on_audio          # fn(info) a cada áudio (ex.: arquivo do RDS)
        self.dispatching = dispatch        # False = só lê (RDS), não dispara sequências
        self._seen: dict = {}
        self._seen_lock = threading.Lock()
        self._stop = threading.Event()
        self._observer: Observer | None = None
        self._poll_thread: threading.Thread | None = None
        self._need_baseline = False        # pasta não pôde ser lida na partida

    def start(self):
        baseline = self._scan()
        if baseline is None:               # rede fora na partida: o 1º scan bom vira a base
            self._need_baseline = True
        for e in baseline or []:
            self._seen[e] = time.time()
        watcher = self

        class _H(FileSystemEventHandler):
            def on_created(self, event):
                if not event.is_directory:
                    watcher._consider(event.src_path)

            def on_modified(self, event):
                if not event.is_directory:
                    watcher._consider(event.src_path)

            def on_moved(self, event):
                if not event.is_directory:
                    watcher._consider(event.dest_path)

        try:
            self._observer = Observer()
            self._observer.schedule(_H(), self._folder, recursive=False)
            self._observer.start()
        except OSError as exc:             # pasta fora do ar na partida: segue só com a varredura
            self._observer = None
            self._log(f"Log do player: sem aviso instantâneo de arquivo novo ({exc}); "
                      f"usando só a varredura da pasta.", "warn")
        self._poll_thread = threading.Thread(
            target=self._poll_loop, daemon=True, name="medialog-poll")
        self._poll_thread.start()

    def stop(self):
        self._stop.set()
        if self._observer and self._observer.is_alive():
            self._observer.stop()
            self._observer.join(timeout=3)
        self._observer = None

    def is_running(self) -> bool:
        # A varredura é quem garante o funcionamento; o watchdog só dá o aviso instantâneo
        # (ele pode morrer com uma queda da rede e a leitura continua).
        return (self._poll_thread is not None and self._poll_thread.is_alive()
                and not self._stop.is_set())

    def _scan(self):
        """XMLs da pasta, ou None se a pasta não pôde ser lida (rede fora...)."""
        try:
            return [e.path for e in os.scandir(self._folder)
                    if e.is_file() and e.name.lower().endswith(".xml")]
        except OSError:
            return None

    def _poll_loop(self):
        wait = self._poll
        while not self._stop.wait(wait):
            t_scan = time.time()
            names = self._scan()
            took = time.time() - t_scan
            wait = max(self._poll, 2 * took)      # pasta grande na rede: não sobrecarrega
            if names is None:
                continue                          # pasta inacessível: não mexe em nada
            if self._need_baseline:               # 1ª leitura boa depois de a rede voltar
                self._need_baseline = False
                with self._seen_lock:
                    for p in names:
                        self._seen.setdefault(p, time.time())
                continue
            for p in names:
                self._consider(p)
            # Esquece só o que SUMIU da pasta (e há mais de seen_ttl s): um XML que continua
            # lá nunca pode ser tratado como áudio novo.
            present = set(names)
            cutoff = time.time() - self._seen_ttl
            with self._seen_lock:
                for p in [p for p, t in self._seen.items() if t < cutoff and p not in present]:
                    del self._seen[p]

    def _consider(self, path: str):
        if not path.lower().endswith(".xml"):
            return
        with self._seen_lock:
            if path in self._seen:
                return
            self._seen[path] = time.time()
        threading.Thread(target=self._process, args=(path, time.time()), daemon=True,
                         name="medialog-read").start()

    # O player ainda pode estar gravando o XML recém-criado: só abrimos quando ele "assentar"
    # (tamanho/data iguais em duas listagens da pasta, sem abrir o arquivo).
    SETTLE = 0.08
    SETTLE_MAX = 1.0

    def _wait_quiet(self, path: str) -> None:
        last, end = None, time.time() + self.SETTLE_MAX
        while time.time() < end and not self._stop.wait(self.SETTLE):
            sig = sharedfile.signature(path)
            if sig is None:                       # sumiu (ou rede): tenta ler já
                return
            if sig == last and sig[0] > 0:
                return
            last = sig

    def _process(self, path: str, seen_at: float):
        info = None
        self._wait_quiet(path)
        deadline = time.time() + 2.0              # arquivo ainda incompleto: tenta de novo
        read_sig, read_at = None, 0.0
        while True:
            if self._stop.is_set():
                return
            sig = sharedfile.signature(path)
            # reabre só se o arquivo mudou desde a última leitura, ou passados 0,2 s (a listagem
            # pode demorar a mostrar o que ainda está sendo gravado)
            if sig is None or sig != read_sig or time.time() - read_at >= 0.2:
                try:
                    data = sharedfile.read_bytes(path)   # não prende o XML (o player apaga logo)
                    read_sig, read_at = sig, time.time()
                except FileNotFoundError:
                    self._log(f"Log do player: {os.path.basename(path)} sumiu antes de "
                              f"ser lido.", "warn")
                    return
                except OSError:
                    data = b""
                info = parse_medialog_xml(data)
                if info:
                    break
            if time.time() >= deadline:
                break
            time.sleep(0.05)
        if not info or not info["name"]:
            self._log(f"Log do player: não consegui ler o nome do áudio em "
                      f"{os.path.basename(path)}.", "warn")
            return
        played, total = info["played_ms"] / 1000, info["total_ms"] / 1000
        # Quanto falta pro áudio acabar: total - já tocado (no instante da
        # gravação do XML) - o tempo que levamos pra ler o arquivo.
        info["remaining_s"] = max(0.0, total - played - (time.time() - seen_at))
        self._log(f"🎵 Player: {info['name']} ({info['kind']}, "
                  f"{played:.1f}s de {total:.1f}s, faltam {info['remaining_s']:.1f}s)")
        if self._on_audio:
            try:
                self._on_audio(info)
            except Exception as exc:       # um ouvinte com defeito não pode travar os gatilhos
                self._log(f"Log do player: erro ao repassar o áudio ({exc}).", "warn")
        if self.dispatching:
            self._router.dispatch(SOURCE_MEDIALOG, info["name"].upper(), info)


class TextFileWatcher:
    """UM leitor por arquivo de texto do player (gatilho TXT e/ou MidiaAtual do RDS -- no estúdio
    é o mesmo arquivo), feito para nunca atrapalhar quem grava:

    - a mudança é notada pela LISTAGEM da pasta, sem abrir o arquivo;
    - só abre depois que o arquivo fica `settle` s sem mudar (o player já terminou de gravar);
    - abre com compartilhamento total, lê de uma vez e fecha; uma leitura por mudança.

    `add(fn, initial)`: fn(conteúdo) a cada conteúdo novo; `initial=True` recebe também o que já
    está no arquivo na partida (RDS); sem isso, só o que mudar depois (gatilhos). Falha de leitura
    ou arquivo sumido não conta como "vazio". Pasta de rede: o Windows guarda a listagem em cache,
    então lê o conteúdo a cada POLL_NETWORK s.
    """

    SAFETY_REREAD = 15.0      # releitura mesmo sem mudança aparente (raro)
    POLL_NETWORK = 0.5

    def __init__(self, path: str, log, poll: float = 0.2, settle: float = 0.15):
        self._path = path
        self._log = log
        self._poll = poll
        self._settle = settle
        self._listeners = []          # [fn, initial, último conteúdo entregue]
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def add(self, fn, initial: bool = False):
        self._listeners.append([fn, initial, None])

    def start(self):
        self._thread = threading.Thread(target=self._loop, daemon=True, name="textfile-watch")
        self._thread.start()

    def stop(self):
        self._stop.set()

    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive() and not self._stop.is_set()

    def _read(self):
        try:
            return _decode(sharedfile.read_bytes(self._path))
        except OSError:
            return None               # em uso/rede fora: tenta de novo

    def _deliver(self, text: str, first: bool):
        for item in self._listeners:
            fn, initial, last = item
            if first and not initial:
                continue
            if text == last:
                continue
            item[2] = text
            try:
                fn(text)
            except Exception as exc:
                self._log(f"Leitura do arquivo do player: erro ao repassar o texto ({exc}).", "warn")

    def _loop(self):
        network = os.path.abspath(self._path).startswith("\\\\")
        if network:
            self._loop_network()
        else:
            self._loop_local()

    def _loop_network(self):
        first = True
        while True:
            text = self._read()
            if text is not None:
                self._deliver(text, first)
                first = False
            if self._stop.wait(max(self._poll, self.POLL_NETWORK)):
                return

    def _loop_local(self):
        wants_initial = any(i for _f, i, _l in self._listeners)
        read_sig = None
        last_read = 0.0
        first = True
        if not wants_initial:
            read_sig = sharedfile.signature(self._path)      # só o que mudar a partir de agora
            last_read, first = time.time(), False
        while True:
            sig = sharedfile.signature(self._path)
            changed = sig is not None and sig != read_sig
            due = changed or (sig is not None and time.time() - last_read >= self.SAFETY_REREAD)
            if due:
                if self._stop.wait(self._settle):
                    return
                if sharedfile.signature(self._path) != sig:
                    continue                              # ainda gravando: espera assentar
                text = self._read()
                if text is not None:
                    read_sig, last_read = sig, time.time()
                    self._deliver(text, first)
                    first = False
            if self._stop.wait(self._poll):
                return


# ── fachada usada pelo engine ─────────────────────────────────────────────────

class FileMonitor:
    def __init__(self):
        self._medialog: MediaLogWatcher | None = None
        self._txt: TextFileWatcher | None = None          # gatilho TXT
        self._nowplaying: TextFileWatcher | None = None   # MidiaAtual do RDS (pode ser o mesmo)
        self._txt_last = ""
        self._log = lambda msg, _l="info": print(f"[Monitor] {msg}")
        self._router = _Router(lambda m, l="info": self._log(m, l))
        self._on_audio = None
        self._on_now = None

    def set_audio_listener(self, fn):
        """fn(info) é chamada a cada áudio lido do log do player (ver rds.RdsWriter)."""
        self._on_audio = fn

    def set_now_listener(self, fn):
        """fn(texto) é chamada a cada mudança do MidiaAtual.txt (tempo real; ver rds)."""
        self._on_now = fn

    def is_now_active(self) -> bool:
        return self._nowplaying is not None and self._nowplaying.is_running()

    def start(self, filepath: str = "", log_callback=None,
              medialog_folder: str | None = None, medialog_dispatch: bool = True,
              now_playing_file: str | None = None) -> bool:
        """Inicia o monitoramento do TXT e/ou da pasta de log do player.

        `medialog_dispatch=False`: lê o log do player só para o ouvinte (RDS), sem disparar
        sequências. Retorna True se PELO MENOS UMA origem iniciou.
        """
        self.stop()
        if log_callback:
            self._log = log_callback
        started = False

        self._txt_last = ""
        if filepath:
            if os.path.isfile(filepath):
                self._txt = TextFileWatcher(filepath, self._log)
                self._txt.add(self._on_txt, initial=False)
                started = True
            else:
                self._log(f"Arquivo não encontrado: '{filepath}'", "error")

        if medialog_folder:
            if os.path.isdir(medialog_folder):
                self._medialog = MediaLogWatcher(medialog_folder, self._router, self._log,
                                                 on_audio=self._on_audio,
                                                 dispatch=medialog_dispatch)
                self._medialog.start()
                started = True
            else:
                self._log(f"Pasta do log do player não encontrada: '{medialog_folder}'",
                          "error")

        if now_playing_file and self._on_now:
            same = (self._txt is not None and os.path.normcase(os.path.abspath(filepath))
                    == os.path.normcase(os.path.abspath(now_playing_file)))
            if same:                       # um leitor só para o mesmo arquivo
                self._nowplaying = self._txt
            else:
                self._nowplaying = TextFileWatcher(now_playing_file, self._log)
            self._nowplaying.add(self._on_now, initial=True)
            started = True
        for watcher in {self._txt, self._nowplaying} - {None}:
            watcher.start()
        return started

    def _on_txt(self, raw: str):
        content = raw.strip().upper()
        if content == self._txt_last:
            return
        self._txt_last = content
        self._log(f"TXT: '{content}'")
        self._router.dispatch(SOURCE_TXT, content)

    def register_keyword(self, keyword: str, callback, source: str = SOURCE_TXT):
        self._router.add(keyword, callback, source)

    def unregister_keyword(self, keyword: str, source: str | None = None):
        self._router.remove(keyword, source)

    def stop(self):
        if self._medialog:
            self._medialog.stop()
        self._medialog = None
        for watcher in {self._txt, self._nowplaying} - {None}:
            watcher.stop()
        self._txt = None
        self._nowplaying = None
        self._router.clear()

    def is_running(self) -> bool:
        return ((self._txt is not None and self._txt.is_running())
                or self.is_medialog_active() or self.is_now_active())

    def is_medialog_active(self) -> bool:
        """A pasta do player está sendo lida (para sequências e/ou RDS)?"""
        return self._medialog is not None and self._medialog.is_running()

    def is_medialog_running(self) -> bool:
        """O log do player está DISPARANDO sequências (não só alimentando o RDS)?"""
        return self.is_medialog_active() and self._medialog.dispatching
