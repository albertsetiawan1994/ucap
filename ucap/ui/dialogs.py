"""Dialogs opened from the settings window: naming the speakers of a meeting, and the accuracy test."""
from __future__ import annotations

import threading

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
                               QPlainTextEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget)

from .. import accuracy, meetings, player, speakers, transcriber
from ..meeting_audio import MeetingAudio
from .settings_window import _button, _fill, _label, _table


def _dialog(win, title: str, width: int, height: int) -> tuple[QDialog, QVBoxLayout]:
    d = QDialog(win)
    d.setObjectName("Content")
    d.setWindowTitle(title)
    d.resize(width, height)
    lay = QVBoxLayout(d)
    lay.setContentsMargins(20, 18, 20, 16)
    lay.setSpacing(12)
    d.finished.connect(lambda _: player.stop())
    return d, lay


def name_speakers(win, m: dict, focus: str | None = None) -> bool:
    """Lets the user listen to every voice of a meeting and name it. True when something was saved."""
    app, ui = win.app, win.app.settings["ui_lang"]
    sound = MeetingAudio(app.meetings.folder(m["id"]))
    d, lay = _dialog(win, win.t("spk_title"), 640, 560)
    lay.addWidget(_label(win.t("spk_help"), "Muted", wrap=True))

    inner = QWidget()
    inner.setObjectName("Inner")
    rows = QVBoxLayout(inner)
    rows.setSpacing(10)
    known = list(dict.fromkeys([*m["people"], *app.voices.names(), *filter(None, [app.settings["my_name"]])]))
    fields: dict[str, QComboBox] = {}
    for who, secs in speakers.talk_time(m["turns"]).most_common():
        frame = QFrame()
        frame.setObjectName("KeyRow")
        g = QGridLayout(frame)
        g.setContentsMargins(12, 10, 12, 10)
        g.setColumnStretch(1, 1)
        moment = speakers.best_moment(m["turns"], who)
        play = _button("▶ " + win.t("spk_play"), slot=lambda _=False, x=moment: x and player.play(sound.path, *x))
        play.setEnabled(bool(moment) and sound.exists)
        g.addWidget(play, 0, 0)
        box = QComboBox()
        box.setEditable(True)
        box.addItems(known)
        box.setCurrentText(m["names"].get(who, ""))
        box.lineEdit().setPlaceholderText(f"{meetings.speaker_name(m, who, ui)}: {win.t('spk_name_ph').lower()}")
        g.addWidget(box, 0, 1)
        fields[who] = box
        note = win.t("spk_talked", time=transcriber.clock(secs))
        if who in m["guessed"]:
            note += " · " + win.t("spk_guess")
        g.addWidget(_label(note, "Muted"), 0, 2)
        said = max((t for t in m["turns"] if t[2] == who), key=lambda t: t[1] - t[0])[4]
        quote = QLabel("“" + (said if len(said) <= 110 else said[:109] + "…") + "”")
        quote.setWordWrap(True)
        g.addWidget(quote, 1, 0, 1, 3)
        rows.addWidget(frame)
    rows.addStretch()
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setWidget(inner)
    lay.addWidget(scroll, 1)

    remember = QCheckBox(win.t("spk_remember"))
    remember.setChecked(bool(app.settings["remember_voices"]) and sound.exists)
    remember.setEnabled(sound.exists)
    lay.addWidget(remember)
    lay.addWidget(_label(win.t("spk_remember_note"), "Muted", wrap=True))

    bottom = QHBoxLayout()
    forget = QPushButton()

    def show_forget():
        forget.setText(win.t("spk_forget", n=len(app.voices.names())))
        forget.setVisible(bool(app.voices.names()))

    def forget_all():
        for name in app.voices.names():
            app.voices.forget(name)
        show_forget()

    forget.clicked.connect(forget_all)
    show_forget()
    bottom.addWidget(forget)
    bottom.addStretch()
    bottom.addWidget(_button(win.t("cancel"), slot=d.reject))
    bottom.addWidget(_button(win.t("save"), True, d.accept))
    lay.addLayout(bottom)
    if focus in fields:
        fields[focus].setFocus()
        fields[focus].lineEdit().selectAll()
    if d.exec() != QDialog.Accepted:
        return False

    names = {who: box.currentText().strip() for who, box in fields.items()}
    with app.meetings.lock:
        meetings.rename_speakers(m, names)
        app.meetings.save()
    if names.get(speakers.ME) and not app.settings["my_name"]:  # otherwise it corrects this meeting only
        app.settings["my_name"] = names[speakers.ME]
        win.meet_me.setText(names[speakers.ME])
    app.settings["remember_voices"] = remember.isChecked()
    app.settings.save()
    if remember.isChecked():
        # two ids with one name are the same person: talk_time puts the longest speaker first, so go backwards
        for who, _ in reversed(speakers.talk_time(m["turns"]).most_common()):
            moment = speakers.best_moment(m["turns"], who)
            if names.get(who) and moment:
                app.voices.remember(names[who], sound.clip(*moment), sound.mime)
    return True


class AccuracyDialog:
    """Correct own recordings one by one: Ucap learns from them, and they show which model gets the fewest words
    wrong. Opens at the recording behind `entry` (a history entry), so that a correction can also be changed."""

    def __init__(self, win, entry: dict | None = None):
        self.win, self.app, self.t = win, win.app, win.t
        self.data = accuracy.Corrections()
        self.skipped: set[str] = set()
        self.file, self.heard, self.best, self.closed = None, "", "", False
        self.d, lay = _dialog(win, self.t("acc_title"), 660, 560)
        self.d.finished.connect(lambda _: setattr(self, "closed", True))
        lay.addWidget(_label(self.t("acc_help", need=accuracy.NEEDED), "Muted", wrap=True))
        self.count = _label("", "Field")
        lay.addWidget(self.count)
        self.text = QPlainTextEdit()
        lay.addWidget(self.text, 1)
        row = QHBoxLayout()
        self.play = _button("▶ " + self.t("spk_play"), slot=lambda: self.file and player.play(self.file))
        self.keep = _button(self.t("acc_save"), True, self._save)
        self.skip = _button(self.t("acc_skip"), slot=self._skip)
        for b in (self.play, self.keep, self.skip):
            row.addWidget(b)
        row.addStretch()
        self.run = _button(self.t("acc_compare"), slot=self._compare)
        row.addWidget(self.run)
        lay.addLayout(row)
        self.table = _table([self.t("acc_col_model"), self.t("acc_col_wrong"), self.t("acc_col_secs")])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.setFixedHeight(160)
        self.table.hide()
        lay.addWidget(self.table)
        self.result = _label("", wrap=True)
        lay.addWidget(self.result)
        self.use = _button("", True, self._use)
        self.use.hide()
        lay.addWidget(self.use, 0, Qt.AlignLeft)
        self._next(self.data.recording_of(entry) if entry else None)

    def exec(self) -> None:
        self.d.exec()

    def _next(self, file=None) -> None:
        player.stop()
        left = [f for f in self.data.files() if not self.data.text(f) and f.name not in self.skipped]
        done = len(self.data.corrected())
        self.file = file or (left[0] if left else None)
        self.heard = self.data.heard_then(self.file, self.app.history.items) if self.file else ""
        self.text.setPlainText(self.file and self.data.text(self.file) or self.heard)
        self.text.setPlaceholderText("" if self.file else self.t("acc_all_done" if self.data.files() else "acc_none"))
        self.count.setText(self.t("acc_count", done=done, left=len(left)))
        for w in (self.play, self.keep, self.skip, self.text):
            w.setEnabled(self.file is not None)
        self.run.setEnabled(done >= accuracy.NEEDED and self.app.has_key())

    def _save(self) -> None:
        if self.text.toPlainText().strip() or self.data.text(self.file):
            self.data.save(self.file, self.text.toPlainText(), self.heard)
            self._next()

    def _skip(self) -> None:
        self.skipped.add(self.file.name)
        self._next()

    def _compare(self) -> None:
        s = self.app.settings
        available = list(s["model_list"])
        models = accuracy.candidates(s["model"], available)
        language, dictionary = s["language"], list(s["dictionary"])
        self.run.setEnabled(False)

        def on_gui(fn, *args):
            def call():
                try:
                    fn(*args)
                except RuntimeError:
                    pass  # the dialog was closed meanwhile
            self.app.post(("call", call))

        def work():
            rows = accuracy.compare(self.app.pool, models, self.data, language, dictionary, available,
                                    lambda done, total: on_gui(self.result.setText, self.t(
                                        "acc_running", done=done, total=total)), lambda: self.closed)
            if rows:
                on_gui(self._show, rows)
        threading.Thread(target=work, daemon=True).start()

    def _show(self, rows: list[dict]) -> None:
        self.run.setEnabled(True)
        name = lambda r: self.t("acc_twice", model=r["model"]) if r["twice"] else r["model"]  # noqa: E731
        _fill(self.table, [(name(r), self.t("acc_failed") if r["wrong"] is None else f"{r['wrong']:.0%}",
                            self.t("acc_secs", secs=f"{r['secs']:.1f}") if r["secs"] else "-") for r in rows])
        self.table.show()
        if rows[0]["wrong"] is None:
            self.result.setText(self.t("err_busy"))
            return
        self.best = rows[0]["model"]
        self.result.setText(self.t("acc_best", model=name(rows[0]), wrong=f"{rows[0]['wrong']:.0%}"))
        self.use.setText(self.t("acc_use", model=self.best))
        self.use.setVisible(self.best != self.app.settings["model"])

    def _use(self) -> None:
        self.win._changed("model", self.best)
        self.win.fill_models()
        self.use.hide()
