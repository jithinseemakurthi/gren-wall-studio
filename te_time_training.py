"""Train a small closed-vocabulary token normalizer from synthetic Telugu/English forms.

A misheard number can put a callback at the wrong time. The model stores
unambiguous span labels only. No nearest-neighbour guess is made for unseen
times. Rebuild locally using python te_time_training.py.
"""
from collections import Counter, defaultdict
from pathlib import Path
import json
import unicodedata

DAYS = {
    'D0':'ఈరోజు|ఈ రోజు|ఇవాళ|ఇవాళే|ఇవ్వాళ|ఇవాళ్ళ|ఇవాల|నేడు|ఈరోజే|ఈ రోజే|today|todays|ivala|ivaala|ee roju|eeroju|టుడే',
    'D1':'రేపు|రేపే|రేపటి|రేపటికి|రేపట్కి|రేపటి రోజు|tomorrow|tomorow|tomorro|tmrw|repu|repuu|rēpu|టుమారో|టుమార్రో',
    'D2':'ఎల్లుండి|ఎల్లుండే|ఎల్లుండి రోజు|ఎల్లుండికి|day after tomorrow|the day after tomorrow|ellundi|yellundi',
}
PERIODS = {
    'Pmorning':'ఉదయం|ఉదయము|ఉదయాన|ఉదయాన్నే|ఉదయాన్న|ఉదయానికీ|ఉదయానికి|పొద్దున|పొద్దున్న|పొద్దున్నే|పొద్దునే|పొద్దుగాల|పొద్దుట|పొద్దుటే|మార్నింగ్|మార్నింగ్ లో|మార్నింగు|మార్నింగ్ టైమ్ లో|morning|in the morning|podduna|poddunna|udayam|udhayam|udayanne',
    'Pafternoon':'మధ్యాహ్నం|మధ్యాహ్నము|మధ్యాహ్న|మధ్యానం|మద్యాహ్నం|మధ్యాన్నం|మధ్యాన|మధ్యాహ్నాన|మిట్టమధ్యాహ్నం|ఆఫ్టర్నూన్|ఆఫ్టర్ నూన్|afternoon|in the afternoon|madhyanam|madhyahanam',
    'Pevening':'సాయంత్రం|సాయంత్రము|సాయంత్రాన|సాయంత్రానికి|సాయంత్రానికే|సాయంత్రాన్నే|సాయంకాలం|సాయం కాలం|సాయంకాలము|సాయింకాలం|సాయంకాల|ఈవెనింగ్|ఈవినింగ్|ఈవెనింగు|ఈవెనింగ్ లో|ఈవెనింగ్ టైం|evening|in the evening|sayantram|saayantram|sayamtram|sayanthram|saayanthram',
    'Pnight':'రాత్రి|రాత్రికి|రాత్రిపూట|రాత్రివేళ|నైట్|నైటు|night|at night|ratri|raatri',
    'Pam':'am|ఏఎం|ఏ ఎం|ఏ ఎమ్|ఏఎమ్|a m',
    'Ppm':'pm|పీఎం|పి ఎం|పీ ఎం|పి ఎమ్|పీ ఎమ్|పి ఎం కి|p m|పిఎం|పీఎమ్',
    'N12':'noon|midday',
}
HOURS = [
  ('ఒకటి|ఒంటి|వన్|one|onṭi|onti','ఒంటికి|ఒంటిగంట|ఒంటింటి|ఒంటింటికి|ఒంటింటికే|ఒకటికి','ఒంటిన్నర|ఒకటిన్నర|ఒంటినర|ontinnara'),
  ('రెండు|టూ|two|rendu','రెండింటి|రెండింటికి|రెండింటకీ|రెండింటికే|rendintiki','రెండున్నర|రెండునర|rendunnara'),
  ('మూడు|త్రీ|three|moodu|mudu','మూడింటి|మూడింటికి|మూడింటికే|మూడికి|moodintiki','మూడున్నర|మూడునర|moodunnara'),
  ('నాలుగు|నాల్గు|ఫోర్|ఫోరు|four|nalugu','నాలుగింటి|నాలుగింటికి|నాలుగింటికే|నాల్గింటికి|nalugintiki','నాలుగున్నర|నాల్గున్నర|నాలుగునర|nalugunnara'),
  ('ఐదు|అయిదు|ఫైవ్|ఫైవు|five|aidu|ayidu','ఐదింటి|అయిదింటి|ఐదింటికి|అయిదింటికి|ఐదింటికే|అయిదింటికే|aidintiki|ayidintiki','ఐదున్నర|అయిదున్నర|ఐదునర|అయిదునర|aidunnara|ayidunnara'),
  ('ఆరు|సిక్స్|సిక్సు|six|aaru|aru','ఆరింటి|ఆరింటికి|ఆరింటికే|aarintiki','ఆరున్నర|ఆరునర|aarunnara'),
  ('ఏడు|సెవెన్|seven|edu|yedu','ఏడింటి|ఏడింటికి|ఏడింటికే|edintiki','ఏడున్నర|ఏడునర|edunnara'),
  ('ఎనిమిది|ఎనిమది|ఎయిట్|ఎయిటు|eight|enimidi','ఎనిమిదింటి|ఎనిమిదింటికి|ఎనిమిదింటికే|enimidintiki','ఎనిమిదిన్నర|ఎనిమిదినర|enimidinnara'),
  ('తొమ్మిది|తొమిది|నైన్|nine|tommidi','తొమ్మిదింటి|తొమ్మిదింటికి|తొమ్మిదింటికే|తొమిదింటికి|tommidintiki','తొమ్మిదిన్నర|తొమ్మిదినర|tommidinnara'),
  ('పది|టెన్|ten|padi','పదింటి|పదింటికి|పదింటికే|padintiki','పదిన్నర|పదినర|padinnara'),
  ('పదకొండు|పదకోండు|ఎలెవన్|ఇలెవన్|eleven|padakondu','పదకొండింటి|పదకొండింటికి|పదకొండింటికే|padakondintiki','పదకొండున్నర|పదకొండునర|padakondunnara'),
  ('పన్నెండు|పన్నెందు|ట్వెల్వ్|twelve|pannendu','పన్నెండింటి|పన్నెండింటికి|పన్నెండింటికే|pannendintiki','పన్నెండున్నర|పన్నెండునర|pannendunnara'),
]
MINUTES = {
    'M15':'పావు|పదిహేను నిమిషాలు|పదిహేను నిమిషాలకు|ఫిఫ్టీన్|fifteen',
    'M30':'అర|న్నర|ముప్పై|ముప్పై నిమిషాలకు|ముప్పై నిమిషాలు|థర్టీ|థర్టి|తర్టీ|thirty|నర',
    'M45':'ముప్పావు|నలభై ఐదు నిమిషాలు|నలభై ఐదు నిమిషాలకు|ఫార్టీ ఫైవ్|ఫోర్టీ ఫైవ్|forty five',
    'B15':'quarter past|a quarter past', 'B30':'half past',
}

def teach():
    counts=defaultdict(Counter)
    def add(label, values):
        for phrase in values.split('|'):
            x=' '.join(unicodedata.normalize('NFC',phrase).lower().split())
            if x:counts[x][label]+=1
    for group in (DAYS,PERIODS,MINUTES):
        for label,aliases in group.items():add(label,aliases)
    for hour,(roots,inflected,halves) in enumerate(HOURS,1):
        for label,aliases in [(f'H{hour}',roots),(f'H{hour}',inflected),(f'T{hour}',halves)]:
            add(label,aliases)
            for word in aliases.split('|'):
                if word.isascii():
                    if not word.endswith('ki'):add(label,word+'ki')
                elif not word.endswith(('కి','కీ','కే','టి')):
                    for postfix in ('కి','కు','కే'):add(label,word+postfix)
        for word in roots.split('|')[:2]:
            if not word.isascii():
                for suffix in ('గంటలకు','గంటలకి','గంటలకే','గంటకి','గంటకు'):
                    add(f'H{hour}',word+suffix)
    for label,aliases in MINUTES.items():
        for word in aliases.split('|'):
            if not word.isascii() and ' ' not in word:
                for suffix in ('కి','కు'):add(label,word+suffix)
    for label,aliases in PERIODS.items():
        if not label.startswith('P'):continue
        for word in aliases.split('|'):
            if not word.isascii() and ' ' not in word and not word.endswith(('లో','కి','కీ','కే')):
                add(label,word+'లో')
    # Maximum-likelihood phrase labels with exact support. Contradictory
    # aliases are discarded rather than silently resolving them as a time.
    accepted={span:entry.most_common(1)[0][0] for span,entry in counts.items() if len(entry)==1}
    return {'version':1,'spans':accepted,'conflicts':len(counts)-len(accepted)}

if __name__=='__main__':
    model=teach()
    path=Path(__file__).with_name('te_time.json')
    path.write_text(json.dumps(model,ensure_ascii=False,sort_keys=True,indent=1),encoding='utf8')
    print(len(model['spans']),'labelled time spans,',model['conflicts'],'conflicts')


