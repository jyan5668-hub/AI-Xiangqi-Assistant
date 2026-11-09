"""本机实验窗口：密钥仅保存在内存，运行后清空；证据仅捕获结果区域。"""
import json
import threading
from PySide6.QtCore import QThread, Signal, QTimer
from PySide6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QLabel, QLineEdit,
    QPushButton, QPlainTextEdit, QMessageBox)
from app.exp6_agent import CloudModel, Harness, Limits, EVIDENCE
from app.exp6_tools import Fault

class Worker(QThread):
    progress = Signal(str)
    question = Signal(str, object)
    completed = Signal(object)
    def __init__(self, key):
        super().__init__()
        self.key = key
    def confirm(self, description):
        response = {'event': threading.Event(), 'answer': False}
        self.question.emit(description, response)
        if not response['event'].wait(59):
            raise Fault('CONFIRM_TIMEOUT', '用户未在确认时限内作答，未执行写入')
        return response['answer']
    def run(self):
        results = []
        model = CloudModel(self.key)
        for label, export in [('正常统计', False), ('导出确认测试（请同意）', True), ('导出确认测试（请拒绝）', True)]:
            self.progress.emit('正在执行：' + label)
            result = Harness(model, confirm=self.confirm,
                limits=Limits(confirmation_timeout=60, total_timeout=180)).run(export=export)
            results.append({'case': label, **result})
            self.progress.emit(json.dumps({k:v for k,v in results[-1].items()
                if k not in ('events','context')}, ensure_ascii=False, indent=2))
            if result['status'] not in ('SUCCESS', 'USER_DENIED'):
                break
        self.key = ''
        model.key = ''
        self.completed.emit(results)

class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('实验六 - DeepSeek Agent 实机验证')
        self.resize(920, 760)
        self.setStyleSheet('QWidget{font-family:Microsoft YaHei;font-size:14px;background:#f5f7fb;color:#182235;} QLineEdit,QPlainTextEdit{background:white;border:1px solid #cbd5e1;padding:9px;} QPushButton{background:#245fd2;color:white;padding:10px;border-radius:5px;}')
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel('实验六 · 工具调用、Agent 与 Harness'))
        layout.addWidget(QLabel('接口：https://api.deepseek.com/v1    模型：deepseek-flash\n仅发送人工构造的4条样例。密钥不保存、不写入日志。'))
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText('在这里粘贴 DeepSeek API Key')
        layout.addWidget(self.key)
        self.start = QPushButton('开始真实模型验证（3组任务）')
        self.start.clicked.connect(self.run)
        layout.addWidget(self.start)
        self.result = QPlainTextEdit()
        self.result.setReadOnly(True)
        self.result.setPlainText('准备就绪。\n第1组：自动统计。\n第2组：弹出导出确认时，请点击 Yes。\n第3组：弹出导出确认时，请点击 No。\n每次导出前都展示目标文件及完整统计。')
        layout.addWidget(self.result)
    def run(self):
        key = self.key.text().strip()
        if not key:
            QMessageBox.warning(self, '需要密钥', '请在本机输入密钥。')
            return
        self.key.clear()
        self.key.setEnabled(False)
        self.start.setEnabled(False)
        self.result.clear()
        self.worker = Worker(key)
        self.worker.progress.connect(self.result.appendPlainText)
        self.worker.question.connect(self.confirm)
        self.worker.completed.connect(self.done)
        self.worker.start()
    def confirm(self, description, response):
        box = QMessageBox(QMessageBox.Icon.Question, '导出操作：同意或拒绝', description,
                          QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, self)
        box.setDefaultButton(QMessageBox.StandardButton.No)
        timer = QTimer(box)
        timer.setSingleShot(True)
        timer.timeout.connect(box.reject)
        timer.start(55000)
        answer = box.exec()
        response['answer'] = answer == QMessageBox.StandardButton.Yes
        response['event'].set()
    def done(self, results):
        EVIDENCE.mkdir(parents=True, exist_ok=True)
        (EVIDENCE / 'cloud-suite.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
        self.result.appendPlainText('\n运行完成。日志已写入 docs/evidence/exp6/cloud-suite.json')
        self.key.setEnabled(True)
        self.start.setEnabled(True)
        QTimer.singleShot(300, lambda: self.result.grab().save(str(EVIDENCE / 'fig01-cloud-window.png')))

def main():
    app = QApplication([])
    window = Window()
    window.show()
    app.exec()

if __name__ == '__main__':
    main()
