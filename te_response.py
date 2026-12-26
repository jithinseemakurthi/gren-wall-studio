"""Telugu turn classifier. Fit TF-IDF character n-grams on local labelled phrases."""
import math,re,unicodedata,json
from collections import Counter
from pathlib import Path
from functools import lru_cache
model=Path(__file__).with_name('te_response.json')
samples={
 'yes':'అవును|అవునండి|అవునండీ|అవునులే|అవును అండి|అవునూ|అవున్నండి|అవునమ్మా|అవ్ను|అవున్|ఆ అవును|అవును సార్|ఆ ఉంది|ఉంది|ఉందండి|ఉన్నది|వుంది|వుందండి|కావాలి|కావాలండి|కావాలనుకుంటున్నాను|కావాలనుకుంటున్నాం|చేయించుకోవాలి|చేయిద్దాం|చేద్దాం|ముందుకు వెళ్దాం|తప్పకుండా|ఖచ్చితంగా|కచ్చితంగా|ఇష్టమే|ఇష్టం ఉంది|బాగా నచ్చింది|మంచి ఆలోచన చేయిద్దాం|ఆసక్తి ఉంది|ఆసక్తుంది|ఆసక్తి వుంది|ఆసక్తి ఉన్నది|ఆసక్తి ఉందండి|ఆసక్తి ఉన్నట్టే|ఇంటరెస్ట్ ఉంది|ఇంట్రెస్ట్ ఉంది|ఇంటరెస్ట్ వుంది|ఇంట్రెస్ట్ ఉందండి|ఇంట్రెస్టెడ్|ఇంటరెస్టెడ్|ఇంట్రెస్టు ఉంది|అవసరం ఉంది|వెబ్ సైట్ కావాలి|ఆటోమేషన్ కావాలి|ఏఐ అసిస్టెంట్ కావాలి|యెస్|యస్|ఎస్ అండి|యెస్ సార్|yes|yes please|interested|i am interested|we are interested|avunu|avunandi|kavali|kaavali|interest undi|aasakthi undi|undi|cheddam',
 'permission':'చెప్పండి|చెప్పండీ|చెప్పు|చెప్పొచ్చు|చెప్పేయండి|మీరు చెప్పండి|మాట్లాడండి|మాట్లాడొచ్చు|మాట్లాడవచ్చు|సరే చెప్పండి|అవును చెప్పండి|వును చెప్పండి|వింటున్నాను|యా చెప్పండి|ఆ చెప్పండి|ఆ అండి|వివరాలు చెప్పండి|చెపండి|సరే|ఓకే|ఓకె|వినిపిస్తోంది|ok|okay|cheppandi|sare|go ahead',
 'unclear':'హలో|ఆ|అండి|హా|ఊ|ఉమ్|చూద్దాం|చూడాలి|బాగుంది|చెప్తాను|ఆలోచిస్తాను|అర్థం కాలేదు|ఏమన్నారు|నాకు తెలియదు|బహుశా|తెలియదండి|మళ్ళీ చెప్పండి|వినిపించలేదు|maybe|not sure|later',
 'no':'వద్దు|వద్దండి|లేదు|లేదండి|అక్కర్లేదు|అవసరం లేదు|ఆసక్తి లేదు|ఇంట్రెస్ట్ లేదు|ఇష్టం లేదు|కావద్దు|కావడం లేదు|కాదు|ఇప్పుడు వద్దు|not interested|no|no thanks|ledu|vaddu',
 'dnc':'మళ్ళీ కాల్ చేయకండి|ఫోన్ చేయొద్దు|ఇక ఫోన్ వద్దు|నా నంబర్ తీసేయండి|మళ్లీ ఫోన్ చేయకు|do not call|stop calling',
 'question':'ఎంత ఖర్చు అవుతుంది|ధర ఎంత|ఏం చేస్తారు|ఎలా పని చేస్తుంది|ఎంత టైం పడుతుంది|వెబ్ సైట్ ఉందా|ఏంటి|ఏ సేవలు|what is the cost'
}
def norm(s):
 return ' '.join(re.sub(r'[,!।.]+',' ',unicodedata.normalize('NFC',s.lower()).replace('\u200c','').replace('\u200d','')).split())
def feats(t):
 s='^'+t+'$'
 return {s[i:i+n] for n in (2,3,4) for i in range(len(s)-n+1)}
def fit():
 from te_corpus import TURNS
 from te_turn_training import EXAMPLES
 rows={}
 for key,items in [*samples.items(),*TURNS.items(),*EXAMPLES.items()]:
  for phrase in items.strip().split('|'):
   if phrase=='అవునా కాదు అవును':continue
   for prefix in (['','నాకు ','మాకు ','నాకు చాలా '] if key=='yes' and re.match('ఆసక్త|ఇంట|అవసరం|వెబ్|ఆటో|ఏఐ|ఇష్టం',phrase) and not re.search('[a-z]',phrase) else ['']):
    t=norm(prefix+phrase)
    if t in rows and rows[t]!=key:raise ValueError((t,key,rows[t]))
    if t:rows[t]=key
 df=Counter(g for t in rows for g in feats(t))
 tmp=model.with_suffix('.json.tmp')
 tmp.write_text(json.dumps([rows,{g:round(1+math.log((1+len(rows))/(1+n)),4) for g,n in sorted(df.items())}],ensure_ascii=False),'utf8')
 tmp.replace(model)
 trained.cache_clear()
 print('Fitted',len(rows),'labelled utterances')
@lru_cache(None)
def trained():
 rows,idf=json.loads(model.read_text('utf8'))
 def vector(t):
  v={g:idf.get(g,5) for g in feats(t)}
  d=math.sqrt(sum(x*x for x in v.values())) or 1
  return {g:w/d for g,w in v.items()}
 # Sparse inverted index avoids a full scan during calls.
 postings={}
 for i,(t,label) in enumerate(rows.items()):
  for g,w in vector(t).items():postings.setdefault(g,[]).append((i,label,w))
 return rows,vector,postings

def nearest(t,vector,postings):
 scores={}
 labels={}
 for g,w in vector(t).items():
  for i,label,w2 in postings.get(g,()):
   scores[i]=scores.get(i,0.)+w*w2
   labels[i]=label
 best={}
 for i,score in scores.items():
  label=labels[i]
  best[label]=max(best.get(label,0),score)
 if not best:return None
 order=sorted(best,key=best.get,reverse=True)
 winner=order[0]
 margin=best[winner]-(best[order[1]] if len(order)>1 else 0)
 # Require particularly close matches for irreversible outcomes and interest.
 threshold={'yes':.875,'dnc':.88,'no':.80,'request':.81,'permission':.80}.get(winner,.735)
 return winner if best[winner]>=threshold and margin>=.135 else None

POLITE=re.compile(r'(?: (?:సార్|సర్|మేడం|మేడమ్|గారు|అండి|అండీ|సారూ|sir|madam|andi|saar|garu|please))+$')
STOP=re.compile(
 r'సంప్రదించ(?:వద్ద|కండి|కు|ద్ద)|(?:చేయ|చెయ్య|పెట్ట|కాంటాక్ట్ అవ్వ)(?:కండి|కండీ|కు(?:$| )|ద్ద|ొద్ద|వద్ద)|మాట్లాడొద్ద|'
 r'(?:ఫోన్లు|ఫోన్|కాల్స్|కాల్|డిస్టర్బ్).{0,12}ఆప(?:ేయ|ం|మన)|'
 r'(?:న[ంె][ంమ]?బ|కాంటాక్ట్|పేరు|లిస్ట్|లిస్టులో|జాబితా|నన్ను).{0,28}(?:తీసే|తొలగి|డిలీట్)|'
 r'(?:మ[ళల]్[ళల][ిీ]|ఇక(?:పై)?|మరొకసారి|ఎప్పుడూ).{0,28}(?:కాల్|ఫోన్|డిస్టర్బ్|మాట్లాడ).{0,12}(?:వద్ద|అక్కర్లే|రాకూడదు)|'
 r'(?:మళ్ళీ|మళ్లీ) (?:నాకు |మాకు )?వద్ద|'
 r'\b(?:do not|don.?t|never|stop) (?:ever )?(?:call|phone|contact|ring|disturb|these calls)|'
 r'(?:remove|delete|take) (?:my |our |this |the )?(?:phone )?(?:number|contact|me|us)\b|'
 r'\b(?:opt ?(?:me )?out|unsubscribe|no more (?:phone )?calls|no further contact)|'
 r'(?:call|phone|malli).{0,20}(?:cheyy?(?:od+u|akandi|aku\b|avaddu|addu)|vaddu)')
AUDIO=re.compile(
 r'(?:విని?ప(?:ించ|డ|ించ|ిస్త)|వినబడ|అర్థం |అర్ధం |క్లియర్|లైన్|సిగ్నల్|నెట్వర్క్).{0,15}(?:లే|కాలే|బాలే|అవ్వలే|కట్)|'
 r'(?:లైన్|సౌండ్|వాయిస్|మధ్యలో).{0,15}కట్|వినలేదు|వచ్చి పోతోంది|నాయిస్|రిపీట్|మ[ళల]్[ళల][ిీ] చెప|మరొ[కక్]క?సారి చెప|'
 r'repeat|say (?:that|it) (?:again|once)|(?:can.?t|cannot|didn.?t|couldn.?t) hear|breaking up|vinapadaledu')
NO=re.compile(
 r'(?:ఆసక్తి|ఇంట[్రెరసు్]*టు?|ఇష్టం|అవసరం|అవసరమే|కావడం).{0,12}లే|'
 r'వద్దు|వద్దండి|వద్దులే|వొద్ద|ొద్ద[ుండ]|ఒద్ద|అక్కర్లే|అక్కరలే|కావద్ద|నచ్చలేద|పనికి?రా[వద]|సెట్ అవ్వద|తీసుకోము|'
 r'నో (?:ఇంట|థా|థ్య|సార్)|నాట్ ఇంట|కాల్ బ్యాక్ వద్ద|'
 r'\b(?:not (?:(?:really|very|that|at all) )?interested|no (?:interest|need|thanks|thank you)|no callback|not for (?:me|us)|'
 r'(?:don.?t|do not) (?:need|want|require)|not looking for|interest led(?:u|hu|huu)?|vaddu|oddu|akkarledu|avasaram ledu)\b|'
 r'చేయించుకో(?:ము|మండ|ను|నండ)|చేయించుకోవద్ద|చేయించుకోలే|తీసుకో(?:మండ|ను|నండ)')
HESITATE=re.compile(
 r'ఆలోచి|ఆగండి|చూస్తా|చూసి చె|చూడాలి|చూద్దాం|అడిగ[ిే]|అడగాలి|చెప్తాను|చెప్తా(?:$| )|బట్టి ఉంటుంది|నిర్ణయ|డిసైడ్ కాలే|తెలి[యీ]దు|బహుశా|ఏమో|కావొచ్చు|కావచ్చు|ఉండొచ్చు|కావాలేమో|'
 r'(?:ఆసక్తి|ఇంటరెస్ట్|ఇంట్రెస్ట్|అవసరం) (?:ఉంటే|ఉందో|ఉన్నా(?:$| )|వస్తే)|ఒప్పుకుంటే|అయితేనే|అవునా(?:$| )|'
 r'(?:నేనే|మేమే|తర్వాత|మేము).{0,15}(?:ఫోన్|కాల్) చేస్తా|'
 r'\b(?:maybe|might|possibly|not sure|not decided|i will call|i.ll call|if i|if we|if interested|only if|think about|think it over|let me|have to check|still deciding|i need to ask|teliyadu|alochinchi)\b')
CALLBACK=re.compile(
 r'(?:కాల్|ఫోన్|call|phone).{0,11}(?:చేయండి|చెయ్యండి|చేయగలరా|చేస్తారా|చేయించ|చేయమని|చెయ్యమని|ఇవ్వండి|ఇవ్వగలరా|పెట్టండి|బ్యాక్|cheyy?andi)|'
 r'తిరిగి ఫోన్|మ[ళల]్[ళల]ీ మాట్లా[డడ]|'
 r'(?:మనిషి|టీమ్|టీం|ఓనర్|మేనేజర్|బాస్|సార్|డైరెక్టర్|పర్సన్|మీ వాళ్ళు|మీ వాళ్ల|మీ వాళ్ళ).{0,24}(?:మాట్లాడ|కనెక్ట్|కలుప|కలప|ఇవ్వం|ఫోన్ చేయించ)|'
 r'\b(?:call me|call back|callback|call (?:later|tomorrow)|phone me|ring me|put me through|speak (?:with|to) |talk (?:to|with) |connect me|malli cheyy?andi)')
BUSY=re.compile(
 r'మాట్లాడ(?:టం|డం|టానికి|డానికి)? (?:అస్సలు )?కుదరద|'
 r'బిజీ|డ్రైవింగ్|మీటింగ్|మీటింగు|పనిలో ఉన్న|మాట్లాడలే|టై[ంమ్]+ (?:లే|కుదర)|ఇప్పుడు.{0,12}(?:ఫ్రీ.{0,5}లే|వీలు లే|కుదర|మాట్లాడ.{0,8}కుదర)|వీలు కా|'
 r'\b(?:busy|driving|in a meeting|cant talk|can.?t (?:speak|talk)|cannot (?:speak|talk)|not free|bad time|ippudu kudaradu)\b')
QUESTION=re.compile(
 r'గలరా|గలదా|స్తుందా|తుందా|చెప్తారా|చేస్తుందా|జవాబిస్తుందా|మాట్లాడుతుందా|'
 r'ఎంత|ఎన్ని|ధర|ఏం (?:చే|సే|ఉప|లాభ|కావాలి|సౌకర్య)|ఏమి (?:చే|ఉప)|ఏమేం|ఏంటి|ఏమిటి|ఏ సేవ|ఏ కంపెనీ|ఏఐతో మాట్లా|ఎలా|ఎందుకు|ఎవరు|ఎవరండి|ఎక్కడ|ఏముంది|'
 r'(?:చేస్త|చూపిస్త|చెప్త|ఇస్త|పెడత|చేయగల|చూపించగల|ఇవ్వగల|పంపగల)ారా|ఉందా|అవుతుందా|ఉంటుందా|కావాలా|వస్తుందా|కనిపిస్తుందా|తీసుకుంటుందా|వచ్చా|మీరేం|తీసుకుంటాయా|వివరిస్తారా|చేస్తారు|ఉపయోగం ఏ|పనిచేస్తుందా|'
 r'[?]|\b(?:how|what|why|which|who|when|where|do you|are you|can you|will it|does it|cost|price|entha|ela|evaru)\b')
PERMISSION=re.compile(r'చెప్పం|చెప్పు|చెపండి|చెప్పొచ్చు|చెప్పవచ్చు|మాట్లాడండి|మాట్లాడొచ్చు|వింటున్నా|వినిపి[సంచ]|వినబడుతో|go ahead|tell me|i can hear|i am listening|chepp?andi|maatladandi|vinipis')
INTEREST=re.compile(
 r'(?:ఇంట[్రెరసు్]*ట్|అవసరం)(?: అయితే|గా|గానే)? ?(?:ఉంది|ఉందం|ఉన్నది|వుంది|వుందం|వున్నది)|'
 r'(?:ఆసక్తి|ఆశక్తి|ఇంట[్రెరస్]*టు?|interest)(?: అయితే|గా|గా నే|గానే)? ?(?:ఉంది|ఉందం|ఉన్నా[మను]|వుంది|వుందం|వున్నది|ఉన్నది|[uv]ndi|vundi|undandi)|'
 r'ఆసక్తుంది|ఇంట[్రెరస్]*టెడ్|(?:చే[సద]ే?ద్దా|చేద్దా|చేయిద్దా|మొదలు ?పెడదా|ముందుకు వెళ్దా|తీసుకోవాలి|తీసుకుంటా|చేయించు?కో|చేయించాలి|చేయించుకుంటా)|'
 r'కావాల(?:ి|ండ|నుకుంట|నుంది)|అవసరమ?[ ంమ]?(?:ఉంద|వుంద)|'
 r'\b(?:interested|cheddam|kaavaali|kaavali|kavali|lets do this|i would like (?:a|this)|we need this)\b')
AFFIRM=re.compile(r'^(?:(?:ఆ|హా|అండి|ఎస్|సరే) )?(?:అవున(?:ు|ండ[ిీ])?|avunu|avunandi|yes|యెస్|యస్)(?: |$)')

def classify(raw,stage):
 t=norm(raw)
 if not t:return 'silence'
 rows,vector,postings=trained()
 t0=POLITE.sub('',t) or t
 key=rows.get(t,rows.get(t0))
 opening=stage in ('open','allow')
 timing=stage in ('asktime','repeat_time')
 if STOP.search(t) or key=='dnc':return 'dnc'
 if key=='permission':return 'yes' if opening else 'unclear'
 if key and (not timing or key!='yes'):return key
 if AUDIO.search(t):return 'unclear'
 if re.search(r'ఉందో లేదో|ఐడియా లే|అని చెప్పలే|అని అనలే|అనలేదు|అనలేను|didn.?t say|never said',t):return 'unclear'
 if NO.search(t):return 'no'
 question=bool(QUESTION.search(t))
 if question and re.search(r'కస్టమర్|వాళ్ళు|వాళ్లు|customer|అడిగితే|(?:బిజీ|busy|అందుబాటులో లే|నేను లేన).*(?:ఉంటే|ఉన్నప్పుడు|ఎత్త|కాల్స్)|when .{0,12}busy',t):return 'question'
 if HESITATE.search(t):return 'unclear'
 if re.search(r'(?:ఉంటే|వస్తే|కుదిరితే|ఒప్పుకుంటే|నచ్చితే|చూశాక|వీలైతే|అయితేనే)(?: |$)|\bif (?:possible|they|that|the)\b',t) and not question:
  return 'request' if CALLBACK.search(t) and re.search(r'కుదిరితే|వీలైతే|if possible',t) else 'unclear'
 if re.search(r'(?:మా|నా) (?:ఓనర్|మేనేజర్|బాస్|పార్ట్నర్|టీమ్|వాళ్ల|వాళ్ళ).{0,14}మాట్లాడాలి',t):return 'unclear'
 if opening and PERMISSION.search(t) and re.search('త్వరగా|తొందరగా|క్లుప్తంగా',t) and not question:return 'yes'
 callback=bool(CALLBACK.search(t))
 qualified=bool(INTEREST.search(t))
 if callback:
  if not timing and not opening and (qualified or AFFIRM.search(t)) and not re.search(r'కానీ|కాని |గానీ|\bbut\b',t):return 'yes'
  return 'request'
 if BUSY.search(t):return 'busy'
 if re.search(r'కానీ|కాని |గానీ|\bbut\b',t):return 'unclear'
 if question or re.search(r'వెబ్ ?సైట్ (ఉంది|వుంది)|ఇప్పటికే .*సైట్|ఆల్రెడీ .*ఉంది|already have a',t) and not qualified:return 'question'
 if PERMISSION.search(t) and not qualified:return 'yes' if opening else 'unclear'
 if timing:return None
 if re.search(r'(?:ఆసక్తి|ఇంట్రెస్ట్|ఇంటరెస్ట్|కావా|అవసర| ఉం|యితే|ంటే|ఉండే|అయినా|[.]$)$',t0):return 'unclear'
 if qualified:return 'yes'
 if re.search(r'(?:^| )(?:లేదు|లేదండి|కాదు|no|లేదు అండి|నో థాంక్స్)(?:$| )',t0) and not re.search(r'(?:వెబ్ ?సైట్|షాప్|సైట్|డబ్బు|బిజినెస్) లే',t):return 'no'
 if stage in ('offer','confirm','open','allow'):
  from te_topics import topic
  if topic(t):return 'question'
 key=nearest(t0,vector,postings)
 if key=='permission':return 'yes' if opening else 'unclear'
 return key
if __name__=='__main__':fit()
