"""Small supervised Telugu intent router. Off-topic matches defer to live Qwen."""
from pathlib import Path
from functools import lru_cache
import re, unicodedata
import numpy as np
from te_corpus import TOPICS

MODEL=Path(__file__).with_name('te_topics.npz')
SIGNALS = [(re.compile(pattern),name) for name,pattern in {
    'scope':r'హోస్టిం|జి ?ఎస్ ?టి|జీఎస్టీ|పన్ను|మెయింటెనెన్స్|మెయింటనెన్స్|ధరలో ఏమ|డొమై|డోమై|\b(gst|hosting|tax|taxes|maintenance|domain)\b',
    'identity':r'మనిషేనా|ఏఐ[యే ]?నా|మీరు రోబో|బాట్ వా|యంత్రం|మీ పేరేంటి|ఏ సంస్థ నుం|are you ((the |a )?robot|a bot|human|real|automated)',
    'privacy':r'రికార్డ|రికార్డు|ప్రైవసీ|నా డేటా|సేవ్ చేస్|store my (details|data)|my (details|data).*store|recording|privacy',
    'calls':r'కస్టమ.*(ఫోన్|కాల్).*(ఏఐ|రోబో|మాట్లాడు)|ఏఐ (కాల్|ఫోన్) వచ్చి|ai (answer|take|handle) (phone )?calls',
    'demo':r'డెమో|\bdemo\b',
    'location':r'లొకేషన్|అడ్ర[సస్]|మ్యాప్|చిరునామా|ఎక్కడ ఉందో|షాప్ ఎలా (కనిపి|వెతుకు)|location|directions|find (my|our) (shop|store)',
    'whatsapp':r'వాట్ ?సా?ప్|వాట్సాప్|వాట్సప్|whats ?app',
    'mobile':r'మొబైల్ (లో|ఫ్రెండ్లీ|వ్యూ)|ఫోన్లో|ఫోన్ లో (చూడ|కనిపి|ఓపెన్)|responsive|mobile friendly',
    'unknown':r'(సమాధానం|జవాబు|ఆన్సర్|ఏఐకి) (రాక|తెలియక|అర్థం కాక)|డౌట్ వస్తే|doesn.t know|cannot answer|wrong answer',
    'missed':r'మిస్డ్|బిజీగా ఉంటే|బిజీగా ఉన్నప్పుడు|ఎత్తకపోతే|షాప్ మూసి|లేనప్పుడు|ఎవరూ లేరు|missed calls|when i am busy|after (business )?hours',
    'handover':r'కాల్ ట్రాన్స్|కస్టమర్.*మాట్లాడా|కస్టమర్.*కలుపు|transfer calls',
    'changes':r'అప్డేట్|అప్డేట్స్|మార్చుకోవ|ఎడిట్|ఎడిటింగ్|నేనే.*(పెడ|యాడ్)|can i (edit|update|add)|update.*myself',
    'menu':r'మెనూ|మెను |ఫుడ్ ఆర్డర్|క్యాటరింగ్|టిఫిన్|catering|food menu|food order',
    'bakery':r'బేకర|బేకరీఅ|కే[కు]ల|కేక్|bakery|cakes?',
    'clinic':r'క్లినిక్|హాస్పిట|ఆసుపత్రి|డాక్టర్|పేషెం|పేషం|hospital|clinic|dentist|patient',
    'restaurant':r'రెస్టా?రెం|రెస్టారెం|హోటల్|టేబుల్ బుక|restaurant|cafe',
    'jewels':r'నగలు|నగల|బంగారం|జ్యువెల|జ్యూవెల|జువెల|jewel',
    'education':r'ట్యూషన్|కోచింగ్|స్కూల్|కాలేజీ|అడ్మిష|విద్యార్థ|school|tuition|college|education|student',
    'portfolio':r'ఫోటోగ్ర|ఫొటోగ్ర|ఫోటో స్టూడియో|ఫోటో ఆల్బం|పోర్ట్ ?ఫోలియో|photograph|portfolio|photo gallery',
    'salon':r'పార్లర్|సెలూన్|సలోన్|బ్యూటీ|salon|beauty|barber',
    'property':r'ప్రాపర్ట|ప్లాట్ల|రియల్ ఎస్టేట్|సైట్ విజిట్|real estate|property|apartment',
    'intake':r'ఏ(ం|మి|మేం) (కావాలి|పంపాలి|ఇవ్వాలి)|ఏ(?:మేం|యే)? (?:వివరాలు|డీటెయిల్స్|సమాచారం) (?:మేము )?(?:కావాలి|పంపాలి|ఇవ్వాలి|అందించాలి)|డాక్యుమెంట|what do (i|we) (send|provide)|what (do you need|details)',
    'booking':r'బుకింగ్|రిజర్వేషన్|అపాయింట్|అపాయింట్మెంట్|appointment|booking|reservation|పెంపుడు జంతు|పెట్ (కేర్|క్లినిక్)|ఫంక్షన్ హాల్|పెళ్ళి మండప|pet (care|grooming|clinic)|animal care|banquet|function hall',
}.items()]
def normalize(text):
    s=unicodedata.normalize('NFC',text.lower()).replace('\u200c','').replace('\u200d','')
    s=re.sub(r'వెబ్\s*సైటు?', 'వెబ్సైట',s)
    s=re.sub('ఏ ?ఐ్?','ఏఐ',s)
    return ' '.join(re.sub(r'[^a-zఀ-౿]+',' ',s).split())

def features(t):
    s=' '+t+' '
    return {s[i:i+n] for n in (3,4,5) for i in range(len(s)-n+1)}|{'w:'+x for x in t.split()}

def fit():
    from scipy.sparse import csr_matrix
    from scipy.linalg import solve
    from te_corpus import TURNS
    from te_response import samples
    rows={}
    from te_topic_training import SERVICE, REJECT
    for k,group in [*TOPICS.items(),*SERVICE.items()]:
        for x in group.split('|'):rows[normalize(x)]=k
    positives=len(rows)
    for k,group in [*samples.items(),*TURNS.items(),('other', REJECT)]:
        if k=='question':continue
        for x in group.strip().split('|'):rows.setdefault(normalize(x),'other')
    classes=sorted(set(rows.values()))
    vocab={};row=[];col=[]
    for i,x in enumerate(rows):
        for g in sorted(features(x)):
            row.append(i);col.append(vocab.setdefault(g,len(vocab)))
    X=csr_matrix((np.ones(len(row),dtype=np.float32),(row,col)),shape=(len(rows),len(vocab)))
    inv=np.sqrt(1+np.log((1+len(rows))/(1+np.asarray(X.sum(axis=0)).ravel())))
    X=X.multiply(inv).tocsr()
    X=X.multiply(1/np.maximum(.001,np.sqrt(X.multiply(X).sum(axis=1)))).tocsr()
    Y=np.eye(len(classes),dtype=np.float32)[[classes.index(y) for y in rows.values()]]
    K=(X@X.T).toarray()
    K.flat[::len(rows)+1]+=.19
    W=X.T@solve(K,Y,assume_a='pos')
    np.savez_compressed(MODEL,vocab=np.array(list(vocab)),classes=classes,w=W,scale=inv)
    print(positives,'service examples,',len(rows)-positives,'other examples,',len(classes)-1,'topics')

@lru_cache(None)
def load():
    with np.load(MODEL,allow_pickle=False) as pack:
        return dict(zip(pack['vocab'],range(len(pack['vocab'])))),pack['w'],pack['classes'].tolist(),pack['scale']

def topic(text):
    q=normalize(text)
    if not q:return ''
    if re.search(r'చేయక|చెయ్యక|ొద్దు|చేయద్ద|చేయవద్ద|(?:కాల్|ఫోన్) (చేయండి|చెయ్యండి)|వెళ్తాను|వర్షం|జోక్|బంగారం రేటు|రిఫండ్|\b(stop recording|do not call|call me|i am driving|maybe|gold price|joke|raining|discount code)\b',q):return ''
    if re.search(r'అవసరం లే|ఆసక్తి లే|అక్కర్లే|వద్ద|not interested|don t (need|want)|no thanks|హామీ|గ్యారంటీ|guarantee|refund|otp|పాస్వర్డ్|పాస్వర్డు',q):return ''
    for pattern,name in SIGNALS[:3]:
        if pattern.search(q):return name
    if re.search(r'వినిపించ|వినపడ|వద్దు|చేయక|ఆలోచి|చూద్దాం|cancel|unless|not interested|otp|పాస్వర్డ్|హామీ|గ్యారంటీ|guarantee|refund',q):return ''
    if re.search(r'ఎన్ని రోజుల|ఎంత (సమయం|టై[ంమ]|కాలం)|ఎప్పుడు రెడీ|ఎప్పటి.*రెడీ|ఎన్ని డేస్|how long|how many (working )?days|delivery time',q):return 'timeline'
    if re.search(r'ధరల.*(మార్చు|అప్డేట్)|మేమే పెడతా',q):return 'changes'
    if re.search(r'transfer .*call.*owner',q):return 'handover'
    if re.search(r'కొటేషన్|ఎస్టిమేట్|quotation|estimate|discount|డిస్కౌంట్',q):return 'estimate'
    if re.search(r'ధర|ఖర్చు|ఖరీదు|కాస్ట్|రేటు|బడ్జెట్|ఎంత తీసు|ఎంత అవు|ఎంత పడు|ఛార్జ్|చార్జీ|\b(price|cost|how much|budget|rate|charges)\b',q):return 'price'
    if re.search(r'స్టాటిక్.*డైనమిక్|డైనమిక్.*స్టాటిక్|static.*dynamic|dynamic.*static',q):return 'compare'
    for pattern,name in SIGNALS[3:]:
        if pattern.search(q):return name
    if re.search('ఇప్పటికే.*సైట్|సైట్ (ఉంది|వుంది)|already have|రీడిజైన్|redesign',q):return 'existing'
    if re.search(r'వెబ్సైట.*(దేని కోసం|లాభం)|why .*need a website',q):return 'web'
    if re.search(r'మీరు ఎవరు|ఎవరండి|ఏ కంపెనీ|are you (an )?(ai|bot)|who are you|ఏఐ నా',q):return 'identity'
    if re.search(r'మీరు ఏం చేస్తారు|మీరేం చేస్తారు|మీ సేవలు|what services|what do you do',q):return 'company'
    vocab,w,classes,scale=load()
    fs=features(q)
    ids=[vocab[g] for g in fs if g in vocab]
    if len(ids)<3 or len(ids)<.18*len(fs):return ''
    weights=scale[ids]
    score=weights@w[ids]/max(.01,np.linalg.norm(weights))
    a,b=np.argsort(score)[-2:]
    if classes[b]=='other' or score[b]<.29 or score[b]-score[a]<.105:return ''
    return classes[b]
if __name__=='__main__':fit()

