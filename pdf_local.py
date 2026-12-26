import io,re,threading
gate=threading.Lock()
phone=re.compile(r'(?<!\d)(?:\+?91[ .-]*)?(?:0[ -]?)?\d(?:[ ()-]*\d){9}(?!\d)')
ocr=None
def scan(raw):
 import pdfplumber
 global ocr
 if not raw.startswith(b'%PDF-'):raise ValueError()
 rows=[]
 with pdfplumber.open(io.BytesIO(raw)) as pdf:
  if len(pdf.pages)>30:raise ValueError('30 pages max')
  for num,p in enumerate(pdf.pages,1):
   words=[(a['x0'],a['top'],a['x1'],a['text']) for a in p.extract_words()]
   mode='Text'
   if not phone.search(' '.join(a[3] for a in words)):
    import numpy as np
    from rapidocr_onnxruntime import RapidOCR
    if ocr is None:ocr=RapidOCR(intra_op_num_threads=3,inter_op_num_threads=1)
    img=p.to_image(resolution=min(180,1700*72/max(p.width,p.height))).original.convert('RGB')
    hits,_=ocr(np.asarray(img)[:,:,::-1].copy())
    scale=p.width/img.width
    words=[(box[0][0]*scale,box[0][1]*scale,box[1][0]*scale,text) for box,text,conf in (hits or [])]
    mode='OCR'
   groups=[]
   for x,y,end,t in sorted(words,key=lambda a:(a[1],a[0])):
    if not groups or y-groups[-1][0]>4:groups.append([y,[]])
    groups[-1][1].append((x,end,t))
   blocks=[]
   for y,line in groups:
    cells=[]
    for x,end,t in sorted(line):
     if cells and x-cells[-1][1]<14:
      cells[-1][2]+=' '+t;cells[-1][1]=end
     else:cells.append([x,end,t])
    for x,end,t in cells:blocks.append((x,y,end,t))
   for x,y,end,t in blocks:
    for hit in phone.finditer(t):
     tel=hit.group().strip()
     if len(set(re.sub(r'\D','',tel)))<2:continue
     name=t[:hit.start()].strip(' :-|,')
     if not name:
      left=[a for a in blocks if abs(a[1]-y)<4 and a[2]<x and not phone.search(a[3]) and re.search(r'[^\W\d_]',a[3])]
      above=sorted([a for a in blocks if abs(a[0]-x)<9 and 4<y-a[1]<38 and not phone.search(a[3])],key=lambda a:a[1])
      if above and y-above[-1][1]<24:
       name=above[-1][3]
       if len(above)>1 and above[-1][1]-above[-2][1]<16 and not re.search(r'\d',above[-2][3]):name=above[-2][3]+' '+name
      if left and (not name or x-left[0][0]<p.width*.55 and not above):name=left[0][3]
     if not name:name=t[hit.end():].strip(' :-|,')
     if re.fullmatch('phone|mobile|contact|tel',name,re.I):name=''
     rows.append([str(name)[:140],tel,num,mode])
     if len(rows)>1000:raise ValueError()
   p.close()
 return rows
if __name__=='__main__':
 from pathlib import Path
 for file in Path('outputs/vijayawada').glob('*.pdf'):
  records=scan(file.read_bytes()); print(file.name,len(records),[r[0] for r in records[:10]])

