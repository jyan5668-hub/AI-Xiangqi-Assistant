"""仅监听本机的实验界面；不持久化密钥，不记录HTTP请求正文。"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import secrets
import threading
import time
import webbrowser
from app.exp6_agent import CloudModel, Harness, Limits, EVIDENCE
from app.exp6_tools import Fault

TOKEN = secrets.token_urlsafe(24)
STATE = {'running': False, 'results': [], 'confirmation': None, 'message': '等待开始'}
LOCK = threading.Lock()
HTML = '''<!doctype html><html lang="zh"><meta charset="utf-8"><title>实验六 Agent 验证</title>
<style>body{max-width:960px;margin:36px auto;background:#f3f6fa;color:#182c45;font:17px/1.6 Microsoft YaHei,sans-serif}section{background:white;padding:24px;border-radius:12px;margin:16px 0}input{padding:12px;width:65%;font-size:16px}button{padding:12px 18px;background:#245bd1;color:white;border:0;border-radius:6px;margin:8px;cursor:pointer}pre{white-space:pre-wrap;font:15px/1.6 Consolas,Microsoft YaHei}#confirm{border:2px solid #e2a02a;display:none}</style>
<h1>实验六 · 单 Agent 与 Harness 验证</h1><p>AI象棋对弈助手 | DeepSeek · deepseek-flash</p>
<section><b>本机输入密钥</b><p>密钥不保存到文件或日志。只向 api.deepseek.com 发送工具定义与4条人工样例。</p>
<input id="key" type="password" autocomplete="off" placeholder="粘贴 DeepSeek API Key"><button id="start" onclick="startRun()">开始验证</button>
<p>共3组：正常统计 → 导出时同意 → 导出时拒绝。每组由真实模型决定调用工具。</p></section>
<section id="confirm"><h2 id="ctitle"></h2><pre id="desc"></pre><button onclick="answer(true)">同意导出</button><button onclick="answer(false)">拒绝导出</button><p>60秒内未选择将超时，且不执行写入。</p></section>
<section><h2>执行记录</h2><p id="message"></p><pre id="results"></pre></section>
<script>const token='__TOKEN__';let cid=null;
async function post(path,body){return fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-Task-Token':token},body:JSON.stringify(body)});}
async function startRun(){let key=document.getElementById('key').value.trim();if(!key)return;document.getElementById('key').value='';document.getElementById('start').disabled=true;await post('/run',{key});}
async function answer(approved){await post('/confirm',{id:cid,approved});}
async function poll(){try{let s=await(await fetch('/state',{headers:{'X-Task-Token':token}})).json();document.getElementById('message').textContent=s.message;document.getElementById('results').textContent=JSON.stringify(s.results,null,2);document.getElementById('start').disabled=s.running;document.getElementById('confirm').style.display=s.confirmation?'block':'none';if(s.confirmation){cid=s.confirmation.id;document.getElementById('ctitle').textContent=s.confirmation.label;document.getElementById('desc').textContent=s.confirmation.description;}}finally{setTimeout(poll,1000)}}poll();</script></html>'''

def run_suite(key):
    try:
        model = CloudModel(key)
    except Fault as exc:
        STATE.update(running=False, message=str(exc))
        return
    full = []
    for label, export in [('正常统计',False),('导出确认测试：本次请点同意',True),('导出确认测试：本次请点拒绝',True)]:
        STATE['message'] = '正在执行：' + label
        def confirm(description):
            event = threading.Event()
            request = {'id': secrets.token_hex(8), 'label':label,'description':description,
                       'event':event,'approved':False}
            with LOCK:
                STATE['confirmation'] = request
            answered = event.wait(59)
            with LOCK:
                STATE['confirmation'] = None
            if not answered:
                raise Fault('CONFIRM_TIMEOUT', '用户未在确认时限内作答，未执行写入')
            return request['approved']
        result = Harness(model, confirm=confirm,
                         limits=Limits(confirmation_timeout=60,total_timeout=180)).run(export=export)
        full.append({'case':label,**result})
        public_result = {k:v for k,v in full[-1].items() if k not in ('context','events')}
        public_result['errors'] = [e['message'] for e in result['events'] if e['event'] == 'error']
        STATE['results'].append(public_result)
        EVIDENCE.mkdir(parents=True, exist_ok=True)
        (EVIDENCE/'cloud-suite.json').write_text(json.dumps(full,ensure_ascii=False,indent=2),encoding='utf-8')
        if result['status'] not in ('SUCCESS','USER_DENIED'):
            break
    model.key = ''
    STATE['running'] = False
    STATE['message'] = ('运行结束：' + full[-1]['status'] + '。证据已保存；密钥已从模型对象清空。')

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass
    def respond(self, value, content_type='application/json', status=200):
        body = value.encode('utf-8') if isinstance(value,str) else json.dumps(value,ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type',content_type+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        if self.path == '/':
            self.respond(HTML.replace('__TOKEN__',TOKEN),'text/html')
        elif self.path == '/state' and self.headers.get('X-Task-Token') == TOKEN:
            with LOCK:
                snapshot = dict(STATE)
                if snapshot['confirmation']:
                    snapshot['confirmation'] = {k:v for k,v in snapshot['confirmation'].items() if k not in ('event','approved')}
            self.respond(snapshot)
        else:
            self.respond({'error':'Forbidden'},status=403)
    def do_POST(self):
        if self.headers.get('X-Task-Token') != TOKEN or int(self.headers.get('Content-Length','0')) > 4096:
            self.respond({'error':'Forbidden'},status=403)
            return
        try:
            body=json.loads(self.rfile.read(int(self.headers.get('Content-Length','0'))))
        except ValueError:
            self.respond({'error':'Invalid JSON'},status=400)
            return
        if self.path == '/run' and not STATE['running'] and isinstance(body.get('key'),str) and body['key']:
            STATE.update(running=True,results=[],confirmation=None,message='开始调用真实模型')
            threading.Thread(target=run_suite,args=(body['key'],),daemon=True).start()
        elif self.path == '/confirm':
            with LOCK:
                request=STATE['confirmation']
                if request and request['id']==body.get('id') and type(body.get('approved')) is bool:
                    request['approved']=body['approved']
                    request['event'].set()
        self.respond({'ok':True})

if __name__ == '__main__':
    ThreadingHTTPServer(('127.0.0.1',8766),Handler).serve_forever()
