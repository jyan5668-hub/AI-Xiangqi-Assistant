"""Regression tests for the final red/blue UI and end-of-game rules."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from app import main


@pytest.fixture(scope="module")
def qt_app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(qt_app):
    instance = main.MainWindow()
    instance.start_game()
    yield instance
    instance.close()
    instance.deleteLater()
    qt_app.processEvents()


def test_initial_position_uses_red_and_blue_piece_colors(window):
    assert "#2563eb" in window.board_buttons[0][0].styleSheet()
    assert "#d7374a" in window.board_buttons[9][0].styleSheet()


def test_move_cannot_expose_general_to_flying_general(window):
    window.board = [["" for _ in range(9)] for _ in range(10)]
    window.sides = [[None for _ in range(9)] for _ in range(10)]
    window.board[9][4], window.sides[9][4] = "帥", "红方"
    window.board[0][4], window.sides[0][4] = "將", "黑方"
    window.board[5][4], window.sides[5][4] = "車", "红方"
    assert not window.is_legal_move("車", "红方", 5, 4, 5, 3)


def test_capturing_general_ends_game(window):
    window.board = [["" for _ in range(9)] for _ in range(10)]
    window.sides = [[None for _ in range(9)] for _ in range(10)]
    window.board[9][4], window.sides[9][4] = "帥", "红方"
    window.board[0][4], window.sides[0][4] = "將", "黑方"
    window.board[1][4], window.sides[1][4] = "車", "红方"
    window.current_turn = "红方"
    window.selected = (1, 4)
    window.cell_clicked(0, 4)
    assert window.game_over is True
    assert window.winner == "红方"
    assert "棋局结束" in window.status_label.text()
