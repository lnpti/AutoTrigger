"""
Painel de Configurações Globais — inline (sem janela pop-up).

TXT monitorado + dispositivos padrão. Salva no Config e dispara on_saved().
"""
from __future__ import annotations

import threading
import uuid
from typing import Callable
from urllib.parse import urlparse

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QComboBox, QPushButton, QFileDialog, QCheckBox, QSpinBox, QMessageBox, QGridLayout,
)

import audio_manager as _audio
import emailer
import x32 as _x32
import startup
import telegram_notifier
import rds
from config import DEFAULT_MEDIALOG, DEFAULT_RDS
from ui.theme import COLORS
from ui.widgets import hline, LabeledRow, shrinkable

# Cache de dispositivos no nível do módulo (evita re-enumerar a cada abertura)
_DEV_CACHE = {"inputs": None, "outputs": None}


class GlobalSettings(QWidget):
    def __init__(self, config, on_saved: Callable, log: Callable | None = None,
                 on_imported: Callable | None = None):
        super().__init__()
        self._config = config
        self._on_saved = on_saved
        self._on_imported = on_imported
        self._log = log or (lambda msg, level="info": None)
        self._inputs: list = []
        self._outputs: list = []
        self._build()
        self._load()

    @staticmethod
    def _section_gap(root):
        """Separação entre seções: respiro + linha fina (antes era só 6 px)."""
        root.addSpacing(14)
        root.addWidget(hline())

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        title = QLabel("⚙  Configurações Globais")
        title.setObjectName("h2")
        root.addWidget(title)
        root.addWidget(hline())

        # ── Local deste app ───────────────────────────────────────────────────
        sec_loc = QLabel("LOCAL DESTE APP")
        sec_loc.setObjectName("section")
        root.addWidget(sec_loc)
        self._location = QLineEdit()
        self._location.setPlaceholderText("ex.: Rádio Tua — Estúdio 2 (Marau)")
        self._location.setMaxLength(120)
        root.addWidget(LabeledRow("Nome / descrição", self._location, label_w=120))
        root.addWidget(_lbl_section(
            "Aparece no início de cada alerta de Telegram e de e-mail, para você saber de "
            "qual local o aviso veio (útil quando o app roda em vários lugares)."))
        self._section_gap(root)

        # ── Inicialização ─────────────────────────────────────────────────────
        sec_boot = QLabel("INICIALIZAÇÃO")
        sec_boot.setObjectName("section")
        root.addWidget(sec_boot)
        self._boot_windows = QCheckBox("Iniciar com o Windows")
        self._boot_windows.setToolTip(
            "Abre o AutoTrigger sozinho quando você entra no Windows (só para "
            "o seu usuário, não precisa de administrador).")
        self._boot_windows.setEnabled(startup.is_supported())
        self._boot_min = QCheckBox("Iniciar minimizado na bandeja")
        self._boot_min.setToolTip(
            "Ao abrir, o app vai direto para o ícone da bandeja, sem mostrar a "
            "janela. Clique no ícone (ou reabra o atalho) para ver a janela.")
        self._keep_alive = shrinkable(QCheckBox("Manter sempre rodando (reabrir sozinho se fechar)"))
        self._keep_alive.setToolTip(
            "Se o app fechar sem você pedir (queda, 'Finalizar tarefa'...), ele é "
            "reaberto sozinho em alguns segundos. Para sair de verdade, use 'Sair' "
            "no menu do ícone da bandeja. Para também abrir quando o PC ligar, "
            "marque 'Iniciar com o Windows'.")
        resume_host = QWidget(); resume_l = QHBoxLayout(resume_host)
        resume_l.setContentsMargins(0, 0, 0, 0)
        resume_lbl = QLabel("Se o app cair no meio de uma sequência, retomá-la se ele voltar em até")
        resume_lbl.setWordWrap(True)
        resume_l.addWidget(resume_lbl, 1)
        self._resume_min = QSpinBox()
        self._resume_min.setRange(0, 60)
        self._resume_min.setSuffix(" min")
        self._resume_min.setToolTip(
            "Quando o app reabre depois de uma queda, continua a sequência na etapa em que "
            "estava (o stream segue só pelo tempo que faltava). Se ele ficou fora por mais "
            "que isso, não retoma e só avisa no log. 0 = nunca retomar.")
        resume_l.addWidget(self._resume_min)
        resume_l.addStretch(1)
        au_host = QWidget(); au_l = QHBoxLayout(au_host)
        au_l.setContentsMargins(0, 0, 0, 0)
        self._auto_update = QCheckBox("Atualizar sozinho de madrugada, às")
        self._auto_update.setToolTip(
            "Todo dia, a partir dessa hora (janela de 2 h), o app procura versão nova e "
            "INSTALA sozinho, sem ninguém na frente. Só instala com nenhuma sequência "
            "rodando: se houver, espera terminar. Não instala se a pasta do app exigir "
            "administrador. Depois avisa por Telegram/e-mail que atualizou.")
        self._auto_update_hour = QSpinBox()
        self._auto_update_hour.setRange(0, 23)
        self._auto_update_hour.setSuffix(" h")
        au_l.addWidget(self._auto_update)
        au_l.addWidget(self._auto_update_hour)
        au_l.addStretch(1)
        root.addWidget(self._boot_windows)
        root.addWidget(self._boot_min)
        root.addWidget(self._keep_alive)
        root.addWidget(resume_host)
        root.addWidget(au_host)
        self._section_gap(root)

        # TXT
        sec_txt = QLabel("GATILHO POR ARQUIVO TXT")
        sec_txt.setObjectName("section")
        root.addWidget(sec_txt)
        txt_host = QWidget(); txt_l = QHBoxLayout(txt_host)
        txt_l.setContentsMargins(0, 0, 0, 0)
        self._txt = QLineEdit()
        browse = QPushButton("📁"); browse.setObjectName("icon")
        browse.clicked.connect(self._browse_txt)
        txt_l.addWidget(self._txt, 1); txt_l.addWidget(browse)
        root.addWidget(LabeledRow("Arquivo TXT", txt_host, label_w=120))

        # ── Log do player (XMLs do V10 Player Network) ────────────────────────
        self._section_gap(root)
        sec_ml = QLabel("LOG DO PLAYER (V10 PLAYER NETWORK)")
        sec_ml.setObjectName("section")
        root.addWidget(sec_ml)
        self._ml_enabled = shrinkable(QCheckBox("Disparar sequências pelos áudios executados no player"))
        root.addWidget(self._ml_enabled)
        ml_host = QWidget(); ml_l = QHBoxLayout(ml_host)
        ml_l.setContentsMargins(0, 0, 0, 0)
        self._ml_folder = QLineEdit()
        self._ml_folder.setPlaceholderText(DEFAULT_MEDIALOG["folder"])
        ml_browse = QPushButton("📁"); ml_browse.setObjectName("icon")
        ml_browse.clicked.connect(self._browse_medialog)
        ml_l.addWidget(self._ml_folder, 1); ml_l.addWidget(ml_browse)
        root.addWidget(LabeledRow("Pasta dos XMLs", ml_host, label_w=120))
        root.addWidget(_lbl_section(
            "O player cria um XML temporário por áudio em execução. O AutoTrigger lê o "
            "nome do arquivo de áudio e dispara as sequências cuja keyword estiver "
            "contida nele (escolha a origem \"Log do player\" na sequência)."))

        # ── RDS (arquivo TXT) ─────────────────────────────────────────────────
        self._section_gap(root)
        sec_rds = QLabel("RDS (ARQUIVO TXT)")
        sec_rds.setObjectName("section")
        root.addWidget(sec_rds)
        self._rds_enabled = shrinkable(QCheckBox("Gravar o que está tocando em um TXT para o RDS"))
        root.addWidget(self._rds_enabled)
        rds_file_host = QWidget(); rds_file_l = QHBoxLayout(rds_file_host)
        rds_file_l.setContentsMargins(0, 0, 0, 0)
        self._rds_file = QLineEdit()
        self._rds_file.setPlaceholderText(r"C:\RDS\radiotext.txt  ou  \\servidor\rds\radiotext.txt")
        rds_browse = QPushButton("📁"); rds_browse.setObjectName("icon")
        rds_browse.clicked.connect(self._browse_rds)
        rds_file_l.addWidget(self._rds_file, 1); rds_file_l.addWidget(rds_browse)
        root.addWidget(LabeledRow("Arquivo TXT", rds_file_host, label_w=120))
        self._rds_prefix = QLineEdit()
        self._rds_prefix.setPlaceholderText("Agora: ")
        root.addWidget(LabeledRow("Prefixo", self._rds_prefix, label_w=120))
        self._rds_fixed = QLineEdit()
        self._rds_fixed.setPlaceholderText("Rádio Exemplo FM")
        root.addWidget(LabeledRow("Texto fixo", self._rds_fixed, label_w=120))
        rds_opt_host = QWidget(); rds_opt_l = QHBoxLayout(rds_opt_host)
        rds_opt_l.setContentsMargins(0, 0, 0, 0)
        self._rds_enc = QComboBox()
        self._rds_enc.addItem("ASCII, sem acentos (mais seguro)", "ascii")
        self._rds_enc.addItem("ANSI Windows-1252 (com acentos)", "cp1252")
        self._rds_enc.addItem("UTF-8", "utf-8")
        self._rds_max = QSpinBox()
        self._rds_max.setRange(8, 128)
        self._rds_max.setSuffix(" letras")
        self._rds_max.setMaximumWidth(110)
        self._rds_upper = QCheckBox("MAIÚSCULAS")
        rds_opt_l.addWidget(self._rds_enc, 1); rds_opt_l.addWidget(self._rds_max)
        rds_opt_l.addWidget(self._rds_upper)
        root.addWidget(LabeledRow("Codificação", rds_opt_host, label_w=120))
        rds_test = QPushButton("📻  Gravar o texto fixo agora")
        rds_test.setObjectName("ghost")
        rds_test.setToolTip("Grava o texto fixo no arquivo (o RDS vai mostrar de verdade).")
        rds_test.clicked.connect(self._test_rds)
        root.addWidget(rds_test, alignment=Qt.AlignLeft)
        root.addWidget(_lbl_section(
            "Acompanha o MidiaAtual.txt do player (ao lado da pasta dos XMLs): música grava "
            "prefixo + nome; comercial e vinheta gravam o texto fixo."))

        sec = QLabel("DISPOSITIVOS PADRÃO")
        sec.setObjectName("section")
        self._section_gap(root)
        root.addWidget(sec)

        self._in_combo = QComboBox()
        self._out_combo = QComboBox()
        refresh = QPushButton("↻  Recarregar dispositivos")
        refresh.setObjectName("ghost")
        refresh.clicked.connect(lambda: self._load_devices(force=True))
        root.addWidget(LabeledRow("Entrada (mic)", self._in_combo, label_w=120))
        root.addWidget(LabeledRow("Saída (player)", self._out_combo, label_w=120))
        root.addWidget(refresh, alignment=Qt.AlignLeft)

        # ── Streamings cadastrados ─────────────────────────────────────────────
        self._section_gap(root)
        sec_st = QLabel("STREAMINGS CADASTRADOS")
        sec_st.setObjectName("section")
        root.addWidget(sec_st)
        root.addWidget(_lbl_section(
            "Cadastre cada streaming UMA vez e escolha o nome nas etapas de streaming "
            "(lá você só define o tempo e o ganho). Trocar a URL aqui vale para todas as "
            "sequências que usam esse streaming."))
        self._st_box = QVBoxLayout()
        self._st_box.setSpacing(6)
        self._st_rows: list = []
        root.addLayout(self._st_box)
        add_st = QPushButton("＋  Adicionar streaming")
        add_st.setObjectName("ghost")
        add_st.clicked.connect(lambda: self._add_stream_row())
        root.addWidget(add_st, alignment=Qt.AlignLeft)
        root.addWidget(_lbl_section(
            "Se você remover um streaming, as etapas que o usavam continuam com a última "
            "URL que ele tinha."))

        # ── Mesa X32 ───────────────────────────────────────────────────────────
        self._section_gap(root)
        sec_x32 = QLabel("MESA X32 (ETAPAS DE LIGAR/DESLIGAR CANAL)")
        sec_x32.setObjectName("section")
        root.addWidget(sec_x32)
        self._x32_host = QLineEdit()
        self._x32_host.setPlaceholderText("IP da mesa, ex.: 192.168.0.50")
        self._x32_port = QSpinBox()
        self._x32_port.setRange(1, 65535)
        self._x32_port.setMaximumWidth(100)
        x32_test = QPushButton("🔌  Testar conexão")
        x32_test.setObjectName("ghost")
        x32_test.setToolTip("Só pergunta a identificação da mesa (não altera nada).")
        x32_test.clicked.connect(self._test_x32)
        x32_host_box = QWidget(); x32_l = QHBoxLayout(x32_host_box)
        x32_l.setContentsMargins(0, 0, 0, 0)
        x32_l.addWidget(self._x32_host, 1)
        x32_l.addWidget(QLabel("porta"))
        x32_l.addWidget(self._x32_port)
        x32_l.addWidget(x32_test)
        root.addWidget(LabeledRow("Mesa (IP)", x32_host_box, label_w=120))
        root.addWidget(_lbl_section(
            "Usada pelas etapas \"Mesa X32 — ligar/desligar canal\". Compatível com Behringer "
            "X32 e Midas M32 (OSC, porta 10023). A mesa precisa estar na mesma rede."))

        # ── Alertas por email ──────────────────────────────────────────────────
        self._section_gap(root)
        sec_mail = QLabel("ALERTAS POR E-MAIL")
        sec_mail.setObjectName("section")
        root.addWidget(sec_mail)

        self._mail_enabled = QCheckBox("Ativar alertas por e-mail")
        root.addWidget(self._mail_enabled)

        self._smtp_host = QLineEdit()
        self._smtp_host.setPlaceholderText("ex.: smtp.gmail.com")
        self._smtp_port = QSpinBox()
        self._smtp_port.setRange(1, 65535)
        self._smtp_port.setMaximumWidth(110)
        self._use_tls = QCheckBox("Usar TLS (STARTTLS)")

        port_host = QWidget(); port_l = QHBoxLayout(port_host)
        port_l.setContentsMargins(0, 0, 0, 0)
        port_l.addWidget(self._smtp_port)
        port_l.addSpacing(12)
        port_l.addWidget(self._use_tls)
        port_l.addStretch(1)

        self._mail_user = QLineEdit()
        self._mail_pass = QLineEdit()
        self._mail_pass.setEchoMode(QLineEdit.Password)
        self._mail_from = QLineEdit()
        self._mail_from.setPlaceholderText("remetente@dominio.com")
        self._mail_to = QLineEdit()
        self._mail_to.setPlaceholderText("destino1@x.com, destino2@y.com")

        root.addWidget(LabeledRow("Servidor SMTP", self._smtp_host, label_w=120))
        root.addWidget(LabeledRow("Porta / TLS", port_host, label_w=120))
        root.addWidget(LabeledRow("Usuário", self._mail_user, label_w=120))
        root.addWidget(LabeledRow("Senha", self._mail_pass, label_w=120))
        root.addWidget(LabeledRow("Remetente", self._mail_from, label_w=120))
        root.addWidget(LabeledRow("Destinatários", self._mail_to, label_w=120))

        # 2 colunas (em linha só, os 4 somavam ~780 px e a página estourava a janela)
        ev_box = QWidget(); ev_l = QGridLayout(ev_box)
        ev_l.setContentsMargins(0, 0, 0, 0)
        self._ev_start = QCheckBox("Início")
        self._ev_done = QCheckBox("Fim")
        self._ev_error = QCheckBox("Erro/cancelamento")
        self._ev_stream = QCheckBox("Queda/reconexão de stream")
        for i, cb in enumerate((self._ev_start, self._ev_done, self._ev_error, self._ev_stream)):
            ev_l.addWidget(cb, i // 2, i % 2)
        ev_l.setColumnStretch(2, 1)
        root.addWidget(_lbl_section("Eventos que disparam e-mail"))
        root.addWidget(ev_box)

        test_btn = QPushButton("✉  Enviar e-mail de teste")
        test_btn.clicked.connect(self._send_test_email)
        root.addWidget(test_btn, alignment=Qt.AlignLeft)

        # ── Alertas por Telegram ─────────────────────────────────────────────────
        self._section_gap(root)
        sec_tg = QLabel("ALERTAS POR TELEGRAM")
        sec_tg.setObjectName("section")
        root.addWidget(sec_tg)

        self._tg_enabled = QCheckBox("Ativar alertas por Telegram")
        root.addWidget(self._tg_enabled)

        self._tg_token = QLineEdit()
        self._tg_token.setEchoMode(QLineEdit.Password)
        self._tg_token.setPlaceholderText("token do bot (fala com @BotFather)")
        root.addWidget(LabeledRow("Bot Token", self._tg_token, label_w=120))

        root.addWidget(_lbl_section(
            "Contatos que recebem os alertas (cada um com o próprio chat_id — "
            "peça para a pessoa falar com @userinfobot)"))
        self._tg_contacts_box = QVBoxLayout()
        self._tg_contacts_box.setSpacing(6)
        self._tg_rows: list = []
        root.addLayout(self._tg_contacts_box)
        add_contact = QPushButton("＋  Adicionar contato")
        add_contact.setObjectName("ghost")
        add_contact.clicked.connect(lambda: self._add_tg_contact())
        root.addWidget(add_contact, alignment=Qt.AlignLeft)

        tg_ev_box = QWidget(); tg_ev_l = QGridLayout(tg_ev_box)
        tg_ev_l.setContentsMargins(0, 0, 0, 0)
        self._tg_ev_start = QCheckBox("Início")
        self._tg_ev_done = QCheckBox("Fim")
        self._tg_ev_error = QCheckBox("Erro/cancelamento")
        self._tg_ev_stream = QCheckBox("Queda/reconexão de stream")
        for i, cb in enumerate((self._tg_ev_start, self._tg_ev_done, self._tg_ev_error,
                                self._tg_ev_stream)):
            tg_ev_l.addWidget(cb, i // 2, i % 2)
        tg_ev_l.setColumnStretch(2, 1)
        root.addWidget(_lbl_section("Eventos que disparam Telegram"))
        root.addWidget(tg_ev_box)

        tg_test_btn = QPushButton("📨  Enviar Telegram de teste (todos os contatos)")
        tg_test_btn.clicked.connect(self._send_test_telegram)
        root.addWidget(tg_test_btn, alignment=Qt.AlignLeft)

        root.addStretch(1)

        btns = QHBoxLayout()
        export = QPushButton("📤  Exportar…")
        export.setObjectName("ghost")
        export.setToolTip("Salva todas as configurações e sequências num arquivo .json "
                          "(o que está SALVO — clique em Salvar antes se alterou algo).")
        export.clicked.connect(self._export_config)
        btns.addWidget(export)
        imp = QPushButton("📥  Importar…")
        imp.setObjectName("ghost")
        imp.setToolTip("Carrega configurações e sequências de um arquivo .json "
                       "exportado antes (substituindo tudo ou só adicionando as sequências).")
        imp.clicked.connect(self._import_config)
        btns.addWidget(imp)
        btns.addStretch(1)
        save = QPushButton("Salvar configurações")
        save.setObjectName("primary")
        save.clicked.connect(self._save)
        btns.addWidget(save)
        root.addLayout(btns)

    def _load(self):
        g = self._config.get_global()
        self._txt.setText(g.get("txt_file_path", ""))
        # "Iniciar com o Windows" reflete o REGISTRO (o instalador também mexe nele).
        self._location.setText(str(g.get("location", "") or ""))
        self._boot_windows.setChecked(startup.is_enabled())
        self._boot_min.setChecked(bool(g.get("start_minimized", False)))
        self._keep_alive.setChecked(bool(g.get("keep_alive", False)))
        self._auto_update.setChecked(bool(g.get("auto_update", True)))
        self._auto_update_hour.setValue(int(g.get("auto_update_hour", 4)))
        self._resume_min.setValue(int(g.get("resume_window_seconds", 180) or 0) // 60)
        ml = g.get("medialog", {}) or {}
        self._ml_enabled.setChecked(bool(ml.get("enabled", False)))
        self._ml_folder.setText(ml.get("folder", DEFAULT_MEDIALOG["folder"]))
        rc = {**DEFAULT_RDS, **(g.get("rds", {}) or {})}
        self._rds_enabled.setChecked(bool(rc["enabled"]))
        self._rds_file.setText(str(rc["file"] or ""))
        self._rds_prefix.setText(str(rc["prefix"] or ""))
        self._rds_fixed.setText(str(rc["fixed_text"] or ""))
        self._rds_enc.setCurrentIndex(max(0, self._rds_enc.findData(rc["encoding"])))
        self._rds_max.setValue(int(rc["max_chars"] or DEFAULT_RDS["max_chars"]))
        self._rds_upper.setChecked(bool(rc["uppercase"]))
        self._load_devices()
        self._load_streams(g.get("streams", []) or [])
        x = g.get("x32", {}) or {}
        self._x32_host.setText(str(x.get("host", "") or ""))
        self._x32_port.setValue(int(x.get("port", _x32.DEFAULT_PORT) or _x32.DEFAULT_PORT))
        self._load_email(g.get("email", {}) or {})
        self._load_telegram(g.get("telegram", {}) or {})

    def _test_x32(self):
        """Pergunta /info à mesa (só leitura), numa thread; o resultado vai para o log."""
        host = self._x32_host.text().strip()
        port = self._x32_port.value()
        if not host:
            self._log("🎚 Informe o IP da mesa antes de testar.", "warn")
            return
        self._log(f"🎚 Testando a mesa em {host}:{port}…", "info")

        def _run():
            i = _x32.info(host, port)
            if i:
                self._log(f"🎚 ✓ Mesa respondeu: {i['model']} ({i['server']}), firmware {i['firmware']}.",
                          "success")
            else:
                self._log(f"🎚 ✗ A mesa em {host}:{port} não respondeu (IP, rede ou porta errados?).",
                          "error")

        threading.Thread(target=_run, daemon=True, name="x32-test").start()

    def _load_streams(self, streams: list):
        for row in list(self._st_rows):
            self._remove_stream_row(row)
        for s in streams:
            self._add_stream_row(s)
        if not streams:
            self._add_stream_row()   # começa com uma linha vazia pra preencher

    def _add_stream_row(self, stream: dict | None = None):
        row = _StreamRow(stream or {"id": "", "name": "", "url": ""}, on_remove=self._remove_stream_row)
        self._st_rows.append(row)
        self._st_box.addWidget(row)

    def _remove_stream_row(self, row):
        if row in self._st_rows:
            self._st_rows.remove(row)
        self._st_box.removeWidget(row)
        row.deleteLater()

    def _gather_streams(self) -> list:
        """Streamings da tela. Mantém o id de quem já existia (as etapas apontam para
        ele); linha sem URL é ignorada; nome vazio vira o endereço do servidor e
        nomes repetidos ganham um número."""
        out, taken = [], set()
        for row in self._st_rows:
            v = row.value()
            if not v["url"]:
                continue
            name = v["name"] or urlparse(v["url"]).netloc or v["url"][:30]
            base, n = name, 2
            while name.lower() in taken:
                name = f"{base} {n}"
                n += 1
            taken.add(name.lower())
            out.append({"id": v["id"] or uuid.uuid4().hex[:8], "name": name, "url": v["url"]})
        return out

    def _sync_steps_with_streams(self, streams: list):
        """Atualiza, nas etapas que usam um streaming cadastrado, o nome e a URL
        guardados nelas (valem como reserva se o cadastro for removido)."""
        by_id = {s["id"]: s for s in streams}
        for seq in self._config.get_sequences():
            for step in seq.get("steps", []):
                s = by_id.get(step.get("stream_id"))
                if s:
                    step["url"] = s["url"]
                    step["stream_name"] = s["name"]

    def _load_email(self, e: dict):
        self._mail_enabled.setChecked(bool(e.get("enabled", False)))
        self._smtp_host.setText(e.get("smtp_host", ""))
        self._smtp_port.setValue(int(e.get("smtp_port", 587) or 587))
        self._use_tls.setChecked(bool(e.get("use_tls", True)))
        self._mail_user.setText(e.get("username", ""))
        self._mail_pass.setText(e.get("password", ""))
        self._mail_from.setText(e.get("from_addr", ""))
        self._mail_to.setText(e.get("to_addrs", ""))
        ev = e.get("events", {}) or {}
        self._ev_start.setChecked(bool(ev.get("start", True)))
        self._ev_done.setChecked(bool(ev.get("done", True)))
        self._ev_error.setChecked(bool(ev.get("error", True)))
        self._ev_stream.setChecked(bool(ev.get("stream_reconnect", True)))

    def _load_telegram(self, t: dict):
        self._tg_enabled.setChecked(bool(t.get("enabled", False)))
        self._tg_token.setText(t.get("bot_token", ""))
        for row in list(self._tg_rows):
            self._remove_tg_row(row)
        contacts = t.get("contacts", []) or []
        for c in contacts:
            self._add_tg_contact(c)
        if not contacts:
            self._add_tg_contact()  # começa com uma linha vazia pra preencher
        ev = t.get("events", {}) or {}
        self._tg_ev_start.setChecked(bool(ev.get("start", True)))
        self._tg_ev_done.setChecked(bool(ev.get("done", True)))
        self._tg_ev_error.setChecked(bool(ev.get("error", True)))
        self._tg_ev_stream.setChecked(bool(ev.get("stream_reconnect", True)))

    def _add_tg_contact(self, contact: dict | None = None):
        row = _TgContactRow(
            contact or {"name": "", "chat_id": "", "enabled": True},
            on_test=self._send_test_telegram_to,
            on_remove=self._remove_tg_row,
        )
        self._tg_rows.append(row)
        self._tg_contacts_box.addWidget(row)

    def _remove_tg_row(self, row):
        if row in self._tg_rows:
            self._tg_rows.remove(row)
        self._tg_contacts_box.removeWidget(row)
        row.deleteLater()

    def _gather_telegram_cfg(self) -> dict:
        contacts = [r.value() for r in self._tg_rows]
        # Linhas totalmente vazias (ex.: a linha inicial não preenchida) não
        # viram contato.
        contacts = [c for c in contacts if c["name"] or c["chat_id"]]
        return {
            "enabled": self._tg_enabled.isChecked(),
            "bot_token": self._tg_token.text().strip(),
            "contacts": contacts,
            "events": {
                "start": self._tg_ev_start.isChecked(),
                "done": self._tg_ev_done.isChecked(),
                "error": self._tg_ev_error.isChecked(),
                "stream_reconnect": self._tg_ev_stream.isChecked(),
            },
        }

    def _send_test_telegram(self):
        cfg = self._gather_telegram_cfg()
        if not telegram_notifier.is_configured(cfg):
            self._log("📨 Preencha o token do bot e ao menos um contato (com chat ID, "
                      "habilitado) antes de testar.", "warn")
            return
        self._log("📨 Enviando Telegram de teste…", "info")
        for c in telegram_notifier.active_contacts(cfg):
            self._send_test_telegram_to(c)

    def _send_test_telegram_to(self, contact: dict):
        """Teste para UM contato (botão da própria linha), usando o token
        digitado na tela (mesmo antes de salvar)."""
        cfg = self._gather_telegram_cfg()
        name = (contact.get("name") or "").strip() or contact.get("chat_id", "")
        if not cfg["bot_token"] or not str(contact.get("chat_id", "")).strip():
            self._log("📨 Preencha o token do bot e o chat ID deste contato antes de testar.", "warn")
            return
        telegram_notifier.notify_async(
            cfg,
            telegram_notifier.with_location(
                f"AutoTrigger V10 — mensagem de teste para {name}. Se você recebeu, "
                "os alertas estão configurados corretamente.", self._location.text()),
            log=self._log,
            contacts=[{"name": name, "chat_id": str(contact["chat_id"]).strip()}],
        )

    def _gather_email_cfg(self) -> dict:
        return {
            "enabled": self._mail_enabled.isChecked(),
            "smtp_host": self._smtp_host.text().strip(),
            "smtp_port": self._smtp_port.value(),
            "use_tls": self._use_tls.isChecked(),
            "username": self._mail_user.text().strip(),
            "password": self._mail_pass.text(),
            "from_addr": self._mail_from.text().strip(),
            "to_addrs": self._mail_to.text().strip(),
            "events": {
                "start": self._ev_start.isChecked(),
                "done": self._ev_done.isChecked(),
                "error": self._ev_error.isChecked(),
                "stream_reconnect": self._ev_stream.isChecked(),
            },
        }

    def _send_test_email(self):
        cfg = self._gather_email_cfg()
        if not emailer.is_configured(cfg):
            self._log("📧 Preencha servidor SMTP, remetente e destinatário antes de testar.", "warn")
            return
        self._log("📧 Enviando e-mail de teste…", "info")
        subject, body = emailer.with_location(
            "AutoTrigger V10 — e-mail de teste",
            "Este é um e-mail de teste do AutoTrigger V10. "
            "Se você recebeu, os alertas estão configurados corretamente.",
            self._location.text())
        emailer.notify_async(cfg, subject, body, log=self._log)

    def _load_devices(self, force: bool = False):
        if force or _DEV_CACHE["inputs"] is None:
            try:
                _DEV_CACHE["inputs"] = _audio.list_input_devices()
                _DEV_CACHE["outputs"] = _audio.list_output_devices()
            except Exception:
                _DEV_CACHE["inputs"] = _DEV_CACHE["outputs"] = []
        self._inputs = _DEV_CACHE["inputs"] or []
        self._outputs = _DEV_CACHE["outputs"] or []

        g = self._config.get_global()
        self._fill_combo(self._in_combo, self._inputs, g.get("default_input_device_id", ""),
                         g.get("default_input_device_name", ""))
        self._fill_combo(self._out_combo, self._outputs, g.get("default_output_device_id", ""),
                         g.get("default_output_device_name", ""))

    @staticmethod
    def _fill_combo(combo: QComboBox, devices: list, cur_id: str, cur_name: str = ""):
        combo.clear()
        names = [d["name"] for d in devices] or ["(nenhum)"]
        combo.addItems(names)
        for i, d in enumerate(devices):  # nome primeiro: o ID muda, o nome não
            if cur_name and d["name"] == cur_name:
                combo.setCurrentIndex(i)
                return
        for i, d in enumerate(devices):
            if d["id"] == cur_id:
                combo.setCurrentIndex(i)
                return
        if cur_id or cur_name:
            # Salvo, mas ausente neste PC: mostra isso em vez de fingir que o
            # primeiro da lista é o escolhido. O item não casa com nenhum
            # dispositivo no _save, então a configuração salva é preservada.
            combo.insertItem(0, f"⚠ {cur_name or cur_id} (não encontrado)")
            combo.setCurrentIndex(0)

    def _ask_import_mode(self, n_seq: int) -> str | None:
        """Pergunta como importar. Retorna "replace", "merge" ou None (cancelou)."""
        box = QMessageBox(self)
        box.setWindowTitle("Importar configurações")
        box.setIcon(QMessageBox.Question)
        box.setText(f"O arquivo tem {n_seq} sequência(s). Como importar?")
        box.setInformativeText(
            "Substituir tudo: troca as configurações globais e TODAS as sequências "
            "pelas do arquivo. Uma cópia da configuração atual é salva antes. "
            "Senha do e-mail e token do Telegram em branco no arquivo não apagam "
            "os atuais.\n\n"
            "Só adicionar as sequências: acrescenta as do arquivo às que você já "
            "tem, sem mexer em mais nada.\n\n"
            "Atenção: dispositivos de áudio (mic, saída e os passos de mute/unmute) "
            "são do computador de origem — em outro PC talvez seja preciso "
            "escolhê-los de novo."
        )
        b_replace = box.addButton("Substituir tudo", QMessageBox.DestructiveRole)
        b_merge = box.addButton("Só adicionar as sequências", QMessageBox.AcceptRole)
        b_cancel = box.addButton("Cancelar", QMessageBox.RejectRole)
        box.setDefaultButton(b_merge)     # a opção que não apaga nada
        box.setEscapeButton(b_cancel)
        box.exec()
        clicked = box.clickedButton()
        if clicked is b_replace:
            return "replace"
        if clicked is b_merge:
            return "merge"
        return None

    def _import_config(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Importar configurações", "", "Configuração (*.json);;Todos (*.*)")
        if not path:
            return
        try:
            incoming = self._config.read_import(path)
        except ValueError as exc:
            self._log(f"Não consegui importar: {exc}", "error")
            QMessageBox.warning(self, "Importar configurações",
                                f"Não consegui importar este arquivo:\n\n{exc}")
            return
        mode = self._ask_import_mode(len(incoming["sequences"]))
        if mode is None:
            return
        try:
            summary = self._config.import_from(path, mode)
        except (ValueError, OSError) as exc:
            self._log(f"Não consegui importar: {exc}", "error")
            QMessageBox.warning(self, "Importar configurações",
                                f"Não consegui importar este arquivo:\n\n{exc}")
            return
        if mode == "replace":
            bk = f" Cópia da configuração anterior: {summary['backup']}" if summary["backup"] else ""
            self._log(f"Configurações importadas (substituição total, "
                      f"{summary['sequences']} sequência(s)).{bk}", "success")
        else:
            self._log(f"{summary['sequences']} sequência(s) importada(s) e adicionada(s) "
                      f"às atuais.", "success")
        if self._on_imported:
            self._on_imported(summary)
        else:
            self._load()

    def _export_config(self):
        from datetime import datetime
        default = f"autotrigger-config-{datetime.now():%Y%m%d-%H%M}.json"
        path, _ = QFileDialog.getSaveFileName(
            self, "Exportar configurações", default, "Configuração (*.json)")
        if not path:
            return
        # Senha do e-mail e token do Telegram são credenciais: por padrão NÃO vão.
        with_secrets = QMessageBox.question(
            self, "Exportar configurações",
            "Incluir a senha do e-mail e o token do bot do Telegram no arquivo?"
            "\n\n"
            "Escolha \"Não\" se for compartilhar o arquivo — esses campos saem em "
            "branco. Escolha \"Sim\" para um backup seu ou para levar tudo a outro "
            "computador (guarde o arquivo em local seguro).",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        ) == QMessageBox.Yes
        try:
            self._config.export_to(path, include_secrets=with_secrets)
        except OSError as exc:
            self._log(f"Não consegui exportar as configurações: {exc}", "error")
            return
        n = len(self._config.get_sequences())
        self._log(f"Configurações exportadas ({n} sequência(s)"
                  f"{', com senhas/tokens' if with_secrets else ', sem senhas/tokens'}): "
                  f"{path}", "success")

    def _browse_medialog(self):
        path = QFileDialog.getExistingDirectory(
            self, "Selecionar pasta de log do player",
            self._ml_folder.text().strip() or "")
        if path:
            self._ml_folder.setText(path)

    def _browse_rds(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Arquivo TXT do RDS", self._rds_file.text().strip() or "",
            "Arquivos TXT (*.txt);;Todos (*.*)", options=QFileDialog.DontConfirmOverwrite)
        if path:
            self._rds_file.setText(path)

    def _gather_rds(self) -> dict:
        return {
            "enabled": self._rds_enabled.isChecked(),
            "file": self._rds_file.text().strip(),
            "prefix": self._rds_prefix.text(),          # mantém o espaço do fim ("Agora: ")
            "fixed_text": self._rds_fixed.text().strip(),
            "encoding": self._rds_enc.currentData() or "ascii",
            "max_chars": self._rds_max.value(),
            "uppercase": self._rds_upper.isChecked(),
        }

    def _test_rds(self):
        """Grava o texto fixo (com as opções da tela, mesmo sem salvar) no arquivo do RDS."""
        cfg = self._gather_rds()
        if not cfg["file"]:
            self._log("📻 Informe o arquivo TXT do RDS antes de testar.", "warn")
            return
        text = rds.format_text(cfg["fixed_text"], cfg)
        if not text:
            self._log("📻 Informe o texto fixo antes de testar.", "warn")
            return
        ok, why = rds.write_file(cfg["file"], text, cfg["encoding"])
        if ok:
            self._log(f"📻 ✓ Gravei \"{text}\" em {cfg['file']}.", "success")
        else:
            self._log(f"📻 ✗ {why}.", "error")

    def _browse_txt(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Selecionar arquivo TXT", "",
            "Arquivos TXT (*.txt);;Todos (*.*)",
        )
        if path:
            self._txt.setText(path)

    def _save(self):
        g = self._config.get_global()
        g["txt_file_path"] = self._txt.text().strip()
        g["location"] = self._location.text().strip()
        g["start_minimized"] = self._boot_min.isChecked()
        g["keep_alive"] = self._keep_alive.isChecked()
        g["auto_update"] = self._auto_update.isChecked()
        g["auto_update_hour"] = self._auto_update_hour.value()
        g["resume_window_seconds"] = self._resume_min.value() * 60
        if startup.is_supported():
            want = self._boot_windows.isChecked()
            # Ligado: regrava sempre (corrige o caminho se o app mudou de pasta).
            if (want or startup.is_enabled()) and not startup.set_enabled(want):
                self._log("Não consegui alterar a inicialização com o Windows.", "warn")
        g["medialog"] = {
            "enabled": self._ml_enabled.isChecked(),
            "folder": self._ml_folder.text().strip() or DEFAULT_MEDIALOG["folder"],
        }
        for d in self._inputs:
            if d["name"] == self._in_combo.currentText():
                g["default_input_device_id"] = d["id"]
                g["default_input_device_name"] = d["name"]
                break
        for d in self._outputs:
            if d["name"] == self._out_combo.currentText():
                g["default_output_device_id"] = d["id"]
                g["default_output_device_name"] = d["name"]
                break
        g["rds"] = self._gather_rds()
        g["email"] = self._gather_email_cfg()
        g["telegram"] = self._gather_telegram_cfg()
        g["streams"] = self._gather_streams()
        g["x32"] = {"host": self._x32_host.text().strip(), "port": self._x32_port.value()}
        self._sync_steps_with_streams(g["streams"])
        self._config.update_global(g)
        self._config.save()
        self._on_saved()


def _lbl_section(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("muted")
    lab.setWordWrap(True)
    return lab


class _StreamRow(QWidget):
    """Uma linha de streaming cadastrado: [nome] [URL] [remover]. Guarda o id."""

    def __init__(self, stream: dict, on_remove: Callable):
        super().__init__()
        self._id = stream.get("id", "")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self._name = QLineEdit(stream.get("name", ""))
        self._name.setPlaceholderText("nome (ex.: Gaúcha)")
        self._url = QLineEdit(stream.get("url", ""))
        self._url.setPlaceholderText("https://…/stream.m3u")
        rm = QPushButton("✕"); rm.setObjectName("icon_danger")
        rm.setToolTip("Remover streaming")
        rm.clicked.connect(lambda: on_remove(self))
        lay.addWidget(self._name, 1)
        lay.addWidget(self._url, 3)
        lay.addWidget(rm)

    def value(self) -> dict:
        return {"id": self._id, "name": self._name.text().strip(), "url": self._url.text().strip()}


class _TgContactRow(QWidget):
    """Uma linha de contato do Telegram: [✓ ativo] [nome] [chat_id] [testar] [remover]."""

    def __init__(self, contact: dict, on_test: Callable, on_remove: Callable):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        self._enabled = QCheckBox()
        self._enabled.setToolTip("Contato ativo (desmarque para pausar os alertas dele)")
        self._enabled.setChecked(bool(contact.get("enabled", True)))
        self._name = QLineEdit(contact.get("name", ""))
        self._name.setPlaceholderText("nome (ex.: João — plantão)")
        self._chat = QLineEdit(str(contact.get("chat_id", "")))
        self._chat.setPlaceholderText("chat_id (com ou sem '-')")

        test = QPushButton("📨"); test.setObjectName("icon")
        test.setToolTip("Enviar mensagem de teste só para este contato")
        test.clicked.connect(lambda: on_test(self.value()))
        rm = QPushButton("✕"); rm.setObjectName("icon_danger")
        rm.setToolTip("Remover contato")
        rm.clicked.connect(lambda: on_remove(self))

        lay.addWidget(self._enabled)
        lay.addWidget(self._name, 2)
        lay.addWidget(self._chat, 2)
        lay.addWidget(test)
        lay.addWidget(rm)

    def value(self) -> dict:
        return {
            "name": self._name.text().strip(),
            "chat_id": self._chat.text().strip(),
            "enabled": self._enabled.isChecked(),
        }
