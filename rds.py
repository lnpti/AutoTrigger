"""
Arquivo TXT para o RDS (RadioText) a partir do que o player V10 está tocando.

A cada áudio que o V10 coloca no ar (XML do log do player) o texto é regravado:
  - música (tag do XML = <musica>)               -> prefixo + nome do áudio, limpo;
  - o resto (<comercial>, vinhetas...)           -> texto FIXO (ex.: nome da rádio).
A classificação é pela TAG do XML (pedido do usuário). O XML de FIM de áudio (tempo tocado
= total) é ignorado: o áudio já parou.
O texto sai sem extensão, sem "_", com espaços arrumados e cortado em `max_chars`
(o RadioText do RDS tem no máximo 64 caracteres). Codificação padrão: ASCII sem
acentos, que qualquer codificador RDS aceita; ANSI (Windows-1252) e UTF-8 são opções.

A gravação é atômica (arquivo temporário + troca), sem quebra de linha no fim, e
funciona em pasta de rede. Falha de gravação nunca derruba o app: vai para o log.
"""
from __future__ import annotations

import ntpath
import os
import re
import threading
import unicodedata

ENC_ASCII, ENC_CP1252, ENC_UTF8 = "ascii", "cp1252", "utf-8"
ENCODINGS = (ENC_ASCII, ENC_CP1252, ENC_UTF8)
DEFAULT_MAX_CHARS = 64

_PUNCT = {"–": "-", "—": "-", "‒": "-", "‘": "'", "’": "'", "‚": ",",
          "“": '"', "”": '"', "…": "...", " ": " ", "º": "o",
          "ª": "a", "•": "-"}
_CTRL = re.compile(r"[\x00-\x1f\x7f]")
_SPACES = re.compile(r"\s+")


def _strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))


def to_ascii(text: str) -> str:
    """Tira acentos e troca pontuação "bonita" por equivalente simples; o que sobrar fora
    do ASCII é descartado."""
    for k, v in _PUNCT.items():
        text = text.replace(k, v)
    text = _strip_accents(text)
    return text.encode("ascii", "ignore").decode("ascii")


def clean_name(name: str) -> str:
    """Nome do arquivo de áudio -> texto: sem extensão, "_" vira espaço, espaços arrumados."""
    base = ntpath.basename(name or "").strip()
    root, ext = ntpath.splitext(base)
    # só tira se parecer extensão de áudio/vídeo (um "." no meio do título não some)
    if ext.lower() in (".wav", ".mp3", ".wma", ".ogg", ".flac", ".aac", ".m4a", ".mp2", ".aif",
                       ".aiff", ".mp4", ".wmv", ".avi", ".mpg", ".mpeg", ".opus"):
        base = root
    return _SPACES.sub(" ", base.replace("_", " ")).strip()


def kind_matches(kind: str, kinds_csv: str) -> bool:
    """A tag do XML (tipo do áudio) é igual/contém algum dos termos de `kinds_csv`
    ("musica")? Sem diferença de maiúsculas nem de acentos."""
    k = _strip_accents(str(kind or "")).lower()
    for term in str(kinds_csv or "").split(","):
        t = _strip_accents(term).lower().strip()
        if t and t in k:
            return True
    return False


def is_music(info: dict) -> bool:
    """Música = a TAG do XML do player é <musica> (regra fixa, sem configuração: pedido do
    usuário); qualquer outra tag (<comercial>, vinheta...) mostra o texto fixo."""
    return kind_matches(info.get("kind", ""), "musica")


def is_end_event(info: dict) -> bool:
    """O player grava um XML quando o áudio COMEÇA e outro quando ACABA (tempo tocado =
    tempo total). O de fim não pode mudar o RDS: o áudio já parou."""
    try:
        total, played = int(info.get("total_ms") or 0), int(info.get("played_ms") or 0)
    except (TypeError, ValueError):
        return False
    return total > 0 and played >= total - 100    # no XML de fim o tocado é IGUAL ao total


def format_text(text: str, cfg: dict) -> str:
    """Aplica maiúsculas, codificação e limite de caracteres ao texto final."""
    text = str(text or "")
    if cfg.get("uppercase"):
        text = text.upper()
    enc = cfg.get("encoding", ENC_ASCII)
    if enc == ENC_ASCII or enc not in ENCODINGS:
        text = to_ascii(text)
    elif enc == ENC_CP1252:
        for k, v in _PUNCT.items():          # o que o cp1252 não tem vira equivalente simples
            try:
                k.encode("cp1252")
            except UnicodeEncodeError:
                text = text.replace(k, v)
    text = _SPACES.sub(" ", _CTRL.sub(" ", text)).strip()
    try:
        limit = int(cfg.get("max_chars", DEFAULT_MAX_CHARS) or DEFAULT_MAX_CHARS)
    except (TypeError, ValueError):
        limit = DEFAULT_MAX_CHARS
    limit = max(1, min(limit, 255))
    return text[:limit].rstrip()


def build_text(info: dict, cfg: dict) -> str | None:
    """Texto do RDS para um áudio ({name, path,...} do log do player), ou None quando não
    há o que gravar (texto fixo não configurado, nome vazio)."""
    if is_music(info):
        name = clean_name(info.get("name", ""))
        raw = (str(cfg.get("prefix", "") or "") + name) if name else ""
    else:
        raw = str(cfg.get("fixed_text", "") or "").strip()
    text = format_text(raw, cfg)
    return text or None


def encode_text(text: str, encoding: str) -> bytes:
    if encoding == ENC_UTF8:
        return text.encode("utf-8")
    if encoding == ENC_CP1252:
        return text.encode("cp1252", "replace")
    return text.encode("ascii", "replace")


def write_file(path: str, text: str, encoding: str = ENC_ASCII) -> tuple:
    """Grava `text` em `path` (sem quebra de linha no fim). (ok, detalhe). Tenta troca atômica
    (temporário + replace); se a pasta não deixar criar o temporário, grava direto."""
    path = (path or "").strip()
    if not path:
        return False, "informe o arquivo do RDS"
    data = encode_text(text, encoding)
    folder = os.path.dirname(os.path.abspath(path))
    try:
        os.makedirs(folder, exist_ok=True)
    except OSError:
        pass
    tmp = path + ".tmp"
    try:
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
        return True, "gravado"
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
    try:
        with open(path, "wb") as f:
            f.write(data)
        return True, "gravado"
    except OSError as exc:
        return False, f"não consegui gravar '{path}': {exc.strerror or exc}"


class RdsWriter:
    """Recebe cada áudio do player e mantém o TXT do RDS atualizado.

    `get_cfg()` devolve a config atual (lida a cada áudio: salvar as configurações vale na
    hora). `log(msg, level)`. Só regrava quando o texto muda ou se a última gravação falhou.
    """

    def __init__(self, get_cfg, log):
        self._get_cfg = get_cfg
        self._log = log
        self._lock = threading.Lock()
        self._last = (None, None)      # (caminho, texto) da última gravação que deu certo
        self._failing = False

    def update(self, info: dict) -> None:
        try:
            cfg = self._get_cfg() or {}
            path = str(cfg.get("file", "") or "").strip()
            if not cfg.get("enabled") or not path or is_end_event(info):
                return
            text = build_text(info, cfg)
            if text is None:
                return
            with self._lock:
                if self._last == (path, text):
                    return
                ok, why = write_file(path, text, cfg.get("encoding", ENC_ASCII))
                if ok:
                    self._last = (path, text)
                    if self._failing:
                        self._failing = False
                        self._log(f"📻 RDS: voltou a gravar em '{path}'.", "success")
                    self._log(f"📻 RDS: {text}")
                elif not self._failing:       # avisa só na primeira falha seguida
                    self._failing = True
                    self._log(f"📻 RDS: {why}.", "error")
        except Exception as exc:               # o RDS nunca pode atrapalhar o resto
            self._log(f"📻 RDS: erro inesperado ({exc}).", "error")
