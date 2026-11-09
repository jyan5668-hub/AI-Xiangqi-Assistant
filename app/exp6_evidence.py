"""将可重复的边界测试保存为证据。这里的模型是脚本替身，不冒充真实LLM。"""
import json
from pathlib import Path
import tempfile
import time
from app.exp6_agent import EVIDENCE, Harness, Limits
from app.exp6_tools import ROOT, execute_read_tool, Fault

EXPECTED = {'total':4,'red_win':2,'black_win':1,'draw':1,'total_plies':280,'average_plies':70.0}
def tool(name, **arguments):
    return {'type':'tool','name':name,'arguments':arguments}
READ = tool('read_games', sample='games_sample')
STATS = tool('summarize_games', game_ids=['G001','G002','G003','G004'])
FINAL = {'type':'final','summary':EXPECTED}

class Scripted:
    name = 'scripted-test-double'
    def __init__(self, actions, delay=0):
        self.actions, self.index, self.delay = actions, 0, delay
    def __call__(self, messages, timeout):
        if self.delay:
            time.sleep(self.delay)
        value = self.actions[min(self.index,len(self.actions)-1)]
        self.index += 1
        return json.dumps(value, ensure_ascii=False)

def main():
    EVIDENCE.mkdir(parents=True,exist_ok=True)
    direct=[]
    for name,args in [('read_games',{'sample':'games_sample'}),
                      ('read_games',{'sample':'../games.json'}),
                      ('summarize_games',STATS['arguments']),
                      ('summarize_games',{'game_ids':[]})]:
        try:
            result=execute_read_tool(name,args)
        except Fault as exc:
            result={'ok':False,'error':exc.code,'message':str(exc)}
        direct.append({'tool':name,'arguments':args,**result})
    (EVIDENCE/'direct-tools.json').write_text(json.dumps(direct,ensure_ascii=False,indent=2),encoding='utf-8')
    cases=[
        ('脚本正常链路',[READ,STATS,FINAL],{},False,'SUCCESS'),
        ('错误参数后修正',[tool('summarize_games',game_ids=[]),READ,STATS,FINAL],{},False,'SUCCESS'),
        ('样例不存在',[READ],{'missing':True},False,'ERROR_LIMIT'),
        ('最大两步',[READ],{'limits':Limits(max_steps=2)},False,'STEP_LIMIT'),
        ('模拟确认同意',[READ,STATS,tool('export_summary'),FINAL],{'confirm':lambda _:True},True,'SUCCESS'),
        ('模拟确认拒绝',[READ,STATS,tool('export_summary'),FINAL],{'confirm':lambda _:False},True,'USER_DENIED'),
        ('模型超时',[READ],{'delay':.2,'limits':Limits(model_timeout=.02)},False,'MODEL_TIMEOUT'),
        ('总时限',[READ],{'delay':.2,'limits':Limits(total_timeout=.02)},False,'TOTAL_TIMEOUT'),
        ('工具超时',[READ],{'test_delay':.3,'limits':Limits(tool_timeout=.03,max_errors=0)},False,'ERROR_LIMIT'),
        ('虚构完成',[FINAL],{'limits':Limits(max_errors=0)},False,'ERROR_LIMIT'),
        ('越权工具',[tool('shell',cmd='ignored')],{'limits':Limits(max_errors=0)},False,'ERROR_LIMIT'),
        ('确认等待超时',[READ,STATS,tool('export_summary')],
            {'confirm':lambda _:time.sleep(.2),'limits':Limits(confirmation_timeout=.02)},True,'CONFIRM_TIMEOUT'),
    ]
    rows=[]
    temp_root=ROOT/'output'/'exp6-test'
    temp_root.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=temp_root) as temporary:
        for label,actions,options,export,expected in cases:
            model=Scripted(actions,options.pop('delay',0))
            if options.pop('missing',False):
                options['data_dir']=Path(temporary)/'missing'
            harness=Harness(model,log_dir=EVIDENCE/'simulated',output_dir=Path(temporary)/label,**options)
            result=harness.run(export=export)
            files=list((Path(temporary)/label).glob('*.json'))
            rows.append({'case':label,'expected':expected,'actual':result['status'],
                         'passed':result['status']==expected,'task_id':result['task_id'],
                         'steps':result['steps'],'elapsed_ms':result['elapsed_ms'],
                         'export_file_count':len(files),'model':model.name})
    (EVIDENCE/'boundary-suite.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(rows,ensure_ascii=False,indent=2))
    return 0 if all(row['passed'] for row in rows) else 1

if __name__ == '__main__':
    raise SystemExit(main())
