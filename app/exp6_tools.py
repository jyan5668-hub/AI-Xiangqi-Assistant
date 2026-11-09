"""实验六工具：显式允许列表、参数校验、固定数据范围与可终止进程。"""
from __future__ import annotations
import json
import multiprocessing as mp
from pathlib import Path
import time

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data' / 'exp6'
SCHEMAS = {
    'read_games': {
        'description': '读取固定样例，不接受文件路径，不修改数据',
        'type': 'object',
        'properties': {'sample': {'type': 'string', 'enum': ['games_sample']}},
        'required': ['sample'], 'additionalProperties': False,
    },
    'summarize_games': {
        'description': '统计指定样例ID，不修改数据', 'type': 'object',
        'properties': {'game_ids': {'type': 'array', 'items': {'type': 'string'},
                                  'minItems': 1, 'maxItems': 20, 'uniqueItems': True}},
        'required': ['game_ids'], 'additionalProperties': False,
    },
    'export_summary': {
        'description': '导出当前任务已经核验的统计，必须由Harness取得用户明确同意',
        'type': 'object', 'properties': {}, 'required': [], 'additionalProperties': False,
    },
}

class Fault(Exception):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)

def validate(name, arguments):
    if not isinstance(name, str) or name not in SCHEMAS:
        raise Fault('UNKNOWN_TOOL', '工具不在允许列表中')
    if not isinstance(arguments, dict) or set(arguments) != set(SCHEMAS[name]['required']):
        raise Fault('INVALID_ARGUMENT', '必填字段缺失或存在额外字段')
    if name == 'read_games' and arguments['sample'] != 'games_sample':
        raise Fault('ACCESS_DENIED', '只允许固定样例标识，禁止任意文件路径')
    if name == 'summarize_games':
        ids = arguments['game_ids']
        if (not isinstance(ids, list) or not 1 <= len(ids) <= 20
            or any(not isinstance(item, str) or not 1 <= len(item) <= 16 for item in ids)
            or len(set(ids)) != len(ids)):
            raise Fault('INVALID_ARGUMENT', 'game_ids必须为1至20个互异的短字符串')

def read_sample(data_dir=DATA):
    root = Path(data_dir).resolve()
    path = (root / 'games_sample.json').resolve()
    if path.parent != root:
        raise Fault('ACCESS_DENIED', '文件解析路径超出样例目录')
    if path.stat().st_size > 65536:
        raise Fault('DATA_ERROR', '样例文件超过64KiB')
    document = json.loads(path.read_text(encoding='utf-8'))
    games = document.get('games') if isinstance(document, dict) else None
    if not isinstance(games, list) or not 1 <= len(games) <= 20:
        raise Fault('DATA_ERROR', '样例对局数量无效')
    seen = set()
    for game in games:
        if (not isinstance(game, dict) or not isinstance(game.get('id'), str)
            or not 1 <= len(game['id']) <= 16 or game['id'] in seen
            or game.get('result') not in ('red_win', 'black_win', 'draw')
            or type(game.get('plies')) is not int or not 0 <= game['plies'] <= 1000):
            raise Fault('DATA_ERROR', '样例对局字段无效')
        seen.add(game['id'])
    return games

def summarize(games):
    return {'total': len(games),
            'red_win': sum(g['result'] == 'red_win' for g in games),
            'black_win': sum(g['result'] == 'black_win' for g in games),
            'draw': sum(g['result'] == 'draw' for g in games),
            'total_plies': sum(g['plies'] for g in games),
            'average_plies': sum(g['plies'] for g in games) / len(games)}

def same_summary(actual, expected):
    return (isinstance(actual, dict) and set(actual) == set(expected)
            and all(type(actual[k]) in (int, float) and actual[k] == expected[k] for k in expected))

def _worker(pipe, name, arguments, data_dir, test_delay):
    try:
        if test_delay:
            time.sleep(test_delay)  # 仅测试注入，模型不可设置
        validate(name, arguments)
        games = read_sample(data_dir)
        if name == 'read_games':
            result = {'games': games, 'source': 'data/exp6/games_sample.json'}
        elif name == 'summarize_games':
            ids = arguments['game_ids']
            if set(ids) - {g['id'] for g in games}:
                raise Fault('INVALID_ARGUMENT', '存在未知对局ID')
            result = summarize([g for g in games if g['id'] in ids])
        else:
            raise Fault('ACCESS_DENIED', '写操作只能经Harness确认后执行')
        pipe.send({'ok': True, 'result': result})
    except Exception as exc:
        pipe.send({'ok': False, 'error': getattr(exc, 'code', 'TOOL_EXCEPTION'),
                   'message': '工具执行失败：' + type(exc).__name__})
    finally:
        pipe.close()

def execute_read_tool(name, arguments, *, data_dir=DATA, timeout=3.0, test_delay=0):
    validate(name, arguments)
    if name == 'export_summary':
        raise Fault('ACCESS_DENIED', '写操作需要Harness的确认流程')
    if timeout <= 0:
        raise Fault('TOOL_TIMEOUT', '没有剩余工具执行时间')
    context = mp.get_context('spawn')
    parent, child = context.Pipe(duplex=False)
    process = context.Process(target=_worker, args=(child, name, arguments, str(data_dir), test_delay))
    process.start()
    child.close()
    try:
        if not parent.poll(timeout):
            raise Fault('TOOL_TIMEOUT', '工具超时，子进程将被终止')
        try:
            return parent.recv()
        except EOFError:
            raise Fault('TOOL_EXCEPTION', '工具进程未返回结果')
    finally:
        if process.is_alive():
            process.terminate()
        process.join(timeout=1)
        if process.is_alive():
            process.kill()
            process.join(timeout=1)
        parent.close()
