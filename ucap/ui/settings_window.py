"""Settings window (opened from the tray). Closing it only hides it; Ucap keeps running in the tray."""
from __future__ import annotations

import html
import re
import threading
import time

from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QTextBlockFormat, QTextCharFormat, QTextCursor, QTextFormat
from PySide6.QtWidgets import (QAbstractItemView, QBoxLayout, QButtonGroup, QCheckBox, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLayout,
                               QInputDialog, QLabel, QLineEdit, QMenu, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton,
                               QListWidget, QListWidgetItem, QScrollArea, QStackedWidget, QTableWidget, QTableWidgetItem,
                               QTextBrowser, QVBoxLayout, QWidget)

from .. import __version__, dictation, i18n, meetings, player, speakers, transcriber
from ..audio import list_input_devices
from ..dictionary import suggest_terms
from ..errors import UcapError
from ..gemini_client import DEFAULT_MODEL, FALLBACK_MODELS, LANGUAGE_NAMES, MEETING_CHAIN
from ..hotkey import format_combo, is_modifiers_only, normalize_key
from ..keypool import MAX_KEYS, mask
from ..meeting_audio import MeetingAudio
from ..styles import APP_STYLES, STYLES
from . import theme as th

LANGS = ("auto", "id", "en", *LANGUAGE_NAMES)
TABS = ("general", "gemini", "dict", "snippets", "styles", "history", "meetings", "stats")
# Segoe Fluent Icons / MDL2 code points: Settings, Permissions (key), Dictionary, Paste, Font, History, People, Chart
GLYPHS = dict(zip(TABS, ("", "", "", "", "", "", "", "")))
COMPACT_WIDTH = 860  # narrower windows get an icon-only sidebar
NARROW_WIDTH = 720  # narrower windows stack the fields and buttons of the meetings page
SPLIT_WIDTH = 1180  # wider windows show the meeting list and the reading panel side by side
PAGE_MAX_WIDTH = 980
MEETINGS_MAX_WIDTH = 1360  # the list and the reading panel sit side by side
SPEAKER_COLORS = ("#2F6FDE", "#0B8A5F", "#8B5CF6", "#B45309", "#DB2777", "#0E7490", "#5B6472")


class _Bars(QWidget):
    """Small bar chart: one bar per (day, value)."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(150)
        self.data: list[tuple] = []

    def set_data(self, data):
        self.data = data
        self.update()

    def paintEvent(self, _):
        if not self.data:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        top = max(max(v for _, v in self.data), 1)
        slot = w / len(self.data)
        for i, (day, v) in enumerate(self.data):
            bar_h = (h - 40) * v / top
            x = i * slot + slot * 0.2
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(th.ACCENT if v else th.LINE))
            p.drawRoundedRect(QRectF(x, h - 22 - bar_h, slot * 0.6, max(bar_h, 3)), 4, 4)
            p.setPen(QColor(th.MUTED))
            p.drawText(QRectF(i * slot, h - 20, slot, 20), Qt.AlignCenter, f"{day.day}/{day.month}")
            if v:
                p.drawText(QRectF(i * slot, h - 22 - bar_h - 18, slot, 16), Qt.AlignCenter, str(v))
        p.end()


class _Flow(QLayout):
    """Lays buttons out left to right and wraps them onto the next line when the window is narrow."""

    def __init__(self, spacing=8):
        super().__init__()
        self._items = []
        self.setSpacing(spacing)
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._place(QRect(0, 0, width, 0), move=False)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._place(rect, move=True)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        return size

    def _place(self, rect, move):
        x, y, line = rect.x(), rect.y(), 0
        for item in self._items:
            hint = item.sizeHint()
            if x + hint.width() > rect.right() + 1 and line:
                x, y, line = rect.x(), y + line + self.spacing(), 0
            if move:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + self.spacing()
            line = max(line, hint.height())
        return y + line - rect.y()


class _Logo(QWidget):
    def __init__(self, size):
        super().__init__()
        self.setFixedSize(size, size)

    def paintEvent(self, _):
        p = QPainter(self)
        paint_size = self.width() - 2
        th.paint_logo(p, QRectF(1, 1, paint_size, paint_size))
        p.end()


def _esc(text):
    return html.escape(text or "")


def _label(text, name=None, wrap=False):
    lb = QLabel(text)
    if wrap:
        lb.setMinimumHeight(38 if name == "Muted" else 0)
    if name:
        lb.setObjectName(name)
    lb.setWordWrap(wrap)
    return lb


def _button(text, accent=False, slot=None):
    b = QPushButton(text)
    b.setCursor(Qt.PointingHandCursor)
    if accent:
        b.setProperty("accent", True)
    if slot:
        b.clicked.connect(slot)
    return b


def _table(headers, stretch_last=True):
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().hide()
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setShowGrid(False)
    t.setWordWrap(False)
    t.verticalHeader().setDefaultSectionSize(30)
    t.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    t.horizontalHeader().setHighlightSections(False)
    if stretch_last:
        t.horizontalHeader().setStretchLastSection(True)
    return t


def _fill(table, rows):
    table.setRowCount(0)
    for row in rows:
        r = table.rowCount()
        table.insertRow(r)
        for c, v in enumerate(row):
            table.setItem(r, c, QTableWidgetItem(v))


def _sel(table):
    rows = table.selectionModel().selectedRows()
    return rows[0].row() if rows else None


def _render_notes(edit, md):
    """Meeting notes as readable rich text: calm heading sizes, airy lines, AI suggestions on a tinted band."""
    edit.setMarkdown(md)
    doc = edit.document()
    cur = QTextCursor(doc)
    block, in_ai = doc.begin(), False
    while block.isValid():
        level = block.blockFormat().headingLevel()
        bf = QTextBlockFormat()
        bf.setLineHeight(135, 1)  # 1 = proportional
        bf.setBottomMargin(4)
        cur.setPosition(block.position())
        cur.setPosition(block.position() + max(0, block.length() - 1), QTextCursor.KeepAnchor)
        if level:
            in_ai = "(ai)" in block.text().lower()
            cf = QTextCharFormat()
            cf.setProperty(QTextFormat.FontSizeAdjustment, 0)  # markdown headings scale up on their own
            cf.setFontPointSize({1: 14, 2: 12}.get(level, 10.5))
            cf.setFontWeight(QFont.Bold)
            cf.setForeground(QColor(th.ACCENT_DARK if level == 2 else th.TEXT))
            cur.mergeCharFormat(cf)
            bf.setLineHeight(110, 1)
            bf.setTopMargin({1: 4, 2: 14}.get(level, 8))
            bf.setBottomMargin(6 if level < 3 else 3)
        elif in_ai and block.text().strip():
            bf.setBackground(QColor(th.ACCENT_SOFT))
        cur.mergeBlockFormat(bf)
        block = block.next()
    edit.moveCursor(QTextCursor.Start)


def _transcript_html(m, ui, at=None):
    """Speaker turns with links: t:<seconds> to listen, s:<speaker id> to name. `at` marks the turn of that moment."""
    order = {}
    marked = max((t[0] for t in m["turns"] if t[0] <= at + 0.5), default=None) if at is not None else None
    rows = []
    for s, e, who, lang, text in m["turns"]:
        color = th.ACCENT_DARK if who == speakers.ME else SPEAKER_COLORS[order.setdefault(who, len(order)) % len(SPEAKER_COLORS)]
        mark = f"background-color:{th.ACCENT_SOFT};" if s == marked else ""
        rows.append((s, f'<p style="margin:0 0 11px 0;{mark}"><a name="t{int(s)}"></a>'
                        f'<a href="t:{int(s)}" style="color:{th.MUTED};text-decoration:none">{transcriber.clock(s)}</a>'
                        f'&nbsp;&nbsp;<a href="s:{_esc(who)}" style="color:{color};text-decoration:none"><b>'
                        f'{_esc(meetings.speaker_name(m, who, ui))}</b></a>&nbsp;&nbsp;'
                        f'<span style="color:{th.MUTED}">{_esc(i18n.lang_name(ui, lang))}</span><br/>{_esc(text)}</p>'))
    for s, e, kind in meetings.gaps(m):
        rows.append((s, f'<p style="margin:0 0 11px 0;color:{th.MUTED}">{transcriber.clock(s)}-{transcriber.clock(e)}'
                        f'&nbsp;&nbsp;<i>{_esc(i18n.t(ui, "gap_" + kind))}</i></p>'))
    return "".join(r for _, r in sorted(rows, key=lambda r: r[0])), marked


def _card(page_lay, title=None, stretch=0):
    """A white rounded section on the page; returns its inner layout."""
    card = QFrame()
    card.setObjectName("Card")
    lay = QVBoxLayout(card)
    lay.setContentsMargins(20, 16, 20, 18)
    lay.setSpacing(10)
    if title:
        lay.addWidget(_label(title, "CardTitle"))
    page_lay.addWidget(card, stretch)
    return lay


class SettingsWindow(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setObjectName("Root")
        self.setWindowTitle("Ucap")
        self.setWindowIcon(th.logo_icon())
        self.resize(1000, 720)
        self.setMinimumSize(560, 480)
        self.tab_index = 0
        self._meet_view = "notes"
        self._meet_people = ""  # typed for the next meeting; survives a rebuild of the window
        self._chats: dict[str, list] = {}  # questions and answers per meeting id, or "all"
        self._meet_tick = QTimer(self, interval=1000, timeout=self.refresh_meeting)
        self._meet_tick.start()
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(0)
        self.build()

    def t(self, key, **kw):
        return i18n.t(self.app.settings["ui_lang"], key, **kw)

    def show_tab(self, tab=None):
        if tab in TABS:
            self.nav.setCurrentRow(TABS.index(tab))
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, e):
        e.ignore()
        self.hide()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._apply_compact()

    def _apply_compact(self):
        try:  # meetings: list beside the reading panel on wide windows, above it on narrow ones
            self.meet_split.setDirection(QBoxLayout.LeftToRight if self.width() >= SPLIT_WIDTH
                                         else QBoxLayout.TopToBottom)
            for lay in (self.meet_who, self.meet_top):
                lay.setDirection(QBoxLayout.LeftToRight if self.width() >= NARROW_WIDTH else QBoxLayout.TopToBottom)
        except (RuntimeError, AttributeError):
            pass
        compact = self.width() < COMPACT_WIDTH
        self.side.setFixedWidth(76 if compact else 224)
        for w in (self.brand_text, self.seg, self.version):
            w.setVisible(not compact)
        for i, key in enumerate(TABS):
            self.nav.item(i).setText("" if compact else self.t(f"tab_{key}"))

    # ---- build ----
    def build(self):
        while self._layout.count():
            w = self._layout.takeAt(0).widget()
            if w:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._layout.addWidget(self._sidebar())
        content = QWidget()
        content.setObjectName("Content")
        cl = QVBoxLayout(content)
        cl.setContentsMargins(28, 22, 28, 14)
        cl.setSpacing(12)
        top = QHBoxLayout()
        self.page_title = _label("", "PageTitle")
        top.addWidget(self.page_title)
        top.addStretch()
        self.hk_badge = _label("", "HkBadge")
        top.addWidget(self.hk_badge, 0, Qt.AlignVCenter)
        cl.addLayout(top)
        cl.addWidget(self._status())
        self.stack = QStackedWidget()
        for key, builder in zip(TABS, (self._tab_general, self._tab_gemini, self._tab_dict, self._tab_snippets,
                                       self._tab_styles, self._tab_history, self._tab_meetings,
                                       self._tab_stats)):
            page = QWidget()
            page.setMaximumWidth(MEETINGS_MAX_WIDTH if key == "meetings" else PAGE_MAX_WIDTH)
            self._page_lay = QVBoxLayout(page)
            self._page_lay.setContentsMargins(0, 4, 6, 8)
            self._page_lay.setSpacing(14)
            multi = key in ("general", "meetings", "stats")
            builder(_card(self._page_lay, stretch=0 if multi else 1))
            if key in ("general", "stats"):
                self._page_lay.addStretch()
            holder = QWidget()  # centres the page on wide windows
            hl = QHBoxLayout(holder)
            hl.setContentsMargins(0, 0, 0, 0)
            hl.addWidget(page, 1)
            scroll = QScrollArea()  # a page taller than the window scrolls instead of squeezing its widgets
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.NoFrame)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            scroll.setWidget(holder)
            self.stack.addWidget(scroll)
        cl.addWidget(self.stack, 1)
        self._layout.addWidget(content, 1)
        self.nav.currentRowChanged.connect(self._go)
        self.nav.setCurrentRow(self.tab_index)
        self._go(self.tab_index)
        self._apply_compact()
        self.refresh_status()

    def _go(self, i):
        if i < 0:
            return
        self.tab_index = i
        self.stack.setCurrentIndex(i)
        self.page_title.setText(self.t(f"tab_{TABS[i]}"))

    def _sidebar(self):
        side = QFrame()
        side.setObjectName("Side")
        self.side = side
        v = QVBoxLayout(side)
        v.setContentsMargins(14, 20, 14, 14)
        v.setSpacing(6)
        brand = QHBoxLayout()
        brand.setSpacing(10)
        brand.addWidget(_Logo(36))
        self.brand_text = QWidget()
        col = QVBoxLayout(self.brand_text)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        col.addWidget(_label("Ucap", "Title"))
        col.addWidget(_label(self.t("tagline"), "Tagline"))
        brand.addWidget(self.brand_text, 1)
        v.addLayout(brand)
        v.addSpacing(18)
        self.nav = QListWidget()
        self.nav.setObjectName("Nav")
        self.nav.setIconSize(QSize(20, 20))
        self.nav.setFocusPolicy(Qt.NoFocus)
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.nav.setCursor(Qt.PointingHandCursor)
        for key in TABS:
            item = QListWidgetItem(th.glyph_icon(GLYPHS[key]), self.t(f"tab_{key}"))
            item.setToolTip(self.t(f"tab_{key}"))
            item.setSizeHint(QSize(0, 42))
            self.nav.addItem(item)
        v.addWidget(self.nav, 1)
        self.seg = QFrame()
        self.seg.setObjectName("Seg")
        sl = QHBoxLayout(self.seg)
        sl.setContentsMargins(3, 3, 3, 3)
        sl.setSpacing(2)
        for code in ("id", "en"):
            b = QPushButton(code.upper())
            b.setCheckable(True)
            b.setChecked(self.app.settings["ui_lang"] == code)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, c=code: self.app.set_ui_lang(c))
            sl.addWidget(b)
        v.addWidget(self.seg)
        self.version = _label(f"v{__version__}", "Version")
        v.addWidget(self.version)
        return side

    def _status(self):
        s = QFrame()
        s.setObjectName("Status")
        lay = QHBoxLayout(s)
        lay.setContentsMargins(14, 10, 14, 10)
        self.status_dot = QLabel()
        self.status_dot.setFixedSize(10, 10)
        lay.addWidget(self.status_dot)
        lay.addSpacing(6)
        self.status_lbl = QLabel()
        self.status_lbl.setWordWrap(True)
        lay.addWidget(self.status_lbl, 1)
        return s

    def refresh_status(self):
        ok = self.app.has_key()
        hk = format_combo(self.app.settings["hotkey"])
        self.status_lbl.setText(self.t("status_ready", hk=hk) if ok else self.t("status_nokey"))
        self.hk_badge.setText(hk)
        s = self.app.settings
        self.hk_badge.setToolTip(" · ".join(f"{self.t(lb)}: {format_combo(s[k])}" for k, lb in self.app.HOTKEYS))
        self.status_dot.setStyleSheet(f"background:{th.OK if ok else th.ACCENT}; border-radius:5px;")

    def _changed(self, key, value):
        self.app.settings[key] = value
        self.app.apply_settings()

    # ---- General ----
    def _tab_general(self, lay):
        s = self.app.settings
        lay.addWidget(_label(self.t("sec_hotkeys"), "CardTitle"))
        g = QGridLayout()
        g.setHorizontalSpacing(18)
        g.setVerticalSpacing(10)
        g.setColumnStretch(1, 1)
        self._hk_row(g, 0, "hotkey", "hotkey")
        g.addWidget(_label(self.t("hotkey_help"), "Muted", wrap=True), 1, 1)
        self._hk_row(g, 2, "cmd_hotkey", "command_hotkey")
        g.addWidget(_label(self.t("cmd_help"), "Muted", wrap=True), 3, 1)
        self._hk_row(g, 4, "paste_hotkey", "paste_hotkey")
        self._hk_row(g, 5, "meet_hotkey", "meeting_hotkey")
        self.hk_warn = QLabel(self.t("hotkey_conflict_saved"))
        self.hk_warn.setWordWrap(True)
        self.hk_warn.setStyleSheet(f"color:{th.ERR}; font-weight:700;")
        self.hk_warn.setVisible(self.app.hotkey_conflicts())
        g.addWidget(self.hk_warn, 6, 1)
        lay.addLayout(g)

        rec = _card(self._page_lay, self.t("sec_recording"))
        g = QGridLayout()
        g.setHorizontalSpacing(18)
        g.setVerticalSpacing(10)
        g.setColumnStretch(1, 1)
        g.addWidget(_label(self.t("mic"), "Field"), 0, 0)
        devices = list_input_devices()
        self._dev_ids = [None] + [i for i, _ in devices]
        mic = QComboBox()
        mic.addItems([self.t("mic_default")] + [n for _, n in devices])
        mic.setCurrentIndex(self._dev_ids.index(s["mic_device"]) if s["mic_device"] in self._dev_ids else 0)
        mic.setMinimumWidth(220)
        mic.currentIndexChanged.connect(lambda i: self._changed("mic_device", self._dev_ids[i]))
        g.addWidget(mic, 0, 1)
        g.addWidget(_label(self.t("language"), "Field"), 1, 0)
        lang = QComboBox()
        lang.addItems([LANGUAGE_NAMES[c] if c in LANGUAGE_NAMES else self.t(f"lang_{c}") for c in LANGS])
        lang.setCurrentIndex(LANGS.index(s["language"]) if s["language"] in LANGS else 0)
        lang.setMinimumWidth(180)
        lang.currentIndexChanged.connect(lambda i: self._changed("language", LANGS[i]))
        g.addWidget(lang, 1, 1, Qt.AlignLeft)
        rec.addLayout(g)

        opts = _card(self._page_lay, self.t("sec_options"))
        for key, label in (("sound_cues", "sound_cues"), ("voice_send", "voice_send"), ("use_window_title", "use_window_title"), ("romanize", "romanize"),
                           ("check_updates", "check_updates"),
                           ("start_with_windows", "autostart"), ("keep_audio", "keep_audio")):
            cb = QCheckBox(self.t(label))
            cb.setChecked(bool(s[key]))
            cb.toggled.connect(lambda v, k=key: self._changed(k, v))
            opts.addWidget(cb)

        backup = _card(self._page_lay, self.t("sec_backup"))
        backup.addWidget(_label(self.t("export_note"), "Muted", wrap=True))
        io = QHBoxLayout()
        io.addWidget(_button(self.t("export"), slot=self._export))
        io.addWidget(_button(self.t("import"), slot=self._import))
        io.addStretch()
        backup.addLayout(io)

    def _hk_row(self, g, row, label, key):
        g.addWidget(_label(self.t(label), "Field"), row, 0)
        box = QHBoxLayout()
        edit = QLineEdit(format_combo(self.app.settings[key]))
        edit.setReadOnly(True)
        edit.setFixedWidth(150)
        btn = _button(self.t("hotkey_record"))
        btn.clicked.connect(lambda: self._record_hotkey(key, edit, btn))
        box.addWidget(edit)
        box.addWidget(btn)
        box.addStretch()
        g.addLayout(box, row, 1)

    def _export(self):
        path, _ = QFileDialog.getSaveFileName(self, "Ucap", "ucap-settings.json", self.t("json_files"))
        if path:
            self.app.export_settings(path)
            QMessageBox.information(self, "Ucap", self.t("exported"))

    def _import(self):
        path, _ = QFileDialog.getOpenFileName(self, "Ucap", "", self.t("json_files"))
        if not path or QMessageBox.question(self, "Ucap", self.t("confirm_import")) != QMessageBox.Yes:
            return
        try:
            n = self.app.import_settings(path)
        except (OSError, ValueError):
            QMessageBox.warning(self, "Ucap", self.t("import_bad"))
            return
        QMessageBox.information(self, "Ucap", self.t("imported", n=n))

    def _record_hotkey(self, key, edit, btn):
        btn.setText(self.t("hotkey_press"))
        btn.setEnabled(False)
        self.app.pause_hotkey(True)

        def work():
            try:
                import keyboard
                combo = keyboard.read_hotkey(suppress=False)
            except Exception:
                combo = ""
            self.app.post(("call", lambda: done(combo)))

        def done(combo):
            self.app.pause_hotkey(False)
            btn.setText(self.t("hotkey_record"))
            btn.setEnabled(True)
            keys = list(dict.fromkeys(normalize_key(k) for k in combo.split("+") if k.strip()))
            if keys and keys != ["esc"]:
                value = "+".join(keys)
                if key in ("paste_hotkey", "meeting_hotkey") and is_modifiers_only(value):
                    QMessageBox.warning(self, "Ucap", self.t("hotkey_needs_key"))
                    return
                other = self.app.hotkey_conflict(key, value)
                if other:
                    QMessageBox.warning(self, "Ucap", self.t("hotkey_conflict", other=self.t(other)))
                    return
                edit.setText(format_combo(value))
                self._changed(key, value)
                self.hk_warn.setVisible(self.app.hotkey_conflicts())
                self.refresh_status()

        threading.Thread(target=work, daemon=True).start()

    # ---- Gemini ----
    def _tab_gemini(self, lay):
        self._key_msg: dict[str, tuple[str, str]] = {}
        lay.addWidget(_label(self.t("keys_title"), "CardTitle"))
        lay.addWidget(_label(self.t("keys_note"), "Muted", wrap=True))
        lay.addWidget(_label(self.t("privacy_note"), "Muted", wrap=True))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setMinimumHeight(150)
        inner = QWidget()
        inner.setObjectName("Inner")
        self.keys_layout = QVBoxLayout(inner)
        self.keys_layout.setContentsMargins(0, 4, 6, 4)
        self.keys_layout.setSpacing(6)
        scroll.setWidget(inner)
        lay.addWidget(scroll, 1)

        add = QHBoxLayout()
        self.new_label = QLineEdit()
        self.new_label.setPlaceholderText(self.t("key_label_ph"))
        self.new_label.setFixedWidth(150)
        self.new_secret = QLineEdit()
        self.new_secret.setEchoMode(QLineEdit.Password)
        self.new_secret.setPlaceholderText("AIza…")
        self.add_btn = _button(self.t("add_key"), True, self._add_key)
        add.addWidget(self.new_label)
        add.addWidget(self.new_secret, 1)
        add.addWidget(self.add_btn)
        lay.addLayout(add)
        self.key_status = _label("", wrap=True)
        self.key_status.hide()
        lay.addWidget(self.key_status)

        sep = QFrame()
        sep.setObjectName("Sep")
        lay.addSpacing(6)
        lay.addWidget(sep)
        lay.addSpacing(6)
        mrow = QHBoxLayout()
        mrow.addWidget(_label(self.t("model"), "Field"))
        mrow.addSpacing(12)
        self.model_box = QComboBox()
        self.model_box.setEditable(True)
        self.model_box.setMinimumWidth(200)
        self.model_box.currentTextChanged.connect(
            lambda v: self._changed("model", v.strip() or DEFAULT_MODEL))
        mrow.addWidget(self.model_box)
        self.refresh_btn = _button(self.t("refresh"), slot=self._refresh_models)
        mrow.addWidget(self.refresh_btn)
        mrow.addStretch()
        lay.addLayout(mrow)
        lay.addWidget(_label(self.t("model_note", default=DEFAULT_MODEL), "Muted", wrap=True))
        cb = QCheckBox(self.t("double_check"))
        cb.setChecked(bool(self.app.settings["double_check"]))
        cb.toggled.connect(lambda v: self._changed("double_check", v))
        lay.addWidget(cb)
        lay.addWidget(_label(self.t("double_check_note", speech=transcriber.SPEECH_MODEL, strong=dictation.STRONG[0]),
                             "Muted", wrap=True))
        mrow = QHBoxLayout()
        mrow.addWidget(_label(self.t("meeting_model"), "Field"))
        mrow.addSpacing(12)
        self.meeting_model_box = QComboBox()
        self.meeting_model_box.setMinimumWidth(260)
        self.meeting_model_box.currentIndexChanged.connect(
            lambda i: self._changed("meeting_model", self.meeting_model_box.itemData(i) or ""))
        mrow.addWidget(self.meeting_model_box)
        mrow.addStretch()
        lay.addLayout(mrow)
        lay.addWidget(_label(self.t("meeting_model_note", speech=transcriber.SPEECH_MODEL), "Muted", wrap=True))
        self.fill_models()
        self.refresh_keys()

    def refresh_keys(self):
        lay = self.keys_layout
        while lay.count():
            w = lay.takeAt(0).widget()
            if w:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        keys = self.app.settings["keys"]
        if not keys:
            lay.addWidget(_label(self.t("keys_empty"), "Muted", wrap=True))
        for i, k in enumerate(keys):
            lay.addWidget(self._key_row(k, i, len(keys)))
        lay.addStretch()
        full = len(keys) >= MAX_KEYS
        self.add_btn.setEnabled(not full)
        self.add_btn.setText(self.t("keys_full") if full else self.t("add_key"))
        self.refresh_status()

    def _key_state(self, k):
        kid = k["id"]
        if not self.app.secret(kid):
            return self.t("ks_missing"), th.ERR
        if k.get("invalid"):
            return self.t("ks_invalid"), th.ERR
        if not k.get("enabled", True):
            return self.t("ks_disabled"), th.MUTED
        blocks = self.app.pool.blocks_for(kid)
        if not blocks:
            return self.t("ks_ok"), th.OK
        now = time.time()
        parts = [self.t("ks_daily", model=m, time=time.strftime("%H:%M", time.localtime(u))) if daily
                 else self.t("ks_minute", model=m, secs=max(1, int(u - now))) for m, u, daily in blocks]
        return "; ".join(parts), th.ACCENT_DARK

    def _key_row(self, k, i, n):
        kid = k["id"]
        row = QFrame()
        row.setObjectName("KeyRow")
        h = QHBoxLayout(row)
        h.setContentsMargins(10, 8, 10, 8)
        cb = QCheckBox()
        cb.setChecked(k.get("enabled", True))
        cb.setToolTip(self.t("key_enabled"))
        cb.toggled.connect(lambda v: self._toggle_key(k, v))
        h.addWidget(cb, 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(1)
        secret = self.app.secret(kid)
        col.addWidget(QLabel(f"<b>{_esc(k.get('label', ''))}</b>&nbsp;&nbsp;"
                             f"<span style='color:{th.MUTED}'>{_esc(mask(secret)) if secret else ''}</span>"))
        text, color = self._key_state(k)
        st = QLabel(text)
        st.setWordWrap(True)
        st.setStyleSheet(f"color:{color}; font-weight:700; font-size:9pt;")
        col.addWidget(st)
        counts = self.app.pool.today_counts(kid)
        used = " · ".join(f"{m.removeprefix('gemini-')} {c}" for m, c in sorted(counts.items()))
        col.addWidget(_label(self.t("ks_today", counts=used or "0"), "Muted"))
        if kid in self._key_msg:
            msg, mcolor = self._key_msg[kid]
            ml = QLabel(msg)
            ml.setWordWrap(True)
            ml.setStyleSheet(f"color:{mcolor}; font-size:9pt;")
            col.addWidget(ml)
        h.addLayout(col, 1)
        for text, slot, enabled in ((self.t("test_key"), lambda: self._test_key(kid), True),
                                    ("▲", lambda: self._move_key(kid, -1), i > 0),
                                    ("▼", lambda: self._move_key(kid, 1), i < n - 1),
                                    (self.t("remove"), lambda: self._remove_key(k), True)):
            b = _button(text, slot=slot)
            b.setEnabled(enabled)
            if text in ("▲", "▼"):
                b.setFixedWidth(34)
            h.addWidget(b, 0, Qt.AlignTop)
        return row

    def _toggle_key(self, k, on):
        k["enabled"] = on
        self.app.settings.save()
        self.refresh_keys()

    def _move_key(self, kid, delta):
        self.app.move_key(kid, delta)
        self.refresh_keys()

    def _remove_key(self, k):
        ask = self.t("confirm_remove_key", label=k.get("label", ""))
        if QMessageBox.question(self, "Ucap", ask) == QMessageBox.Yes:
            self.app.remove_key(k["id"])
            self._key_msg.pop(k["id"], None)
            self.refresh_keys()

    def _add_key(self):
        secret = self.new_secret.text().strip()
        if not secret:
            return
        try:
            self.app.add_key(self.new_label.text(), secret)
        except Exception as exc:  # keyring failure
            self._set_key_status(str(exc), th.ERR)
            return
        self.new_label.clear()
        self.new_secret.clear()
        self.key_status.hide()
        self.refresh_keys()

    def fill_models(self):
        box = self.model_box
        box.blockSignals(True)
        box.clear()
        box.addItems(self.app.settings["model_list"] or FALLBACK_MODELS)
        box.setCurrentText(self.app.settings["model"])
        box.blockSignals(False)
        box, chosen = self.meeting_model_box, self.app.settings["meeting_model"]
        box.blockSignals(True)
        box.clear()
        box.addItem(self.t("meeting_model_auto"), "")
        for name in dict.fromkeys([*(self.app.settings["model_list"] or MEETING_CHAIN), *([chosen] if chosen else [])]):
            box.addItem(name, name)
        box.setCurrentIndex(max(0, box.findData(chosen)))
        box.blockSignals(False)

    def _refresh_models(self):
        self.refresh_btn.setEnabled(False)

        def done(err):
            self.refresh_btn.setEnabled(True)
            if err:
                self._set_key_status(i18n.error_text(self.app.settings["ui_lang"], err), th.ERR)

        self.app.refresh_models(done)

    def _set_key_status(self, text, color):
        self.key_status.setText(text)
        self.key_status.show()
        self.key_status.setStyleSheet(f"color:{color}; font-weight:700;")

    def _test_key(self, kid):
        model = self.model_box.currentText().strip() or DEFAULT_MODEL
        self._key_msg[kid] = (self.t("testing"), th.MUTED)
        self.refresh_keys()

        def done(result, err):
            if err is not None:
                self._key_msg[kid] = (i18n.error_text(self.app.settings["ui_lang"], err), th.ERR)
            elif result["model_error"] is None:
                self._key_msg[kid] = (self.t("key_ok", model=model, secs=f"{result['elapsed']:.1f}"), th.OK)
            else:
                self._key_msg[kid] = (self.t("key_ok_model_bad", model=model, default=DEFAULT_MODEL), th.ACCENT_DARK)
            self.refresh_keys()

        self.app.test_key(kid, model, done)

    # ---- Dictionary ----
    def _tab_dict(self, lay):
        lay.addWidget(_label(self.t("dict_help"), "Muted", wrap=True))
        row = QHBoxLayout()
        entry = QLineEdit()
        entry.setPlaceholderText("PT Sinar Jaya, Kubernetes, Bu Ratna…")
        row.addWidget(entry, 1)
        table = _table([self.t("text")])
        words = self.app.settings["dictionary"]

        def refresh():
            _fill(table, [(w,) for w in words])

        def add():
            w = entry.text().strip()
            if w and w not in words:
                words.append(w)
                self.app.apply_settings()
                refresh()
            entry.clear()

        def remove():
            i = _sel(table)
            if i is not None:
                del words[i]
                self.app.apply_settings()
                refresh()

        def suggest():
            found = suggest_terms([e["text"] for e in self.app.history.items], words)
            if not found:
                QMessageBox.information(self, "Ucap", self.t("dict_suggest_none"))
            elif QMessageBox.question(self, "Ucap", self.t("dict_suggest_ask") + "\n\n" + ", ".join(found)) == QMessageBox.Yes:
                words.extend(found)
                self.app.apply_settings()
                refresh()

        entry.returnPressed.connect(add)
        row.addWidget(_button(self.t("add"), True, add))
        row.addWidget(_button(self.t("remove"), slot=remove))
        row.addWidget(_button(self.t("dict_suggest"), slot=suggest))
        lay.addLayout(row)
        lay.addWidget(table, 1)
        self.refresh_dict = refresh
        refresh()

    # ---- Snippets ----
    def _tab_snippets(self, lay):
        lay.addWidget(_label(self.t("snip_help"), "Muted", wrap=True))
        table = _table([self.t("trigger"), self.t("expansion")])
        table.setColumnWidth(0, 200)
        lay.addWidget(table, 1)
        g = QGridLayout()
        g.setHorizontalSpacing(12)
        g.setColumnStretch(1, 1)
        trig = QLineEdit()
        trig.setPlaceholderText("tanda tangan email")
        exp = QPlainTextEdit()
        exp.setFixedHeight(70)
        exp.setPlaceholderText("Salam,\nNama Anda\n0812-…")
        g.addWidget(_label(self.t("trigger"), "Field"), 0, 0)
        g.addWidget(trig, 0, 1)
        g.addWidget(_label(self.t("expansion"), "Field"), 1, 0, Qt.AlignTop)
        g.addWidget(exp, 1, 1)
        snips = self.app.settings["snippets"]

        def refresh():
            _fill(table, [(s["trigger"], s["expansion"].replace("\n", " ⏎ ")) for s in snips])

        def on_select():
            i = _sel(table)
            if i is not None:
                trig.setText(snips[i]["trigger"])
                exp.setPlainText(snips[i]["expansion"])

        def save(new):
            tr, ex = trig.text().strip(), exp.toPlainText().rstrip("\n")
            if not tr or not ex:
                return
            i = _sel(table)
            if new or i is None:
                snips.append({"trigger": tr, "expansion": ex})
            else:
                snips[i] = {"trigger": tr, "expansion": ex}
            self.app.apply_settings()
            refresh()

        def remove():
            i = _sel(table)
            if i is not None:
                del snips[i]
                self.app.apply_settings()
                refresh()

        table.itemSelectionChanged.connect(on_select)
        btns = QHBoxLayout()
        btns.addWidget(_button(self.t("add"), True, lambda: save(True)))
        btns.addWidget(_button(self.t("edit"), slot=lambda: save(False)))
        btns.addWidget(_button(self.t("remove"), slot=remove))
        btns.addStretch()
        g.addLayout(btns, 2, 1)
        lay.addLayout(g)
        refresh()

    # ---- Per-app styles ----
    def _tab_styles(self, lay):
        lay.addWidget(_label(self.t("styles_help"), "Muted", wrap=True))
        names = [self.t(f"style_{s}") for s in STYLES]
        top = QHBoxLayout()
        top.addWidget(_label(self.t("default_style"), "Field"))
        dflt = QComboBox()
        dflt.addItems(names)
        ds = self.app.settings["default_style"]
        dflt.setCurrentIndex(STYLES.index(ds) if ds in STYLES else 1)
        dflt.currentIndexChanged.connect(lambda i: self._changed("default_style", STYLES[i]))
        top.addWidget(dflt)
        top.addStretch()
        lay.addLayout(top)
        table = _table([self.t("app_exe"), self.t("style")])
        table.setColumnWidth(0, 340)
        lay.addWidget(table, 1)
        m = self.app.settings["app_styles"]
        keys: list[str] = []
        form = QHBoxLayout()
        exe = QLineEdit()
        exe.setPlaceholderText("Notion.exe")
        sty = QComboBox()
        sty.addItems([self.t(f"style_{x}") for x in APP_STYLES])
        sty.setCurrentIndex(1)

        def refresh():
            keys[:] = sorted(m, key=str.lower)
            _fill(table, [(k, self.t(f"style_{m[k]}")) for k in keys])

        def on_select():
            i = _sel(table)
            if i is not None:
                exe.setText(keys[i])
                sty.setCurrentIndex(APP_STYLES.index(m[keys[i]]) if m[keys[i]] in APP_STYLES else 1)

        def save():
            e = exe.text().strip()
            if e:
                if not e.lower().endswith((".exe", ".bin")):
                    e += ".exe"
                for k in [k for k in m if k.lower() == e.lower()]:
                    del m[k]
                m[e] = APP_STYLES[sty.currentIndex()]
                self.app.apply_settings()
                refresh()

        def remove():
            i = _sel(table)
            if i is not None:
                m.pop(keys[i], None)
                self.app.apply_settings()
                refresh()

        table.itemSelectionChanged.connect(on_select)
        form.addWidget(exe, 1)
        form.addWidget(sty)
        form.addWidget(_button(self.t("save"), True, save))
        form.addWidget(_button(self.t("remove"), slot=remove))
        lay.addLayout(form)
        refresh()

    # ---- History ----
    def _tab_history(self, lay):
        btns = _Flow()
        table = _table([self.t("time"), self.t("app"), self.t("via_col"), self.t("text")])
        table.setColumnWidth(0, 140)
        table.setColumnWidth(1, 120)
        table.setColumnWidth(2, 150)
        self.hist_table = table
        items = lambda: self.app.history.items  # noqa: E731

        def current():
            i = _sel(table)
            return items()[i] if i is not None and i < len(items()) else None

        def copy():
            e = current()
            if e:
                self.app.copy_text(e["text"])

        def reinsert():
            e = current()
            if e:
                self.app.reinsert(e["text"])

        def add_dict():
            e = current()
            if not e:
                return
            word, ok = QInputDialog.getText(self, "Ucap", self.t("add_dict_prompt"), text=e["text"][:60])
            word = word.strip()
            if ok and word and word not in self.app.settings["dictionary"]:
                self.app.settings["dictionary"].append(word)
                self.app.apply_settings()
                self.refresh_dict()

        def remove():
            i = _sel(table)
            if i is not None:
                self.app.history.remove(i)
                self.refresh_history()

        def clear():
            if QMessageBox.question(self, "Ucap", self.t("confirm_clear")) == QMessageBox.Yes:
                self.app.history.clear()
                self.refresh_history()

        btns.addWidget(_button(self.t("copy"), True, copy))
        btns.addWidget(_button(self.t("reinsert"), slot=reinsert))
        btns.addWidget(_button(self.t("add_dict"), slot=add_dict))
        btns.addWidget(_button(self.t("remove"), slot=remove))
        btns.addWidget(_button(self.t("clear_all"), slot=clear))
        btns.addWidget(_button(self.t("acc_open"), slot=lambda: self._accuracy(current())))
        lay.addLayout(btns)
        lay.addWidget(table, 1)
        table.doubleClicked.connect(lambda _: copy())
        self.refresh_history()

    def _accuracy(self, entry=None):
        from .dialogs import AccuracyDialog
        d = AccuracyDialog(self, entry)
        if entry and d.file and d.file != d.data.recording_of(entry):  # or a wrong sentence would be taught
            QMessageBox.information(self, "Ucap", self.t("acc_no_recording"))
        d.exec()

    def refresh_history(self):
        _fill(self.hist_table, [(e["time"], e["app"],
                                 " · ".join(x for x in (e.get("key", ""), e.get("model", "").removeprefix("gemini-")) if x),
                                 e["text"].replace("\n", " ⏎ "))
                                for e in self.app.history.items])

    # ---- Meetings ----
    def _tab_meetings(self, lay):
        lay.addWidget(_label(self.t("meet_rec_title"), "CardTitle"))
        lay.addWidget(_label(self.t("meet_help"), "Muted", wrap=True))
        me = self.meet_me = QLineEdit(self.app.settings["my_name"])
        me.setPlaceholderText(self.t("meet_my_name_ph"))
        me.editingFinished.connect(lambda: self._changed("my_name", me.text().strip()))
        self.meet_people = QLineEdit(self._meet_people)
        self.meet_people.setPlaceholderText(self.t("meet_people_ph"))
        self.meet_people.textChanged.connect(self._people_changed)
        self.meet_who = QBoxLayout(QBoxLayout.LeftToRight)
        self.meet_who.setSpacing(12)
        for key, field, stretch in (("meet_my_name", me, 1), ("meet_people", self.meet_people, 3)):
            row = QHBoxLayout()
            row.setSpacing(12)
            row.addWidget(_label(self.t(key), "Field"))
            row.addWidget(field, 1)
            self.meet_who.addLayout(row, stretch)
        lay.addLayout(self.meet_who)
        options = _Flow(spacing=18)
        for key in ("meeting_offer", "meeting_system_audio", "meeting_screen_speakers", "meeting_keep_audio"):
            cb = QCheckBox(self.t(key.replace("meeting_", "meet_"), days=meetings.AUDIO_DAYS))
            if key == "meeting_keep_audio":
                cb.setToolTip(self.t("meet_keep_audio_tip"))
            cb.setChecked(bool(self.app.settings[key]))
            cb.toggled.connect(lambda v, k=key: self._changed(k, v))
            options.addWidget(cb)
        lay.addLayout(options)
        top = QHBoxLayout()
        self.meet_btn = _button("", True, self.app.meeting_toggle)
        self.meet_status = _label("", wrap=True)
        top.addWidget(self.meet_btn)
        top.addWidget(self.meet_status, 1)
        lay.addLayout(top)
        self.meet_bar = QProgressBar()
        self.meet_bar.setTextVisible(False)
        self.meet_bar.setMaximum(100)
        self.meet_bar.setFixedHeight(6)
        self.meet_bar.hide()
        lay.addWidget(self.meet_bar)

        holder = QWidget()
        self.meet_split = QBoxLayout(QBoxLayout.LeftToRight, holder)
        self.meet_split.setContentsMargins(0, 0, 0, 0)
        self.meet_split.setSpacing(14)
        self._page_lay.addWidget(holder, 1)

        lay = _card(self.meet_split, self.t("meet_list_title"), stretch=2)
        self.meet_filter = QLineEdit()
        self.meet_filter.setPlaceholderText(self.t("meet_search_ph"))
        self.meet_filter.setClearButtonEnabled(True)
        self.meet_filter.textChanged.connect(lambda _: self.refresh_meetings_list())
        lay.addWidget(self.meet_filter)
        table = _table([self.t("meet_col_title"), self.t("meet_col_date"), self.t("meet_col_len")])
        hdr = table.horizontalHeader()  # the title column takes the spare width, so narrow windows still show all
        hdr.setStretchLastSection(False)
        hdr.setSectionResizeMode(0, QHeaderView.Stretch)
        for c in (1, 2):
            hdr.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        table.setMinimumHeight(170)
        self.meet_table = table
        self._meet_rows = []
        lay.addWidget(table, 1)

        lay = _card(self.meet_split, stretch=3)
        self.meet_top = QBoxLayout(QBoxLayout.LeftToRight)
        self.meet_top.setSpacing(6)
        top = QHBoxLayout()
        top.setSpacing(6)
        self._meet_btns = {}
        group = QButtonGroup(self)
        for view in ("notes", "transcript", "ask"):
            b = _button(self.t(f"meet_{view}" if view != "ask" else "meet_tab_ask"),
                        slot=lambda _=False, v=view: self._meet_show(v))
            b.setObjectName("SegTab")
            b.setCheckable(True)
            group.addButton(b)
            self._meet_btns[view] = b
            top.addWidget(b)
        top.addStretch()
        self.meet_top.addLayout(top, 1)
        top = QHBoxLayout()
        top.setSpacing(6)
        self.meet_name_btn = _button(self.t("meet_speakers"), slot=lambda: self._meet_name())
        top.addWidget(self.meet_name_btn)
        more = _button(self.t("meet_more"))
        menu = QMenu(more)
        menu.addAction(self.t("meet_rename"), self._meet_rename)
        menu.addAction(self.t("meet_copy"), self._meet_copy)
        menu.addAction(self.t("meet_export"), self._meet_export)
        menu.addSeparator()
        self.meet_redo = menu.addAction(self.t("meet_reprocess"), self._meet_reprocess)
        self.meet_del = menu.addAction(self.t("meet_delete"), self._meet_delete)
        menu.aboutToShow.connect(self._meet_menu)
        more.setMenu(menu)
        top.addWidget(more)
        top.addStretch()
        self.meet_top.addLayout(top)
        lay.addLayout(self.meet_top)

        info = QHBoxLayout()
        self.meet_info = _label("", "Muted")
        self.meet_info.setWordWrap(True)
        info.addWidget(self.meet_info, 1)
        self.meet_fix = _button(self.t("meet_continue"), True, self._meet_continue)
        info.addWidget(self.meet_fix)
        self.meet_stop_play = _button("■ " + self.t("meet_stop_play"), slot=self._stop_playing)
        self.meet_stop_play.hide()
        info.addWidget(self.meet_stop_play)
        lay.addLayout(info)

        self.meet_stack = QStackedWidget()
        detail = QTextBrowser()
        detail.setOpenLinks(False)
        detail.anchorClicked.connect(lambda url: self._follow(url.toString()))
        self.meet_detail = detail
        self._meet_shown = None  # what the panel shows now, to leave the scroll position alone when nothing changed
        self.meet_stack.addWidget(detail)
        self.meet_stack.addWidget(self._chat_panel())
        self.meet_stack.setMinimumHeight(380)
        lay.addWidget(self.meet_stack, 1)
        table.itemSelectionChanged.connect(lambda: self._meet_show(self._meet_view))
        self.refresh_meetings_list()
        self.refresh_meeting()

    # ---- meeting Q&A as a chat ----
    def _chat_panel(self):
        panel = QWidget()
        v = QVBoxLayout(panel)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        self.chat_scroll = QScrollArea()
        self.chat_scroll.setWidgetResizable(True)
        self.chat_scroll.setFrameShape(QFrame.NoFrame)
        self.chat_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        inner.setObjectName("Inner")
        self.chat_lay = QVBoxLayout(inner)
        self.chat_lay.setContentsMargins(0, 0, 6, 0)
        self.chat_lay.setSpacing(10)
        self.chat_lay.addWidget(_label(self.t("meet_ask_title") + " · " + self.t("meet_ask_ph"), "Muted", wrap=True))
        self.chat_lay.addStretch()
        self.chat_scroll.setWidget(inner)
        v.addWidget(self.chat_scroll, 1)
        row = QHBoxLayout()
        self.meet_scope = QComboBox()
        self.meet_scope.addItems([self.t("meet_scope_this"), self.t("meet_scope_all")])
        self.meet_q = QLineEdit()
        self.meet_q.setPlaceholderText(self.t("meet_ask_ph"))
        self.meet_ask_btn = _button(self.t("meet_ask"), True, self._meet_ask)
        self.meet_q.returnPressed.connect(self._meet_ask)
        row.addWidget(self.meet_scope)
        row.addWidget(self.meet_q, 1)
        row.addWidget(self.meet_ask_btn)
        v.addLayout(row)
        return panel

    def _bubble(self, text, mine=False, markdown=False, copy=False):
        """Adds one chat bubble (question right, answer left) and returns its row widget."""
        frame = QFrame()
        frame.setObjectName("BubbleMe" if mine else "BubbleAi")
        fl = QVBoxLayout(frame)
        fl.setContentsMargins(14, 10, 14, 10)
        lb = QLabel(text)
        lb.setWordWrap(True)
        lb.setTextFormat(Qt.MarkdownText if markdown else Qt.PlainText)
        lb.setTextInteractionFlags(Qt.TextBrowserInteraction)
        lb.linkActivated.connect(self._follow)
        fl.addWidget(lb)
        if copy:
            plain = re.sub(r"\[([^\]]+)\]\(m:[^)]*\)", r"\1", text)
            fl.addWidget(_button(self.t("copy"), slot=lambda: self.app.copy_text(plain)), 0, Qt.AlignRight)
        row = QWidget()
        rl = QHBoxLayout(row)
        rl.setContentsMargins(0, 0, 0, 0)
        if mine:
            rl.addStretch(1)
        rl.addWidget(frame, 5)
        if not mine:
            rl.addStretch(1)
        self.chat_lay.insertWidget(self.chat_lay.count() - 1, row)
        QTimer.singleShot(30, lambda: self.chat_scroll.verticalScrollBar().setValue(
            self.chat_scroll.verticalScrollBar().maximum()))
        return row

    def _meet_current(self):
        i = _sel(self.meet_table)
        return self._meet_rows[i] if i is not None and i < len(self._meet_rows) else None

    def _people_changed(self, text):
        self._meet_people = text
        if self.app.meet:  # typed after the meeting started: still used from the next stretch on
            self.app.meet.m["people"][:] = self.meeting_people()

    def meeting_people(self) -> list[str]:
        return [p.strip() for p in self._meet_people.split(",") if p.strip()]

    def _meet_show(self, view, at=None):
        """Notes, transcript (scrolled to the turn at `at` seconds) or questions for the selected meeting."""
        self._meet_view = view
        self._meet_btns[view].setChecked(True)
        self.meet_stack.setCurrentIndex(1 if view == "ask" else 0)
        m, ui = self._meet_current(), self.app.settings["ui_lang"]
        self.meet_name_btn.setVisible(bool(m and m.get("turns")))
        self._meet_state(m, view)
        if view == "ask":
            return
        shown = m and (m["id"], view, ui, m["summary"], str(m.get("names")), len(m.get("turns", ())), str(meetings.gaps(m)))
        if shown == self._meet_shown and at is None:
            return
        self._meet_shown = shown
        if not m:
            self.meet_detail.clear()
        elif view == "notes":
            _render_notes(self.meet_detail, meetings.link_times(meetings.clean_summary(m["summary"]))
                          if m.get("turns") else meetings.clean_summary(m["summary"]))
        elif "turns" in m:
            page, marked = _transcript_html(m, ui, at)
            self.meet_detail.setHtml(page)
            if marked is not None:
                self.meet_detail.scrollToAnchor(f"t{int(marked)}")
        else:
            self.meet_detail.setPlainText(m["transcript"])

    def _meet_state(self, m, view):
        """The line above the text: what is still missing and whether it can be continued, or what was spoken."""
        text, fix = "", False
        if m:
            job, sound = self.app.jobs.get(m["id"]), MeetingAudio(self.app.meetings.folder(m["id"]))
            missing = [f"{transcriber.clock(s)}-{transcriber.clock(e)}" for s, e, kind in meetings.gaps(m)
                       if kind in ("failed", "waiting")]
            if job:
                text = self.t("meet_state_recording") if job.state == "recording" \
                    else self.t("meet_state_working", pct=int(job.progress() * 100))
            elif m.get("status") == "incomplete" and missing and not sound.exists:
                text = self.t("meet_state_missing", what=", ".join(missing)) + " " + self.t("meet_state_no_audio")
            elif m.get("status") == "incomplete":
                text, fix = self.t("meet_state_missing", what=", ".join(missing)) if missing \
                    else self.t("meet_state_no_notes"), True
                if m.get("error"):
                    text += " " + i18n.error_text(self.app.settings["ui_lang"], UcapError(*m["error"]))
            elif view == "notes" and not m["summary"]:
                text = self.t("meet_too_short")
            elif view == "transcript" and m.get("turns"):
                text = " · ".join(filter(None, (
                    self.t("meet_langs", langs=meetings.language_shares(m, self.app.settings["ui_lang"])),
                    self.t("meet_models", models=", ".join(m["models"])) if m["models"] else "",
                    self.t("meet_click_time") if sound.exists else "")))
        self.meet_info.setText(text)
        self.meet_info.setVisible(bool(text))
        self.meet_fix.setVisible(fix)

    def _meet_continue(self):
        m = self._meet_current()
        if m:
            self.app.meeting_continue(m)

    def _meet_menu(self):
        m = self._meet_current()
        free = m is not None and m["id"] not in self.app.jobs
        self.meet_del.setEnabled(free)
        self.meet_redo.setEnabled(free and "turns" in m and MeetingAudio(self.app.meetings.folder(m["id"])).exists)

    def _meet_reprocess(self):
        m = self._meet_current()
        if m and QMessageBox.question(self, "Ucap", self.t("confirm_reprocess")) == QMessageBox.Yes:
            self.app.meeting_continue(m, from_scratch=True)

    def _meet_name(self, who=None):
        from .dialogs import name_speakers
        m = self._meet_current()
        if m and m.get("turns") and name_speakers(self, m, who):
            self._meet_show(self._meet_view)

    def _follow(self, link):
        """t:<seconds> = that moment of this meeting, m:<id>:<seconds> = of another one, s:<speaker id> = name them."""
        kind, _, rest = link.partition(":")
        if kind == "s":
            self._meet_name(rest)
        elif kind == "m":
            mid, _, at = rest.partition(":")
            self.meet_filter.clear()
            self.refresh_meetings_list(select=mid)
            self._meet_show("transcript" if at else "notes", int(at) if at else None)
        elif kind == "t" and self._meet_view == "notes":
            self._meet_show("transcript", int(rest))
        elif kind == "t":
            m = self._meet_current()
            sound = MeetingAudio(self.app.meetings.folder(m["id"]))
            if sound.exists and player.play(sound.path, int(rest)):
                self.meet_stop_play.show()

    def _stop_playing(self):
        player.stop()
        self.meet_stop_play.hide()

    def _meet_copy(self):
        m = self._meet_current()
        if m:
            self.app.copy_text(m["summary"])

    def _meet_rename(self):
        m = self._meet_current()
        if not m:
            return
        title, ok = QInputDialog.getText(self, "Ucap", self.t("meet_rename_prompt"),
                                         text=meetings.title_of(m, self.app.settings["ui_lang"]))
        if ok and title.strip():
            self.app.meetings.update(m["id"], title=title.strip())
            self.refresh_meetings_list(select=m["id"])

    def _meet_export(self):
        m = self._meet_current()
        if not m:
            return
        ui = self.app.settings["ui_lang"]
        name = "".join(c for c in meetings.title_of(m, ui) if c not in '\\/:*?"<>|').strip() or "rapat"
        path, _ = QFileDialog.getSaveFileName(self, "Ucap", f"{name}.md", self.t("md_files"))
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(meetings.to_markdown(m, ui))
            QMessageBox.information(self, "Ucap", self.t("exported"))

    def _meet_delete(self):
        m = self._meet_current()
        if m and QMessageBox.question(self, "Ucap", self.t("confirm_delete_meeting")) == QMessageBox.Yes:
            self._stop_playing()  # Windows keeps the file open while it plays
            self.app.meetings.remove(m["id"])
            self.refresh_meetings_list()

    def _meet_ask(self):
        q = self.meet_q.text().strip()
        if not q or not self.meet_ask_btn.isEnabled():
            return
        only = self._meet_current() if self.meet_scope.currentIndex() == 0 else None
        self.meet_q.clear()
        self._bubble(q, mine=True)
        if not self.app.meetings.items:
            self._bubble(self.t("meet_no_notes"))
            return
        if self.meet_scope.currentIndex() == 0 and not only:
            self._bubble(self.t("meet_pick_first"))
            return
        self.meet_ask_btn.setEnabled(False)
        pending = self._bubble(self.t("meet_asking"))
        chat = self._chats.setdefault(only["id"] if only else "all", [])

        def done(answer, err):
            self.meet_ask_btn.setEnabled(True)
            pending.deleteLater()
            if err is not None:
                self._bubble(i18n.error_text(self.app.settings["ui_lang"], err))
            else:
                chat.append((q, answer))
                self._bubble(meetings.link_sources(answer, self.app.meetings.items, only), markdown=True, copy=True)

        self.app.ask_notes(q, done, only=only, history=chat)

    def refresh_meetings_list(self, select=None):
        """Rebuild the list (filtered by the search box); keeps the selected meeting, or selects `select`."""
        try:
            keep = select or (self._meet_current() or {}).get("id")
            self._meet_rows = meetings.search(self.app.meetings.items, self.meet_filter.text())
            ui, table = self.app.settings["ui_lang"], self.meet_table
            table.blockSignals(True)  # one refresh at the end instead of one per row
            _fill(table, [(("● " if m["id"] in self.app.jobs else "⚠ " if m.get("status") == "incomplete" else "")
                           + meetings.title_of(m, ui), m["started"],
                           f"{max(1, int(m['secs'] or m.get('upto', 0)) // 60)} min")
                          for m in self._meet_rows])
            for i, m in enumerate(self._meet_rows):
                if m["id"] == keep:
                    table.selectRow(i)
            table.blockSignals(False)
            self._meet_show(self._meet_view)
        except (RuntimeError, AttributeError):  # window being rebuilt
            pass

    def refresh_meeting(self):
        try:
            rec = self.app.meet
            busy = [s for s in self.app.jobs.values() if s is not rec]
            self.meet_btn.setText(self.t("meet_stop" if rec else "meet_start"))
            text = []
            if rec:
                text.append(self.t("meet_recording", time=transcriber.clock(rec.elapsed())))
                if self.app.settings["meeting_system_audio"] and rec.loop is None:
                    text.append(self.t("meet_mic_only"))
            if busy:
                pct = int(100 * sum(s.progress() for s in busy) / len(busy))
                self.meet_bar.setValue(pct)
                text.append(self.t("meet_working", n=len(busy), pct=pct))
            self.meet_bar.setVisible(bool(busy))
            self.meet_status.setText(" · ".join(text) or self.t("meet_idle"))
            if self.meet_stop_play.isVisible() and not player.playing():
                self._stop_playing()
        except (RuntimeError, AttributeError):
            pass

    # ---- Stats ----
    def _tab_stats(self, lay):
        g = QGridLayout()
        g.setHorizontalSpacing(24)
        g.setVerticalSpacing(14)
        g.setColumnStretch(2, 1)
        self.stat_vals = {}
        for i, (label, key) in enumerate((("stat_today", "words_today"), ("stat_week", "words_week"),
                                          ("stat_total", "words_total"), ("stat_count", "count_total"),
                                          ("stat_wpm", "wpm"), ("stat_streak", "streak"))):
            g.addWidget(_label(self.t(label), "Field"), i, 0)
            v = QLabel("0")
            v.setStyleSheet("font-size:16pt; font-weight:700;")
            g.addWidget(v, i, 1)
            self.stat_vals[key] = v
        lay.addLayout(g)
        chart = _card(self._page_lay, self.t("stat_chart"))
        self.stat_chart = _Bars()
        chart.addWidget(self.stat_chart)
        self.refresh_stats()

    def refresh_stats(self):
        try:
            for key, v in self.app.stats.summary().items():
                self.stat_vals[key].setText(f"{v:.0f}" if key == "wpm" else f"{v:,}".replace(",", "."))
            self.stat_chart.set_data(self.app.stats.last_days())
        except (RuntimeError, AttributeError):
            pass
