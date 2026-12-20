"""Capture the real Qt knowledge dialog after running the selected cases."""

import argparse
import os
import sys
from pathlib import Path
from time import monotonic, sleep

from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication, QPushButton
from shiboken6 import delete

from exp9_eval import CONFIG, ROOT, question_text, read_json


def run_case(dialog, case, app):
    dialog.question.setText(question_text(case))
    dialog.submit.click()
    deadline = monotonic() + 5
    while dialog.jobs and monotonic() < deadline:
        app.processEvents()
        sleep(0.005)
    if dialog.jobs or dialog.active is not None:
        raise TimeoutError(f"Qt result pending: {case['id']}")
    app.processEvents()
    return dialog.answer.toPlainText(), dialog.sources.text()


def save(widget, folder, name):
    if not widget.grab().save(str(folder / name)):
        raise OSError(f"Could not save screenshot: {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=ROOT)
    parser.add_argument("--version", choices=("baseline", "round2"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sys.path.insert(0, str(args.project.resolve()))
    from app.main import MainWindow

    args.output.mkdir(parents=True, exist_ok=True)
    cases = {case["id"]: case for case in read_json(CONFIG.with_name("cases.json"))}
    app = QApplication([])
    windows_font = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/simhei.ttf"
    font_id = QFontDatabase.addApplicationFont(str(windows_font))
    families = QFontDatabase.applicationFontFamilies(font_id)
    if families:
        app.setFont(QFont(families[0], 11))
    main_window = MainWindow()
    main_window.show()
    app.processEvents()
    if args.version == "round2":
        save(main_window, args.output, "fig01-entry.png")

    entry = next(button for button in main_window.findChildren(QPushButton) if button.text() == "象棋知识问答")
    entry.click()
    dialog = main_window.knowledge_dialog
    dialog.resize(800, 300)
    assert dialog.mode.currentData() == "offline"
    answer, sources = run_case(dialog, cases["R17"], app)
    if args.version == "baseline":
        assert "data/games.json" in answer and "K-003" in sources and dialog.save.isEnabled()
        save(dialog, args.output, "fig02-baseline-r17.png")
    else:
        assert "资料不足" in answer and not sources and not dialog.save.isEnabled()
        save(dialog, args.output, "fig03-final-r17.png")
        dialog.resize(800, 360)
        answer, sources = run_case(dialog, cases["R20"], app)
        assert "左右横向移动一格" in answer and "data/games.json" in answer
        assert "K-002、K-003" in sources and dialog.save.isEnabled()
        save(dialog, args.output, "fig04-final-r20.png")
        dialog.resize(800, 260)
        answer, sources = run_case(dialog, cases["R22"], app)
        assert "资料不足" in answer and not sources and not dialog.save.isEnabled()
        save(dialog, args.output, "fig05-final-r22.png")
    dialog.close()
    main_window.close()
    delete(main_window)
    app.processEvents()


if __name__ == "__main__":
    main()
