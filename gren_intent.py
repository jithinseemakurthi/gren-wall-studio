import numpy as np,re
from pathlib import Path
from functools import lru_cache
path=Path(__file__).with_name('gren_intent.npz')
examples={
'ధర మీరు ఎంచుకునే ఫీచర్లపై ఆధారపడుతుంది.': 'ధర ఎంత|ఖర్చు ఎంత అవుతుంది|రేటు ఎంత|బడ్జెట్|వెబ్సైట్ ఖరీదు|వెబ్ సైట్ ధర ఎంత|ఎంత తీసుకుంటారు|ప్రైస్ ఎంత|ఎంత డబ్బు|కాస్ట్ ఎంత|how much|price|cost|charges',
'తరచూ మారని వివరాలకు స్టాటిక్ సైట్, మారే కేటలాగ్‌కు డైనమిక్ సైట్ ఉపయోగపడుతుంది.':'స్టాటిక్ డైనమిక్ తేడా|డైనమిక్ వెబ్సైట్|స్టాటిక్ అంటే ఏమిటి|రెండు రకాల సైట్లు|static dynamic|static site|dynamic site',
'ఏఐ అసిస్టెంట్ కాల్స్ తీసుకుని వివరాలు నమోదు చేస్తుంది. తెలియని ప్రశ్నలు టీమ్‌కి పంపొచ్చు.':'ఏఐ కాల్స్|ఫోన్ ఎవరు ఎత్తుతారు|కాల్ ఆటోమేషన్|కస్టమర్ కాల్స్|ఇన్కమింగ్ కాల్స్|తెలియని ప్రశ్నలు|ఫోన్ కాల్|ఏఐ ఏజెంట్|ai calls|answer calls|phone automation',
'అపాయింట్‌మెంట్ కోసం పేరు, సమయం తీసుకునే ఫారం ఏర్పాటు చేయొచ్చు.':'బుకింగ్ ఎలా|అపాయింట్మెంట్|హాస్పిటల్|క్లినిక్|డాక్టర్|సెలూన్|అపాయింట్మెంట్లు|booking|appointments|clinic|salon',
'మెనూ లేదా ఉత్పత్తుల ఫోటోలు చూపించి ఆర్డర్ వివరాలు తీసుకోవచ్చు.':'బేకరీ|షాప్|షాపు|దుకాణం|నగలు|బట్టలు|రెస్టారెంట్|మెనూ|కేటలాగ్|ప్రొడక్ట్స్|ఆర్డర్లు|bakery|shop|restaurant|catalogue|jewellery',
'పని వివరాలు తెలుసుకున్నాక మా టీమ్ గడువు చెబుతుంది.':'ఎన్ని రోజులు పడుతుంది|ఎంత సమయం|ఎప్పుడు రెడీ|ఎంత టైం|డెలివరీ|ఎప్పుడు పూర్తి|how long|delivery time|timeline',
'గ్రెన్ వాల్ వ్యాపారాల కోసం వెబ్‌సైట్లు, ఏఐ ఆటోమేషన్లు తయారు చేస్తుంది.':'మీరు ఎవరు|ఏం చేస్తారు|మీ కంపెనీ గురించి|ఏం సేవలు|మీ సేవలు|మీరు ఎక్కడి నుంచి|గ్రెన్ వాల్|మీ పేరేంటి|what services|who are you'
}
def grams(q):
 q=' '+re.sub(r'[^a-zఀ-౿]+',' ',q.lower().replace(chr(8204),'')).strip()+' '
 return {q[i:i+n] for n in (3,4,5) for i in range(len(q)-n+1)}
def train():
 rows=[(i,grams(x)) for i,s in enumerate(examples.values()) for x in s.split('|')]
 vocab=sorted(set.union(*(g for i,g in rows)))
 x=np.array([[float(k in g) for k in vocab] for i,g in rows])
 x/=np.maximum(1,np.linalg.norm(x,axis=1,keepdims=True))
 y=np.eye(len(examples))[[i for i,g in rows]]
 weights=x.T@np.linalg.solve(x@x.T+.2*np.eye(len(x)),y)
 np.savez(path,vocab=vocab,weights=weights,answers=list(examples))
 print(len(rows),'examples')
@lru_cache(None)
def load():
 with np.load(path,allow_pickle=False) as f:return dict(zip(f['vocab'],f['weights'])),f['answers']
def hint(q):
 weights,answers=load()
 g=grams(q)
 v=[weights[k] for k in g if k in weights]
 if not v:return ''
 scores=sum(v)/np.sqrt(len(g))
 a,b=np.argsort(scores)[-2:]
 return str(answers[b]) if scores[b]>.23 and scores[b]-scores[a]>.09 else ''
if __name__=='__main__':
 train()
 for i,q in enumerate(['సైట్ ధర ఎంత ఉంటుంది','స్టాటిక్ సైట్ అంటే','మా కస్టమర్ కాల్స్ ఎవరు చూస్తారు','క్లినిక్ కోసం','మా బేకరీకి ఏం లాభం','ఎన్ని రోజులు పడుతుందండి','మీరు ఏం చేస్తారు']):
  print(q,hint(q)==list(examples)[i])
 assert not hint('అవును')
