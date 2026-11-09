"""异常使用明确标记的脚本替身，真实模型验证由exp6_window单独保存。"""
import json
import time
from pathlib import Path
import pytest
from app.exp6_agent import Harness, Limits, independently_check
from app.exp6_agent import CloudModel
from app.exp6_tools import DATA, Fault, execute_read_tool, read_sample

EXPECTED = {'total': 4, 'red_win': 2, 'black_win': 1, 'draw': 1,
            'total_plies': 280, 'average_plies': 70.0}
def call(name, **arguments):
    return {'type': 'tool', 'name': name, 'arguments': arguments}
READ = call('read_games', sample='games_sample')
STATS = call('summarize_games', game_ids=['G001','G002','G003','G004'])
FINAL = {'type': 'final', 'summary': EXPECTED}

class ScriptedModel:
    name = 'scripted-test-double'
    def __init__(self, actions, delay=0):
        self.actions, self.index, self.delay, self.contexts = actions, 0, delay, []
    def __call__(self, messages, timeout):
        self.contexts.append(messages)
        if self.delay:
            time.sleep(self.delay)
        action = self.actions[min(self.index, len(self.actions)-1)]
        self.index += 1
        return json.dumps(action, ensure_ascii=False)

def harness(tmp_path, actions, **kwargs):
    return Harness(ScriptedModel(actions), log_dir=tmp_path/'logs', output_dir=tmp_path/'out', **kwargs)

def test_direct_tools_correct_and_wrong():
    assert len(execute_read_tool('read_games', {'sample':'games_sample'})['result']['games']) == 4
    assert execute_read_tool('summarize_games', STATS['arguments'])['result'] == EXPECTED
    for name, args in [('read_games', {'sample':'../games.json'}), ('summarize_games', {'game_ids':[]})]:
        with pytest.raises(Fault):
            execute_read_tool(name, args)

def test_normal_context_feedback(tmp_path):
    h = harness(tmp_path, [READ, STATS, FINAL])
    result = h.run()
    assert result['status'] == 'SUCCESS'
    assert result['summary'] == EXPECTED
    assert json.loads(h.model.contexts[1][-1]['content'])['tool_result']['ok'] is True
    assert h.model.contexts[1][-2]['role'] == 'assistant'

def test_bad_parameters_corrected(tmp_path):
    h = harness(tmp_path, [call('summarize_games', game_ids=[]), READ, STATS, FINAL])
    assert h.run()['status'] == 'SUCCESS'
    assert 'INVALID_ARGUMENT' in h.model.contexts[1][-1]['content']

def test_tool_exception(tmp_path):
    h = harness(tmp_path, [READ], data_dir=tmp_path/'missing')
    result = h.run()
    assert result['status'] == 'ERROR_LIMIT'
    assert any(e.get('error') == 'TOOL_EXCEPTION' for e in result['events'])
    assert 'TOOL_EXCEPTION' in h.model.contexts[1][-1]['content']

def test_step_limit(tmp_path):
    assert harness(tmp_path, [READ], limits=Limits(max_steps=2)).run()['status'] == 'STEP_LIMIT'

@pytest.mark.parametrize('approved,status,count', [(True,'SUCCESS',1),(False,'USER_DENIED',0)])
def test_confirmation(tmp_path, approved, status, count):
    descriptions = []
    def confirm(description):
        descriptions.append(description)
        return approved
    h = harness(tmp_path, [READ,STATS,call('export_summary'),FINAL], confirm=confirm)
    assert h.run(export=True)['status'] == status
    assert len(list((tmp_path/'out').glob('*.json'))) == count
    assert '280' in descriptions[0]

def test_confirmation_timeout_no_write(tmp_path):
    def late(description):
        time.sleep(.2)
        return True
    h = harness(tmp_path, [READ,STATS,call('export_summary')], confirm=late,
                limits=Limits(confirmation_timeout=.03))
    assert h.run(export=True)['status'] == 'CONFIRM_TIMEOUT'
    time.sleep(.25)
    assert not list((tmp_path/'out').glob('*.json'))

def test_model_timeout(tmp_path):
    h = Harness(ScriptedModel([READ], delay=.2), log_dir=tmp_path,
                limits=Limits(model_timeout=.02))
    assert h.run()['status'] == 'MODEL_TIMEOUT'

def test_total_timeout(tmp_path):
    h = Harness(ScriptedModel([READ], delay=.2), log_dir=tmp_path,
                limits=Limits(total_timeout=.02))
    assert h.run()['status'] == 'TOTAL_TIMEOUT'

def test_tool_timeout(tmp_path):
    h = harness(tmp_path, [READ], test_delay=.3, limits=Limits(tool_timeout=.03, max_errors=0))
    result = h.run()
    assert result['status'] == 'ERROR_LIMIT'
    assert any(e.get('error') == 'TOOL_TIMEOUT' for e in result['events'])

def test_fabricated_final_rejected(tmp_path):
    assert harness(tmp_path, [FINAL], limits=Limits(max_errors=0)).run()['status'] == 'ERROR_LIMIT'

def test_unknown_tool(tmp_path):
    result = harness(tmp_path, [call('shell', cmd='ignored')], limits=Limits(max_errors=0)).run()
    assert any(e.get('error') == 'UNKNOWN_TOOL' for e in result['events'])

def test_unrequested_write_denied(tmp_path):
    h = harness(tmp_path, [READ,STATS,call('export_summary')], confirm=lambda _: True,
                limits=Limits(max_errors=0))
    assert h.run()['status'] == 'ERROR_LIMIT'
    assert not list((tmp_path/'out').glob('*.json'))

def test_repeat_export_idempotent(tmp_path):
    h = harness(tmp_path, [READ,STATS,call('export_summary'),call('export_summary'),FINAL], confirm=lambda _: True)
    assert h.run(export=True)['status'] == 'SUCCESS'
    assert len(list((tmp_path/'out').glob('*.json'))) == 1

def test_invalid_boolean_result(tmp_path):
    fake = {'type':'final','summary': dict(EXPECTED, black_win=True)}
    assert harness(tmp_path, [READ,STATS,fake], limits=Limits(max_errors=0)).run()['status'] == 'ERROR_LIMIT'

def test_key_redacted(tmp_path):
    h = harness(tmp_path, [FINAL], limits=Limits(max_errors=0))
    h.model.key = 'test-secret-only'
    h.run(goal='test-secret-only')
    assert all('test-secret-only' not in p.read_text(encoding='utf-8') for p in (tmp_path/'logs').iterdir())

def test_cloud_request_contract(monkeypatch):
    from io import BytesIO
    def fake_urlopen(request, timeout):
        assert request.full_url == 'https://api.deepseek.com/v1/chat/completions'
        assert request.get_header('Authorization') == 'Bearer local-test-only'
        payload = json.loads(request.data)
        assert payload['model'] == 'deepseek-flash'
        assert 'local-test-only' not in request.data.decode()
        assert timeout == 3
        return BytesIO(json.dumps({'choices':[{'message':{'content':'{}'}}]}).encode())
    monkeypatch.setattr('urllib.request.urlopen', fake_urlopen)
    assert CloudModel('local-test-only')([{'role':'user','content':'JSON test'}],3) == '{}'

def test_invalid_key_format():
    for key in ['Bearer local-test', '"local-test"', 'local\ntest', '密钥']:
        with pytest.raises(Fault, match='密钥本身'):
            CloudModel(key)

def test_auth_error_stops_without_retries(tmp_path):
    def reject(messages, timeout):
        raise Fault('HTTP_401','身份验证未通过')
    result=Harness(reject,log_dir=tmp_path).run()
    assert result['status']=='HTTP_401' and result['steps']==1
