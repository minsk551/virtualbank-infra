from pathlib import Path
import re,json,html,sys,importlib.metadata as im
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,PageBreak,Image
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib import colors
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.utils import ImageReader
from pypdf import PdfReader
ROOT=Path(__file__).resolve().parents[2]
pdfmetrics.registerFont(TTFont('Malgun','C:/Windows/Fonts/malgun.ttf'))
pdfmetrics.registerFont(TTFont('MalgunBold','C:/Windows/Fonts/malgunbd.ttf'))
styles={
 'title':ParagraphStyle('title',fontName='MalgunBold',fontSize=18,leading=26,textColor=colors.HexColor('#18304c'),spaceAfter=18,wordWrap='CJK'),
 'body':ParagraphStyle('body',fontName='Malgun',fontSize=9.6,leading=15,spaceAfter=9,wordWrap='CJK'),
 'source':ParagraphStyle('source',fontName='Malgun',fontSize=8.1,leading=12,spaceBefore=4,spaceAfter=6,textColor=colors.HexColor('#506377'),wordWrap='CJK'),
 'cell':ParagraphStyle('cell',fontName='Malgun',fontSize=8.4,leading=12.2,wordWrap='CJK'),
 'th':ParagraphStyle('th',fontName='MalgunBold',fontSize=8.4,leading=12.2,textColor=colors.white,wordWrap='CJK')}
W,H=595.28,841.89
def para(t,style='body'):return Paragraph(html.escape(t),styles[style])
def table(lines):
    data=[[v.strip() for v in x.strip().strip('|').split('|')] for x in lines if not re.match(r'^\|[\s:|\-]+\|$',x)]
    cols=len(data[0]);weights=[]
    for j in range(cols):
        n=max(sum(1.7 if ord(c)>255 else 1 for c in r[j]) for r in data)
        weights.append(min(38,max(12,n)))
    widths=[499.28*w/sum(weights) for w in weights]
    t=Table([[para(c,'th' if i==0 else 'cell') for c in r] for i,r in enumerate(data)],colWidths=widths,repeatRows=1,hAlign='LEFT')
    t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#18304c')),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.HexColor('#f0f5f9'),colors.white]),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),7),('RIGHTPADDING',(0,0),(-1,-1),7),('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),6),('LINEBELOW',(0,-1),(-1,-1),.5,colors.HexColor('#b7c6d4'))]))
    return [t,Spacer(1,10)]
def footer(c,d):
    c.setStrokeColor(colors.HexColor('#c4d2de'));c.line(48,47,547,47)
    c.setFont('Malgun',8);c.setFillColor(colors.HexColor('#526778'))
    c.drawString(48,31,'VirtualBank | Solid Cloud | 2026-12-13')
    c.drawRightString(547,31,f'{d.page} / {len(parts)}')
md=(ROOT/'docs/REPORT.md').read_text('utf-8')
parts=md.split('<!-- PAGEBREAK -->');story=[]
for idx,part in enumerate(parts):
    lines=part.strip().splitlines();i=0
    while i<len(lines):
        line=lines[i].strip()
        if not line:i+=1;continue
        if line.startswith('## '):story.append(para(line[3:],'title'));i+=1
        elif line.startswith('|'):
            group=[]
            while i<len(lines) and lines[i].strip().startswith('|'):group.append(lines[i].strip());i+=1
            story.extend(table(group))
        elif line.startswith('!['):
            path=re.search(r'\]\(([^)]+)\)',line).group(1);p=(ROOT/'docs'/path).resolve()
            iw,ih=ImageReader(str(p)).getSize();width=499.28;height=width*ih/iw
            height=min(height,500 if 'evidence/final-review/captures/' in path else 212);width=height*iw/ih
            story.extend([Image(str(p),width=width,height=height,hAlign='CENTER'),Spacer(1,10)]);i+=1
        else:
            story.append(para(line,'source' if line.startswith('근거:') else 'body'));i+=1
    if idx<len(parts)-1:story.append(PageBreak())
pdf=ROOT/'docs/REPORT.pdf'
doc=SimpleDocTemplate(str(pdf),pagesize=(W,H),leftMargin=48,rightMargin=48,topMargin=48,bottomMargin=60,title='가상 인터넷뱅킹 인프라 설계 및 Terraform 구축',author='VirtualBank course project',pageCompression=1)
doc.build(story,onFirstPage=footer,onLaterPages=footer)
r=PdfReader(pdf);assert len(r.pages)==len(parts),(len(r.pages),len(parts))
norm=lambda t:re.sub(r'\s+','',t)
missing=[]
for idx,part in enumerate(parts):
    extracted=norm(r.pages[idx].extract_text())
    for line in part.strip().splitlines():
        s=line.strip()
        if not s or s.startswith('![') or re.match(r'^\|[\s:|\-]+\|$',s):continue
        cells=[x.strip() for x in s.strip('|').split('|')] if s.startswith('|') else [s.removeprefix('## ')]
        for cell in cells:
            if norm(cell) not in extracted:missing.append({'page':idx+1,'text':cell[:60]})
assert not missing,missing
result={'status':'PASS','pages':len(r.pages),'body_pages':next((i for i,p in enumerate(parts) if p.lstrip().startswith('## 부록')),len(parts)),'appendix_pages':sum(p.lstrip().startswith('## 부록') for p in parts),'same_source':'docs/REPORT.md','paragraph_table_cell_text_match':True,'missing':missing,'pdf_bytes':pdf.stat().st_size,'reportlab':im.version('reportlab'),'pypdf':im.version('pypdf'),'font':'Windows Malgun Gothic embedded subset; font source file not distributed'}
(ROOT/'evidence/submission-review/pdf-checks.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(result,ensure_ascii=False))
