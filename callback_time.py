"""Conservative Telugu / English callback extraction in India Standard Time.

Only an explicitly dated, unambiguous future clock time is returned. Partial
answers live for this conversation only. The language model never chooses a
day or hour. No caller transcripts are stored in the trained vocabulary.
"""
import datetime as dt
import json
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

IST=dt.timezone(dt.timedelta(hours=5,minutes=30))
MONTHS="Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
def _now():
    return dt.datetime.now(IST)

@lru_cache(maxsize=1)
def _labels():
    path=Path(__file__).with_name('te_time.json')
    try:
        model=json.loads(path.read_text(encoding='utf-8-sig'))
        if model.get('version')==1:return model['spans']
    except (OSError,ValueError,KeyError):
        pass
    # The training file is local and deterministic. Damaged assets must
    # never make a caller wait for a network download.
    try:
        from te_time_training import teach
        return teach()['spans']
    except ImportError:
        return {}

DIGITS=str.maketrans('౦౧౨౩౪౫౬౭౮౯','0123456789')
DENY=re.compile(
    r'వద్ద|వొద్ద|ఒద్దు|వద్దం|చెయ్యొద్ద|చేయొద్ద|చేయకు|చేయక|చెయ్యక|చేయవద్ద|చేయద్ద|చెయ్యద్ద|'
    r'లేద|కుదర|రాదు|వీలు కా|తొలగించ|తీసేయ|ఇష్టం లే|ఆసక్తి లే|కావద్ద|అక్కరలే|అక్కర్లే|కాదండి|'
    r'\b(?:do not|dont|don.t|stop|cancel|not interested|no thanks|never|vaddu|oddu|ledu|cheyoddu|cheyakandi)\b')
UNSURE=re.compile(
    r'[?？/\\~–—-]|ఎప్పుడైనా|తరవాత|తర్వాత|తరువాత|మధ్యలో|నుండి|నుంచి|లోపు|కల్లా|జామున|'
    r'సుమారు|దాదాపు|ఎప్పుడో|లేకపోతే|గానీ|కానీ|లేకుంటే|ఎంత|ఎప్పుడు|డౌట్|అనుకుంట|తెలియదు|'
    r'అవుతుందా|చేస్తారా|చేయగలరా|ఉంటుందా|అయినా|వీలైతే|అప్పట్లో|సరిగ్గా విన|ఏమో|ఒకవేళ|'
    r'\b(?:or|between|before|past due|about|sometime|around|approximately|later|maybe|possibly|perhaps|'
    r'next|last|instead of|unless|by|until|preferably|from|can you|would you|could you|possible|if)\b')
CORRECTION=re.compile(r'(?<!\S)(?:కాదు|సారీ|సరి చేసుకుంటా|sorry|i mean|actually|kaadu)(?!\S)')
HOUR_END={'గంట','గంటకి','గంటకు','గంటలకు','గంటలకి','గంటలకే','గంటలకీ','గంటలప్పుడు','గంటల','గంటకే','గంటల్ని','gantalaki','gantalaku','ki','కు','కి','కే','oclock','oclockకి'}
# Ignore only words that do not change the requested time. Unknown numbers,
# phrases or qualifiers trigger a clarification instead of a guess.
FILLERS=set("""ఇంక సరే సరేనండి హా ఓకే ఓకె అవును అవునండి అవునూ అవును చెప్పండి అవునండీ అండి అండీ లే సార్ సారూ మేడం
గారు ప్లీజ్ దయచేసి నాకు మాకు మీరు మీ నన్ను మా ఫోన్ ఫోన్స్ కాల్ కాలు కాల్ ఫోను ఫోనూ చెయ్యండి చేయండి చెయండి చేయి చేయించండి
చేయండి చైయండి చెయ్యి చెయ్ చేయడి చేయండీ చెయ్యండీ ఇవ్వండి పెట్టండి పెట్టండీ పెట్టు మాట్లాడండి మళ్లీ మళ్ళీ తిరిగి బ్యాక్ బాక్
అప్పుడు చేయగలరు చేయచ్చు మీరు చెప్పిన ఐతే అయితే కరెక్ట్ సరిగ్గా ఫిక్స్ ఖచ్చితంగా అందుబాటులో ఉంటాను వుంటాను ఫ్రీ ఉంది ఉంటుంది
ఉందండి వుంది ఉంది ఆసక్తి ఇంట్రెస్ట్ ఇంటరెస్ట్ నాకూ నేనూ టీమ్ వాళ్ళు వాళ్లు నుంచి గనుక ఎట్ టైమ్ టైం లో నెంబర్ మీద
ఇంట్రెస్టెడ్ వెబ్సైట్ కావాలి కావాలండి వెబ్ సైట్ అసిస్టెంట్ ఏఐ అవసరం చేయించాలి ఇష్టం బాగుంటుంది బాగుంటుందండి చేయవచ్చు
రండి ఫోన్లో స్ ఆ ఔను యెస్ దీని ఒకసారి చేసేయండి కలవండి కలవచ్చు మళ్ళా సౌకర్యం వీలవుతుంది కుదురుతుంది బాగుంది ఓకేనండి
మాట్లాడదాం మాట్లాడుకుందాం మాట్లాడతాను చేస్తే చెయ్యండి చాలు చేయొచ్చు పెట్టండి చేయవచ్చు చేసుకోండి చేసుకోవచ్చు వీలు ఫ్రీగా ఉంటా వుంటా ప్రాబ్లం నాకు సరిపోతుంది
is yes okay ok please call me back at exactly sharp on the give a ring us sir madam thanks thank you
works that for fine my interested i we are free can make it then number business and yes sure available
phone do from website want need im iam callback team get in touch interested discuss details
andii andi sare naku naaku malli malli maaku maku avunu cheyandi cheyyandi cheyandhi phone cheyyi""".split())|HOUR_END

@dataclass
class _Parts:
    day:int|None=None
    hour:int|None=None
    minute:int=0
    period:str=''
    clear:bool=False
    def any(self):
        return self.day is not None or self.hour is not None or bool(self.period)

def _clean(text):
    text=unicodedata.normalize('NFC',str(text)).lower().translate(DIGITS)
    # A duplicated vowel onset on "ayidu" from the local Telugu recognizer.
    text=re.sub(r'(?<!\S)అయఐదు(?=\s+గంట)','ఐదు',text)
    text=text.replace('\u200c','').replace('\u200d','').replace('’',"'")
    text=re.sub(r'\b(?:i am|i.m|iam) (interested|free|available)\b',r'\1',text)
    text=re.sub(r"\bo[' ]clock\b",'oclock',text)
    text=re.sub(r'(?<![a-z])([ap])\.\s*m\.?',r'\1m',text)
    text=re.sub(r'(?<=\d)\s*:\s*(?=\d)',':',text)
    text=re.sub(r'(?<=\d)\.(?=\d{2}(?:\D|$))',':',text)
    text=re.sub(r'(?<=\d)(?=[a-zఀ-౿])|(?<=[a-zఀ-౿])(?=\d)',' ',text)
    text=re.sub(r'[,!।;…]+|(?<!\d)\.(?!\d)|\.$',' ',text)
    # A caller may request a time, then immediately ask us to confirm it.
    # Only strip this exact closing question after an explicit call request.
    text=re.sub(r'((?:కాల్|ఫోన్)\s+చే(?:య|య్య)ండి)\s+ఎప్పుడు\s+(?:(?:కాల్|ఫోన్)\s+)?చేస్తారు\s*\??\s*$',r'\1',text)
    return ' '.join(text.split())

def _spans(text):
    words=text.split()
    labels=_labels()
    pos=0
    while pos<len(words):
        word=words[pos]
        if re.search(r'[0-9]',word):
            m=re.fullmatch(r'([01]?\d|2[0-3])(?::([0-5]\d))?',word)
            if not m:
                yield 'invalid'
                return
            hour=int(m[1])
            if hour==0 or hour>12:
                if m[2] is None:
                    yield 'invalid'
                    return
                yield 'Ppm' if hour>=12 else 'Pam'
                hour=(hour%12 or 12)
            yield 'H'+str(hour)
            if m[2] is not None:yield 'M'+str(int(m[2]))
            pos+=1
            continue
        for length in range(min(5,len(words)-pos),0,-1):
            label=labels.get(' '.join(words[pos:pos+length]))
            if label:
                yield label
                pos+=length
                break
        else:
            if word not in FILLERS:
                yield 'invalid'
                return
            pos+=1

def _extract(text):
    text=_clean(text)
    if not text:return _Parts()
    if len(text)>600 or DENY.search(text) or UNSURE.search(text):return None
    corrected=CORRECTION.split(text)
    if len(corrected)>2:return None
    correction=len(corrected)==2
    if correction:
        before=corrected[0].strip()
        text=corrected[-1].strip()
        if not text:return None
        # A correction such as "tomorrow evening five, sorry six" may keep
        # the explicitly spoken date and period, but only one previous time.
        prior=_extract(before) if before else None
        if before and (prior is None or not prior.any()):return None
    parts=_Parts(clear=correction)
    seen_minutes=False
    for label in _spans(text):
        if label=='invalid':return None
        if label.startswith('D'):
            if parts.day is not None:return None
            parts.day=int(label[1:])
        elif label.startswith('P'):
            p=label[1:]
            if not parts.period:parts.period=p
            elif {parts.period,p}=={'am','morning'}:parts.period='morning'
            elif 'pm' in (parts.period,p) and {parts.period,p} & {'afternoon','evening','night'}:
                parts.period=p if p!='pm' else parts.period
            else:return None
        elif label[0] in ('H','T','N'):
            if parts.hour is not None:return None
            parts.hour=int(label[1:])
            if label.startswith('T'):
                if seen_minutes:return None
                parts.minute=30
                seen_minutes=True
            if label.startswith('N'):
                if parts.period:return None
                parts.period='pm'
        elif label[0] in ('M','B'):
            if seen_minutes:return None
            before_minutes=label[0]=='B'
            if (parts.hour is None)!=before_minutes:return None
            parts.minute=int(label[1:])
            seen_minutes=True
        else:return None
    if seen_minutes and parts.hour is None:return None
    if correction:
        if not parts.any():return None
        if prior and parts.hour is not None and parts.day is None:
            parts.day=prior.day
            if not parts.period:parts.period=prior.period
    return parts

def _future(day,hour,minute,period):
    if day is None or hour is None or not period:return ''
    if not 1<=hour<=12 or not 0<=minute<60:return ''
    # Do not interpret implausible combinations such as "evening at 11"
    # as a confirmed callback. Ask for a fresh complete time instead.
    if period=='morning' and hour==12:return ''
    if period=='afternoon' and hour not in (12,1,2,3,4,5):return ''
    if period=='evening' and hour not in (3,4,5,6,7,8,9):return ''
    if period=='night' and hour not in (6,7,8,9,10,11):return ''
    if period not in ('am','pm','morning','afternoon','evening','night'):return ''
    is_pm=period in ('pm','afternoon','evening','night')
    h=hour%12+12*is_pm
    now=_now()
    candidate=(now+dt.timedelta(days=day)).replace(hour=h,minute=minute,second=0,microsecond=0)
    if candidate<=now:return ''
    return f"{candidate.day:02d} {MONTHS[candidate.month-1]} {candidate.year:04d}, {hour:02d}:{minute:02d} {'PM' if is_pm else 'AM'} IST"

def slot(text):
    """Return 'DD Mon YYYY, HH:MM AM/PM IST' or the empty string."""
    value=_extract(text)
    if not value:return ''
    return _future(value.day,value.hour,value.minute,value.period)

class CallbackTime:
    """Combine explicit day, period and time in either order, within one call."""
    def __init__(self,parse=slot):
        self.parse=parse
        self._reset()
    def _reset(self):
        self.day=''
        self.hour=''
        self.period=''
        self._spoken_on=None

    def resolve(self,text):
        current=_now().date()
        if self._spoken_on and current!=self._spoken_on:self._reset()
        parts=_extract(text)
        if parts is None:
            self._reset()
            return ''
        if not parts.any():return ''
        if parts.clear:self._reset()
        self._spoken_on=current
        if parts.day is not None:
            if self.day and self.day!=str(parts.day):
                self._reset()
                self._spoken_on=current
            self.day=str(parts.day)
        if parts.hour is not None:self.hour=f'{parts.hour}:{parts.minute:02d}'
        if parts.period:self.period=parts.period
        if not (self.day and self.hour and self.period):return ''
        h,m=map(int,self.hour.split(':'))
        result=_future(int(self.day),h,m,self.period)
        if self.parse is not slot and result:
            # Preserve compatibility with injected downstream validators.
            date=('today','tomorrow','day after tomorrow')[int(self.day)]
            result=self.parse(f'{date} {self.hour} {self.period}')
        self._reset()
        return result

    def retry_prompt(self):
        if self.hour and not self.day:return 'whichday'
        if self.hour and self.day and not self.period:return 'whichperiod'
        if self.day and not self.hour:return 'whichhour'
        return 'repeat_time'

