import json
import logging
import sys
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
LOG_DIR = ROOT / "logs"
DATA_FILE = DATA_DIR / "games.json"
LOG_FILE = LOG_DIR / "app.log"
DATA_DIR.mkdir(exist_ok=True)
LOG_DIR.mkdir(exist_ok=True)
logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)


class PieceButton(QPushButton):
    """A round, board-game style piece rendered independently of native button chrome."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.piece = ""
        self.side = None
        self.selected = False
        self.hovered = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFlat(True)

    def set_piece(self, piece, side, selected=False):
        self.piece = piece or ""
        self.side = side
        self.selected = selected
        # Keep the semantic text and color in the widget for accessibility and
        # existing regression checks. The custom painter draws the visible disc.
        self.setText(self.piece)
        color = "#d7374a" if side == "红方" else "#2563eb" if side == "黑方" else "#64748b"
        self.setStyleSheet(f"color: {color}; background: transparent; border: none;")
        self.setAccessibleName(self.piece or "空位")
        self.update()

    def enterEvent(self, event):
        self.hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        center = self.rect().center()
        radius = max(16, min(self.width(), self.height()) // 2 - 6)
        if not self.piece:
            painter.setPen(QPen(QColor("#9d633d"), 1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(center, 2, 2)
            return

        shadow_center = center + QPoint(2, 3)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#6b4029"))
        painter.drawEllipse(shadow_center, radius, radius)

        if self.selected:
            painter.setBrush(QColor("#ffe39a"))
            painter.setPen(QPen(QColor("#fff5cb"), 3))
            painter.drawEllipse(center, radius + 2, radius + 2)

        side_color = QColor("#d43f50" if self.side == "红方" else "#2b72d5")
        gradient = QLinearGradient(0, center.y() - radius, 0, center.y() + radius)
        gradient.setColorAt(0, QColor("#fffaf0"))
        gradient.setColorAt(1, QColor("#f0d6a2"))
        painter.setBrush(gradient)
        painter.setPen(QPen(side_color, 2))
        painter.drawEllipse(center, radius, radius)
        painter.setPen(QPen(QColor("#d6a262"), 1))
        painter.drawEllipse(center, radius - 5, radius - 5)

        if self.hovered:
            painter.setPen(QPen(QColor("#ffffff"), 2))
            painter.drawArc(center.x() - radius + 3, center.y() - radius + 3, (radius - 3) * 2, (radius - 3) * 2, 35 * 16, 105 * 16)

        painter.setPen(side_color)
        font = QFont("Microsoft YaHei", max(15, int(radius * 0.72)), QFont.Weight.Bold)
        painter.setFont(font)
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.piece)


class BoardFrame(QFrame):
    """Wooden board surface with grid, palace diagonals and a river label."""

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        wood = QLinearGradient(0, 0, self.width(), self.height())
        wood.setColorAt(0, QColor("#e0b378"))
        wood.setColorAt(0.48, QColor("#d19a61"))
        wood.setColorAt(1, QColor("#bf804b"))
        painter.fillRect(self.rect(), wood)
        # The buttons occupy ten rows by nine columns. Their centers are the
        # intersections of the Xiangqi grid, so the first and last pieces sit
        # directly on the outer grid lines like a physical board.
        left, top, right, bottom = 20, 20, self.width() - 20, self.height() - 20
        cell_w = (right - left) / 9
        cell_h = (bottom - top) / 10
        grid_x = lambda col: left + (col + 0.5) * cell_w
        grid_y = lambda row: top + (row + 0.5) * cell_h
        line_pen = QPen(QColor("#88542f"), 1)
        painter.setPen(line_pen)
        river_top = grid_y(4)
        river_bottom = grid_y(5)
        painter.fillRect(int(left), int(river_top), int(right - left), int(river_bottom - river_top), QColor("#d8a46b"))
        for col in range(9):
            x = grid_x(col)
            painter.drawLine(int(x), int(grid_y(0)), int(x), int(river_top))
            painter.drawLine(int(x), int(river_bottom), int(x), int(grid_y(9)))
        for row in range(10):
            y = grid_y(row)
            painter.drawLine(int(grid_x(0)), int(y), int(grid_x(8)), int(y))
        painter.setPen(QPen(QColor("#89562f"), 1))
        for y0, y1 in ((0, 2), (9, 7)):
            painter.drawLine(int(grid_x(3)), int(grid_y(y0)), int(grid_x(5)), int(grid_y(y1)))
            painter.drawLine(int(grid_x(5)), int(grid_y(y0)), int(grid_x(3)), int(grid_y(y1)))
        painter.setPen(QColor("#87572f"))
        painter.setFont(QFont("Microsoft YaHei", 14, QFont.Weight.Bold))
        river = QRectF(left, river_top, right - left, river_bottom - river_top)
        painter.drawText(river, Qt.AlignmentFlag.AlignCenter, "楚河                 汉界")
        painter.setPen(QPen(QColor("#6e402a"), 8))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(self.rect().adjusted(4, 4, -4, -4), 16, 16)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.load_ui_fonts()
        self.setWindowTitle("AI象棋对弈助手")
        self.resize(1120, 840)
        self.setMinimumSize(980, 760)

        self.current_turn = "红方"
        self.board = self.initial_board()
        self.sides = self.initial_sides()
        self.selected = None
        self.moves = []
        self.game_over = False
        self.winner = None
        self.status_label = QLabel("准备开始一局新的对弈")
        self.turn_label = QLabel("红方回合")
        self.board_buttons = []

        central = QWidget()
        central.setObjectName("central")
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(28, 22, 28, 22)
        root.setSpacing(18)
        root.addWidget(self.build_header())

        content = QHBoxLayout()
        content.setSpacing(22)
        content.addWidget(self.build_board_card(), 3)
        content.addWidget(self.build_side_panel(), 2)
        root.addLayout(content, 1)

        footer = QLabel("本地模式 · 棋局数据保存在你的电脑上")
        footer.setObjectName("footer")
        footer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(footer)
        self.apply_styles()
        self.refresh_board()

    @staticmethod
    def load_ui_fonts():
        font_path = Path(r"C:\Windows\Fonts\msyh.ttc")
        if font_path.exists():
            QFontDatabase.addApplicationFont(str(font_path))

    def build_header(self):
        header = QFrame()
        header.setObjectName("header")
        layout = QHBoxLayout(header)
        layout.setContentsMargins(22, 16, 22, 16)
        title_box = QVBoxLayout()
        title = QLabel("AI象棋对弈助手")
        title.setObjectName("title")
        subtitle = QLabel("陪你对弈、分析与复盘的本地学习工具")
        subtitle.setObjectName("subtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        layout.addLayout(title_box)
        layout.addStretch()
        badge = QLabel("●  本地练习模式")
        badge.setObjectName("badge")
        layout.addWidget(badge, alignment=Qt.AlignmentFlag.AlignVCenter)
        return header

    def build_board_card(self):
        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(22, 20, 22, 22)
        layout.setSpacing(14)
        top = QHBoxLayout()
        heading = QLabel("开始一局对弈")
        heading.setObjectName("section_title")
        hint = QLabel("点击棋子后选择目标位置")
        hint.setObjectName("muted")
        top.addWidget(heading)
        top.addStretch()
        top.addWidget(hint)
        board_badge = QLabel("10 × 9")
        board_badge.setObjectName("board_badge")
        top.addWidget(board_badge)
        layout.addLayout(top)

        legend = QHBoxLayout()
        legend.setSpacing(12)
        red_legend = QLabel("● 红方")
        red_legend.setObjectName("legend_red")
        blue_legend = QLabel("● 蓝方")
        blue_legend.setObjectName("legend_blue")
        legend.addWidget(red_legend)
        legend.addWidget(blue_legend)
        legend.addStretch()
        legend_note = QLabel("每一步自动检查规则")
        legend_note.setObjectName("muted")
        legend.addWidget(legend_note)
        layout.addLayout(legend)

        board_frame = BoardFrame()
        board_frame.setObjectName("board_frame")
        board_layout = QGridLayout(board_frame)
        board_layout.setContentsMargins(12, 12, 12, 12)
        board_layout.setSpacing(0)
        for row in range(10):
            row_buttons = []
            for col in range(9):
                button = PieceButton()
                button.setObjectName("piece_button")
                button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
                button.setMinimumSize(54, 48)
                button.setFont(QFont("Microsoft YaHei", 20, QFont.Weight.Bold))
                button.clicked.connect(lambda checked=False, r=row, c=col: self.cell_clicked(r, c))
                board_layout.addWidget(button, row, col)
                row_buttons.append(button)
            self.board_buttons.append(row_buttons)
        layout.addWidget(board_frame, 1)
        return card

    def build_side_panel(self):
        panel = QVBoxLayout()
        panel.setSpacing(16)

        status_card = QFrame()
        status_card.setObjectName("card")
        status_layout = QVBoxLayout(status_card)
        status_layout.setContentsMargins(22, 20, 22, 20)
        label = QLabel("当前对局")
        label.setObjectName("section_title")
        status_layout.addWidget(label)
        self.turn_label.setObjectName("turn")
        status_layout.addWidget(self.turn_label)
        self.status_label.setObjectName("status")
        self.status_label.setWordWrap(True)
        status_layout.addWidget(self.status_label)
        safety = QLabel("● 规则校验已开启")
        safety.setObjectName("security_badge")
        status_layout.addWidget(safety)
        panel.addWidget(status_card)

        action_card = QFrame()
        action_card.setObjectName("card")
        action_layout = QVBoxLayout(action_card)
        action_layout.setContentsMargins(22, 20, 22, 20)
        action_layout.setSpacing(10)
        action_title = QLabel("快捷操作")
        action_title.setObjectName("section_title")
        action_layout.addWidget(action_title)
        start = QPushButton("＋  开始新对弈")
        start.setObjectName("primary_button")
        start.setFont(QFont("Microsoft YaHei", 12, QFont.Weight.Bold))
        start.setMinimumHeight(44)
        start.clicked.connect(self.start_game)
        action_layout.addWidget(start)
        for text, callback in (
            ("读取最近棋局", self.load_game),
            ("保存当前棋局", self.save_game),
            ("结束并复盘", self.finish_game),
            ("象棋知识问答", self.open_knowledge),
            ("实验5-10能力中心", self.open_experiment_center),
        ):
            button = QPushButton(text)
            button.setObjectName("secondary_button")
            button.setFont(QFont("Microsoft YaHei", 11, QFont.Weight.DemiBold))
            button.setMinimumHeight(38)
            button.clicked.connect(callback)
            action_layout.addWidget(button)
        panel.addWidget(action_card)

        tip_card = QFrame()
        tip_card.setObjectName("tip_card")
        tip_layout = QVBoxLayout(tip_card)
        tip_layout.setContentsMargins(18, 16, 18, 16)
        tip_title = QLabel("今日提示")
        tip_title.setObjectName("tip_title")
        tip_text = QLabel("先从一个简单局面开始，\n每一步都可以在复盘中回看原因。")
        tip_text.setObjectName("tip_text")
        tip_text.setWordWrap(True)
        tip_layout.addWidget(tip_title)
        tip_layout.addWidget(tip_text)
        panel.addWidget(tip_card)
        panel.addStretch()
        wrapper = QWidget()
        wrapper.setLayout(panel)
        return wrapper

    def open_knowledge(self):
        from app.exp8_qa import KnowledgeDialog

        if not hasattr(self, "knowledge_dialog"):
            self.knowledge_dialog = KnowledgeDialog(self)
        self.knowledge_dialog.show()
        self.knowledge_dialog.raise_()

    def open_experiment_center(self):
        from app.experiment_center import ExperimentCenterDialog

        if not hasattr(self, "experiment_center"):
            self.experiment_center = ExperimentCenterDialog(self)
        self.experiment_center.show()
        self.experiment_center.raise_()

    @staticmethod
    def initial_board():
        board = [["" for _ in range(9)] for _ in range(10)]
        board[0] = list("車馬象士將士象馬車")
        board[2][1], board[2][7] = "炮", "炮"
        for col in (0, 2, 4, 6, 8):
            board[3][col] = "卒"
        board[9] = list("車馬相仕帥仕相馬車")
        board[7][1], board[7][7] = "炮", "炮"
        for col in (0, 2, 4, 6, 8):
            board[6][col] = "兵"
        return board

    @staticmethod
    def display_side(side):
        """Return the user-facing color name while keeping stored side data stable."""
        return "蓝方" if side == "黑方" else side

    @staticmethod
    def initial_sides():
        sides = [[None for _ in range(9)] for _ in range(10)]
        for row in (0, 2, 3):
            for col, piece in enumerate(MainWindow.initial_board()[row]):
                if piece:
                    sides[row][col] = "黑方"
        for row in (9, 7, 6):
            for col, piece in enumerate(MainWindow.initial_board()[row]):
                if piece:
                    sides[row][col] = "红方"
        return sides

    @staticmethod
    def infer_sides(board):
        black_only = {"象", "士", "将", "卒"}
        red_only = {"相", "仕", "帥", "兵"}
        sides = [[None for _ in range(9)] for _ in range(10)]
        for row in range(10):
            for col in range(9):
                piece = board[row][col]
                if piece in black_only:
                    sides[row][col] = "黑方"
                elif piece in red_only:
                    sides[row][col] = "红方"
                elif piece:
                    sides[row][col] = "黑方" if row < 5 else "红方"
        return sides

    def start_game(self):
        self.current_turn = "红方"
        self.board = self.initial_board()
        self.sides = self.initial_sides()
        self.selected = None
        self.moves = []
        self.game_over = False
        self.winner = None
        self.turn_label.setText("红方回合")
        self.status_label.setText("新对弈已开始，请选择一个棋子")
        self.refresh_board()
        logging.info("start new game")

    def cell_clicked(self, row, col):
        if self.game_over:
            self.status_label.setText(f"棋局已结束：{self.display_side(self.winner) or '和棋'}，请点击开始新对弈")
            return
        piece = self.board[row][col]
        if self.selected is None:
            if not piece:
                self.status_label.setText("当前状态：请选择一个棋子")
                logging.warning("select empty square row=%s col=%s", row, col)
                return
            if self.sides[row][col] != self.current_turn:
                self.status_label.setText(f"现在是{self.display_side(self.current_turn)}回合，不能移动对方棋子")
                logging.warning("move rejected wrong side turn=%s piece_side=%s", self.current_turn, self.sides[row][col])
                return
            self.selected = (row, col)
            self.status_label.setText(f"已选择“{piece}”，请选择目标位置")
            self.refresh_board()
            return

        source_row, source_col = self.selected
        if (source_row, source_col) == (row, col):
            self.selected = None
            self.status_label.setText("已取消选择")
            self.refresh_board()
            return

        if piece and self.sides[row][col] == self.current_turn:
            self.status_label.setText("目标位置已有棋子，请选择空位置")
            logging.warning("move rejected occupied square row=%s col=%s", row, col)
            return

        moving_piece = self.board[source_row][source_col]
        side = self.sides[source_row][source_col]
        if not self.is_legal_move(moving_piece, side, source_row, source_col, row, col):
            self.status_label.setText(f"{moving_piece}不能这样移动，请检查走法")
            logging.warning("move rejected by piece rule piece=%s side=%s from=%s to=%s", moving_piece, side, [source_row, source_col], [row, col])
            return
        captured_piece = self.board[row][col]
        self.board[row][col] = moving_piece
        self.board[source_row][source_col] = ""
        self.sides[row][col] = side
        self.sides[source_row][source_col] = None
        self.moves.append({
            "piece": moving_piece,
            "from": [source_row, source_col],
            "to": [row, col],
            "time": datetime.now().isoformat(timespec="seconds"),
        })
        self.selected = None
        opponent = "黑方" if side == "红方" else "红方"
        if captured_piece in {"帥", "將"}:
            self.game_over = True
            self.winner = side
            display_side = self.display_side(side)
            self.turn_label.setText(f"{display_side}胜利")
            self.status_label.setText(f"棋局结束：{display_side}吃掉对方将帅，{display_side}胜利")
        else:
            self.current_turn = opponent
            self.turn_label.setText(f"{self.display_side(self.current_turn)}回合")
            if not self.has_legal_moves(opponent):
                self.game_over = True
                if self.is_in_check(opponent):
                    self.winner = side
                    display_side = self.display_side(side)
                    self.turn_label.setText(f"{display_side}胜利")
                    self.status_label.setText(f"将死：{self.display_side(opponent)}无合法走法，{display_side}胜利")
                else:
                    self.winner = "和棋"
                    self.turn_label.setText("和棋")
                    self.status_label.setText("棋局结束：当前一方无合法走法，判为和棋")
            elif self.is_in_check(opponent):
                self.status_label.setText(f"走子成功：{moving_piece} 已移动，{self.display_side(opponent)}被将军")
            else:
                self.status_label.setText(f"走子成功：{moving_piece} 已移动")
        logging.info("move piece=%s from=%s to=%s", moving_piece, [source_row, source_col], [row, col])
        self.refresh_board()

    def is_legal_move(self, piece, side, sr, sc, tr, tc):
        """Check movement rules and reject moves that leave the general in check."""
        if not all(isinstance(value, int) for value in (sr, sc, tr, tc)):
            return False
        if not (0 <= sr < 10 and 0 <= tr < 10 and 0 <= sc < 9 and 0 <= tc < 9):
            return False
        if self.board[sr][sc] != piece or self.sides[sr][sc] != side:
            return False
        if self.board[tr][tc] and self.sides[tr][tc] == side:
            return False
        if not self._is_pseudo_legal_move(piece, side, sr, sc, tr, tc):
            return False
        captured_piece, captured_side = self.board[tr][tc], self.sides[tr][tc]
        self.board[tr][tc], self.sides[tr][tc] = piece, side
        self.board[sr][sc], self.sides[sr][sc] = "", None
        safe = not self.is_in_check(side)
        self.board[sr][sc], self.sides[sr][sc] = piece, side
        self.board[tr][tc], self.sides[tr][tc] = captured_piece, captured_side
        return safe

    def _is_pseudo_legal_move(self, piece, side, sr, sc, tr, tc):
        """Check piece geometry without checking self-check."""
        dr, dc = tr - sr, tc - sc
        row_distance, col_distance = abs(dr), abs(dc)
        target_piece = self.board[tr][tc]
        if target_piece and self.sides[tr][tc] == side:
            return False

        def clear_path():
            row_step = (dr > 0) - (dr < 0)
            col_step = (dc > 0) - (dc < 0)
            row, col = sr + row_step, sc + col_step
            blockers = 0
            while (row, col) != (tr, tc):
                blockers += bool(self.board[row][col])
                row += row_step
                col += col_step
            return blockers

        if piece in {"兵", "卒"}:
            forward = -1 if side == "红方" else 1
            crossed_river = sr <= 4 if side == "红方" else sr >= 5
            return (dc == 0 and dr == forward) or (
                crossed_river and dr == 0 and col_distance == 1
            )
        if piece == "車":
            return (dr == 0 or dc == 0) and clear_path() == 0
        if piece == "馬":
            if (row_distance, col_distance) not in {(1, 2), (2, 1)}:
                return False
            leg = (sr + (1 if dr > 0 else -1), sc) if row_distance == 2 else (sr, sc + (1 if dc > 0 else -1))
            return not self.board[leg[0]][leg[1]]
        if piece == "炮":
            if not (dr == 0 or dc == 0):
                return False
            blockers = clear_path()
            return blockers == (1 if target_piece else 0)
        if piece in {"相", "象"}:
            if row_distance != 2 or col_distance != 2:
                return False
            if side == "红方" and tr < 5 or side == "黑方" and tr > 4:
                return False
            return not self.board[(sr + tr) // 2][(sc + tc) // 2]
        if piece in {"仕", "士"}:
            palace_rows = range(7, 10) if side == "红方" else range(0, 3)
            return row_distance == 1 and col_distance == 1 and tr in palace_rows and 3 <= tc <= 5
        if piece in {"帥", "將"}:
            palace_rows = range(7, 10) if side == "红方" else range(0, 3)
            if tr in palace_rows and 3 <= tc <= 5 and row_distance + col_distance == 1:
                return True
            if dc == 0 and target_piece in {"帥", "將"}:
                return clear_path() == 0
            return False
        return False

    def is_in_check(self, side):
        """Return whether the side's general is missing or currently attacked."""
        general = "帥" if side == "红方" else "將"
        general_position = None
        for row in range(10):
            for col in range(9):
                if self.board[row][col] == general and self.sides[row][col] == side:
                    general_position = (row, col)
                    break
            if general_position:
                break
        if general_position is None:
            return True
        opponent = "黑方" if side == "红方" else "红方"
        target_row, target_col = general_position
        for row in range(10):
            for col in range(9):
                if self.sides[row][col] != opponent:
                    continue
                if self._is_pseudo_legal_move(
                    self.board[row][col], opponent, row, col, target_row, target_col
                ):
                    return True
        return False

    def has_legal_moves(self, side):
        """Return whether a side has a move that keeps its own general safe."""
        for sr in range(10):
            for sc in range(9):
                if self.sides[sr][sc] != side:
                    continue
                piece = self.board[sr][sc]
                for tr in range(10):
                    for tc in range(9):
                        if self.is_legal_move(piece, side, sr, sc, tr, tc):
                            return True
        return False

    def refresh_board(self):
        for row in range(10):
            for col in range(9):
                button = self.board_buttons[row][col]
                piece = self.board[row][col]
                side = self.sides[row][col]
                button.set_piece(piece, side, (row, col) == self.selected)

    def save_game(self):
        try:
            DATA_DIR.mkdir(exist_ok=True)
            game_data = {
                "saved_at": datetime.now().isoformat(timespec="seconds"),
                "current_turn": self.current_turn,
                "moves": self.moves,
                "board": self.board,
                "sides": self.sides,
                "game_over": self.game_over,
                "winner": self.winner,
            }
            DATA_FILE.write_text(json.dumps(game_data, ensure_ascii=False, indent=2), encoding="utf-8")
            self.status_label.setText("棋局保存成功：data/games.json")
            logging.info("save game successfully moves=%s", len(self.moves))
        except OSError as exc:
            self.status_label.setText(f"保存失败：{exc}")
            logging.exception("save game failed")

    def load_game(self):
        if not DATA_FILE.exists():
            self.status_label.setText("暂无历史对局，请先开始并保存一局")
            logging.warning("load requested but data file does not exist")
            return
        try:
            game_data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
            board = game_data["board"]
            if (
                not isinstance(board, list)
                or len(board) != 10
                or any(not isinstance(row, list) or len(row) != 9 for row in board)
                or any(not isinstance(piece, str) for row in board for piece in row)
            ):
                raise ValueError("棋盘数据尺寸不正确")
            sides = game_data.get("sides") or self.infer_sides(board)
            if (
                not isinstance(sides, list)
                or len(sides) != 10
                or any(not isinstance(row, list) or len(row) != 9 for row in sides)
                or any(side not in {None, "红方", "黑方"} for row in sides for side in row)
            ):
                raise ValueError("棋子所属方数据格式不正确")
            moves = game_data.get("moves", [])
            if not isinstance(moves, list):
                raise ValueError("棋步记录格式不正确")
            self.board = board
            self.sides = sides
            self.moves = moves
            self.current_turn = game_data.get("current_turn", "红方")
            self.game_over = bool(game_data.get("game_over", False))
            self.winner = game_data.get("winner")
            self.selected = None
            self.turn_label.setText(
                f"{self.display_side(self.winner)}胜利" if self.game_over and self.winner not in {None, "和棋"}
                else "和棋" if self.game_over else f"{self.display_side(self.current_turn)}回合"
            )
            self.status_label.setText(
                f"棋局读取成功：共 {len(self.moves)} 步，结果为{self.display_side(self.winner)}"
                if self.game_over else f"棋局读取成功：共 {len(self.moves)} 步"
            )
            logging.info("load game successfully moves=%s", len(self.moves))
            self.refresh_board()
        except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            self.status_label.setText(f"读取失败：{exc}")
            logging.exception("load game failed")

    def finish_game(self):
        if self.game_over:
            self.status_label.setText(
                f"复盘已生成：{self.display_side(self.winner) or '和棋'}，本局共 {len(self.moves)} 步，可开始新对弈"
            )
        else:
            self.status_label.setText(
                f"复盘已生成：本局共 {len(self.moves)} 步，棋局尚未结束，可继续练习"
            )
        logging.info("finish game moves=%s", len(self.moves))

    @staticmethod
    def apply_styles():
        QApplication.instance().setStyleSheet("""
            QWidget#central { background: #0d1726; }
            QFrame#header, QFrame#card { background: #15263c; border: 1px solid #243d59; border-radius: 18px; }
            QFrame#header { background: #10243a; border: 1px solid #2c4c70; }
            QLabel#title { color: #f7fbff; font-size: 28px; font-weight: 800; }
            QLabel#subtitle { color: #9db6d0; font-size: 13px; margin-top: 4px; }
            QLabel#badge { color: #c8f7e1; background: #174936; border: 1px solid #2d7c5e; border-radius: 12px; padding: 8px 12px; font-size: 12px; font-weight: 700; }
            QLabel#section_title { color: #f1f7ff; font-size: 18px; font-weight: 700; }
            QLabel#muted, QLabel#footer { color: #8fa7be; font-size: 12px; }
            QLabel#board_badge { color: #f7d89a; background: #4a321d; border: 1px solid #805b2f; border-radius: 9px; padding: 4px 8px; font-size: 11px; font-weight: 700; }
            QLabel#legend_red { color: #ff7180; font-size: 12px; font-weight: 700; }
            QLabel#legend_blue { color: #6fa8ff; font-size: 12px; font-weight: 700; }
            QLabel#turn { color: #f7fbff; background: #244e7e; border: 1px solid #3b77b8; border-radius: 12px; padding: 11px; font-size: 17px; font-weight: 800; }
            QLabel#status { color: #b8cce0; background: #102238; border: 1px solid #243e5c; border-radius: 11px; padding: 12px; font-size: 13px; }
            QLabel#security_badge { color: #a8f1ca; background: #163c32; border: 1px solid #287059; border-radius: 9px; padding: 7px 9px; font-size: 12px; font-weight: 700; }
            QFrame#board_frame { background: #c28751; border: 8px solid #6e402a; border-radius: 18px; }
            QPushButton#piece_button { color: #2563eb; background: transparent; border: 1px solid #b77945; border-radius: 28px; padding: 0px; }
            QPushButton#piece_button:hover { background: #f8e5ba; border-color: #ffe3a3; }
            QPushButton#primary_button { color: white; background: #dd5a4e; border: 1px solid #ff8b7e; border-radius: 11px; padding: 13px; font-size: 14px; font-weight: 800; }
            QPushButton#primary_button:hover { background: #f06b5d; }
            QPushButton#secondary_button { color: #d3e4f5; background: #1b344f; border: 1px solid #33587d; border-radius: 10px; padding: 10px; font-size: 13px; }
            QPushButton#secondary_button:hover { color: white; background: #274b70; border-color: #4e83b4; }
            QFrame#tip_card { background: #282c3c; border: 1px solid #635b55; border-radius: 14px; }
            QLabel#tip_title { color: #ffd48e; font-size: 14px; font-weight: 700; }
            QLabel#tip_text { color: #d7c7ac; font-size: 13px; }
        """)


def main():
    app = QApplication(sys.argv)
    window = MainWindow()
    window.start_game()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
