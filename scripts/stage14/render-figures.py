from pathlib import Path
import json,csv,sys,importlib.metadata as im
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from matplotlib.font_manager import FontProperties
ROOT=Path(__file__).resolve().parents[2]
font=FontProperties(fname='C:/Windows/Fonts/malgun.ttf')
plt.rcParams['font.family']=font.get_name()
plt.rcParams['axes.unicode_minus']=False
navy='#18304c';blue='#216aa0';teal='#087f8c'
def diagram(name,title,nodes,edges):
    fig,ax=plt.subplots(figsize=(10,5.4));fig.patch.set_facecolor('white');ax.set(xlim=(0,10),ylim=(0,6));ax.axis('off')
    ax.text(.15,5.75,title,fontproperties=font,fontsize=16,color=navy,weight='bold')
    for a,b,label in edges:
        xa,ya,_=nodes[a];xb,yb,_=nodes[b]
        dx,dy=xb-xa,yb-ya
        ax.annotate('',xy=(xb-dx*.21,yb-dy*.21),xytext=(xa+dx*.21,ya+dy*.21),arrowprops={'arrowstyle':'->','color':'#627b91','lw':1.6},zorder=1)
        ax.text((xa+xb)/2+.05,(ya+yb)/2+.08,label,fontproperties=font,fontsize=8,color=navy,bbox={'facecolor':'white','edgecolor':'none','pad':1},ha='center',zorder=4)
    for key,(x,y,label) in nodes.items():
        ax.add_patch(FancyBboxPatch((x-.93,y-.36),1.86,.72,boxstyle='round,pad=.08',facecolor='#edf5fb',edgecolor=blue,lw=1.4,zorder=3))
        ax.text(x,y,label,ha='center',va='center',fontproperties=font,fontsize=10,color=navy,zorder=4)
    p=ROOT/'diagrams'/name;p.parent.mkdir(exist_ok=True);fig.savefig(p,dpi=180,bbox_inches='tight');plt.close(fig)
diagram('final-architecture.png','Solid Cloud - 실제 역할별 구성',{
 'vpn':(1.3,4.7,'VPN PC'), 'edge':(4.2,4.7,'Edge1 · HAProxy\n진입점 SPOF'),
 'a1':(3,2.9,'App1 · 웹/API'),'a2':(6,2.9,'App2 · 웹/API'),
 'db1':(3,1,'DB1 · Primary'),'db2':(6,1,'DB2 · Standby'),
 'ops':(8.5,4.7,'Ops1\n캐시·관측·백업')},[
 ('vpn','edge','HTTPS443'),('edge','a1','TLS8443'),('edge','a2','TLS8443'),
 ('a1','db1','TLS5432'),('a2','db1','TLS5432'),('db1','db2','동기 WAL'),('a2','ops','공개 캐시')])
diagram('final-request.png','인증·이체·미확정 결과 처리',{
 'in':(1.4,4.7,'HTTPS 요청'), 'auth':(4.5,4.7,'인증·소유권\nCSRF/Origin'),
 'bad':(8,4.7,'거절 응답'), 'db':(4.5,2.8,'멱등키·DB 트랜잭션\n잔액·원장·결과'),
 'ok':(2.2,1,'commit 결과 응답'),'lost':(7,1,'응답 유실 / 미확정\n기존 키로 조회·재시도')},[
 ('in','auth','검사'),('auth','bad','실패'),('auth','db','통과'),('db','ok','성공'),('db','lost','유실 가능'),('lost','db','동일 키')])
diagram('final-deploy.png','Terraform 배포와 재생성의 검토 지점',{
 'src':(1.4,4.6,'소스·의존성 pin'),'static':(4.6,4.6,'fmt/validate\n정책·Linux검사'),
 'plan':(8,4.6,'VPN·입력 확인\nplan 생성'), 'review':(8,2.6,'사람 검토\n대상·비용·백업'),
 'apply':(4.6,2.6,'승인 plan 적용'),'check':(1.4,2.6,'runtime·업무\n금융 검증'),
 'restore':(4.6,.8,'T10: 쓰기동결·백업\ndestroy→회수→create')},[
 ('src','static','검사'),('static','plan','PASS'),('plan','review','검토자료'),('review','apply','승인'),('apply','check','검증'),('restore','review','별도 파괴계획 검토')])
diagram('final-response.png','S1/S2 통제 실험의 대응',{
 'ready':(1.4,4.6,'소유·백업·복제\n정합성 확인'),'run':(4.6,4.6,'S1 중단 / S2 부하\n실제 요청·자원 관찰'),
 'observe':(8,4.6,'성공·실패·drop\n미확정 결과 분리'),'act':(8,2.4,'S1: 앱 재기동\nS2: 구성 유지 판단'),
 'inv':(4.6,2.4,'동일키·DB 대조\nHTTPS 복구 확인'),'post':(1.4,2.4,'실제 타임라인\n원인·한계·예방')},[
 ('ready','run','시작'),('run','observe','계측'),('observe','act','판단'),('act','inv','검증'),('inv','post','기록')])

capdir=ROOT/'evidence/T11/captures';capdir.mkdir(parents=True,exist_ok=True)
audit=json.loads((ROOT/'evidence/T09/Stage12-Raw-Audit.json').read_text('utf-8'))
rows=[r for r in audit['runs'] if r['run_id'].startswith('peak200')]
def capture(name,title,lines,source):
    fig,ax=plt.subplots(figsize=(10,3.1));ax.axis('off');fig.patch.set_facecolor('#f2f6fa')
    ax.text(0,.94,title,fontproperties=font,color=navy,fontsize=15,weight='bold')
    ax.text(0,.76,'실제 저장 기록의 발췌 렌더 · 원서비스 스크린샷 아님',fontproperties=font,color='#576d80',fontsize=9)
    for n,line in enumerate(lines):ax.text(.02,.57-n*.13,line,fontproperties=font,fontsize=11,color=navy)
    ax.text(0,-.02,source,fontproperties=font,fontsize=8,color='#576d80')
    fig.savefig(capdir/name,dpi=160,bbox_inches='tight');plt.close(fig)
capture('s1-record.png','S1 / 단일 앱과 이중 앱 실제 집계',[
 '단일: 예정 4800 / 시작 4740 / 성공 2343 / 실패 2397 / drop 60',
 '이중: 예정 4800 / 시작 4759 / 성공 4748 / 실패 11 / drop 41',
 'probe 10회 연속 정상 완료: 133.104초 / 9.293초',
 '성공 이체 대조: 1440건 / 누락 0 / 금융 불변식 위반 0'],
 '출처: evidence/T08/Stage11-Raw-Audit.json, results/T08/summary.csv')
capture('s2-record.png','S2 / 200 RPS × 300초 × 3회 실제 집계',[
 f"{r['run_id']}: 시작 {r['attempted']:,} / 성공 {r['success']:,} / drop {r['dropped']}" for r in rows]+[
 '합계: 180000 시작 / 179995 성공 / 실패 5 / drop 0'],
 '출처: evidence/T09/Stage12-Raw-Audit.json')
print('FIGURES_DONE',matplotlib.__version__)
