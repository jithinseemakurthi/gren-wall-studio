import re,datetime as dt
def intent(t):
 t=' '.join(t.replace(chr(8204),'').strip(' .,!।?').lower().split())
 if re.search('ఇష్టం లేదు|వద్దులే|వొద్దండి|ఇంట్రెస్ట్ లే|ఇంటరెస్ట్ లే|ఆసక్తి లే|కావట్లేదు|కుదరదు|కాదండీ|సరే కాదు|వద్దండీ',t):return 'no'
 if re.search('తెలియద|చూడాలి|ఆలోచి|maybe|not sure|అర్థం కాలే|వినిపించ|వినపడ|ఏమన్నారు|ఎవరు|ఎవరండి',t):return 'unclear'
 if re.search('చేయకు|చేయకండి|చెయ్యకండి|చెయ్యకు|చేయొద్దు|మళ్ళీ వద్దు|ఫోన్ వద్దు|కాల్ వద్దు|do not call|stop calling|don.t call',t):return 'dnc'
 if re.search('వద్దు|వొద్దు|వద్దండి|వద్దండీ|కాదండి|లేదండి|లేదు|లేదండీ|కాదు|అక్కర్లే|ఆపండి|not interested|^no\\b|^stop\\b|నో థాంక్స్',t):return 'no'
 if re.search('ధర|ఖర్చు|ఎంత|రేటు|ప్రైస్|cost|price',t):return 'price'
 if re.search('బిజీ|వీలుకా|ఇప్పుడు కాదు|busy',t):return 'busy'
 if re.search('తిరిగి ఫోన్|కాల్ చేయండి|ఫోన్ చేయండి|కాల్ చెయ్యండి|call me|call back',t):return 'request'
 if re.search('ఎలా|వివరించ|ఏంటి|ఎలాగ|అంటే ఏమి|ఏమిటి|how does',t):return 'calls' if re.search('కాల్|ఫోన్|అసిస్టెంట్|ఏ ఐ',t) else 'more'
 if re.search('అవును|అవునండి|అవునండీ|అవ్ను|అవున్|చెప్పండి|చెప్పండీ|చెప్పు|చెపండి|చెప్పొచ్చు|చెప్పవచ్చు|చెప్పండమ్మా|చెప్పేయండి|మాట్లాడవచ్చు|మాట్లాడచ్చు|ఓకే అండి|సరే|ఓకే|ఓకె|మాట్లాడండి|మాట్లాడొచ్చు|ఆసక్తి ?[ఉవ]ం|ఆసక్తుంది|ఇంట్రెస్టు ఉంది|ఇంట్రెస్ట్ ?[ఉవ]ం|ఆసక్తి వుంది|ఇంటరెస్ట్ ఉంది|ఇంట్రెస్ట్ ఉంది|కావాలి|యెస్|^చెయ్యండి$|^ఎస్|yes|okay|^ok\\b|interested',t):return 'yes'
 if re.search('వెబ్|సైట్|సైటు',t):return 'more'
 if re.search('కాల్|అసిస్టెంట్',t):return 'calls'
 return 'unclear'
def slot(t):
 t=t.lower().translate(str.maketrans('౦౧౨౩౪౫౬౭౮౯','0123456789'))
 if re.search('లేదా|ఎప్పుడైనా|తరవాత|తర్వాత|మధ్యలో|నుంచి|మరుసటి|ఎల్లుండి|or |after|before',t):return ''
 tomorrow=bool(re.search('రేపు|రేపటి|tomorrow',t))
 today=bool(re.search('ఈరోజు|ఈ రోజు|ఇవాళ|today',t))
 am=bool(re.search('ఉదయ|పొద్దు|మార్నింగ్|morning|\\bam\\b',t))
 pm=bool(re.search('సాయంత్ర|సాయంకాల|మధ్యాహ్న|రాత్రి|ఈవెనింగ్|evening|afternoon|\\bpm\\b',t))
 if tomorrow==today or am==pm:return ''
 for key,val in [('ఒంటిగంట','1 గంట'),('రెండింటి','2 '),('మూడింటి','3 '),('నాలుగింటి','4 '),('ఐదింటి','5 '),('అయిదింటి','5 '),('ఆరింటి','6 '),('ఏడింటి','7 '),('ఎనిమిదింటి','8 '),('తొమ్మిదింటి','9 '),('పదింటి','10 '),('పదకొండింటి','11 '),('పన్నెండింటి','12 ')]:t=t.replace(key,val)
 for i,x in enumerate('ఒకటి రెండు మూడు నాలుగు ఐదు ఆరు ఏడు ఎనిమిది తొమ్మిది పది పదకొండు పన్నెండు'.split(),1):t=t.replace(x,' '+str(i)+' ')
 for k,v in [('ఒంటి','1'),('ఐదు','5'),('అయిదు','5'),('ఏడు','7'),('నాలుగింటి','4'),('మూడింటి','3'),('రెండింటి','2'),('ఐదింటి','5'),('ఆరింటి','6')]:t=t.replace(k,' '+v+' ')
 times=re.findall(r'(?<!\d)(1[0-2]|0?[1-9])(?::([0-5]\d))?(?!\d)',t)
 if len(times)!=1 or re.search('న్నర|పావు|నిమిష|అరగంట',t):return ''
 h,m=times[0];now=dt.datetime.now(dt.timezone(dt.timedelta(hours=5,minutes=30)))
 date=(now+dt.timedelta(days=int(tomorrow))).replace(hour=int(h)%12+12*int(pm),minute=int(m or 0),second=0,microsecond=0)
 return date.strftime('%d %b %Y, %I:%M %p IST') if date>now else ''
def chat(ask,save,say):
 def end(result):
  save(result);say('goodbye')
 for k in ('open','allow'):
  t,i=ask(k)
  if i=='dnc':return end('Do not call')
  if i in ('no','busy'):return end('Demo declined • no callback')
  if i=='yes':break
 else:return end('Permission unclear • no pitch')
 t,i=ask('offer')
 if i in ('price','more','calls'):t,i=ask(i)
 if i in ('unclear','silence','price','more','calls'):t,i=ask('confirm')
 if i=='dnc':return end('Do not call')
 if i=='no':return end('Not interested')
 if i not in ('yes','request'):return end('Interest unclear • needs review')
 status='Interested' if i=='yes' else 'Callback requested'
 save(status+' • time unconfirmed')
 if slot(t) and i=='request':return end(status+' • '+slot(t))
 prior=''
 for k in ('asktime','repeat_time'):
  t,i=ask(k)
  if i=='dnc':return end('Do not call')
  if i=='no':return end('Interested • callback declined' if status=='Interested' else 'Callback declined')
  if i=='busy':break
  stamp=slot(t)
  if not stamp and prior and t and not re.search('రేపు|ఈ రోజు|ఇవాళ|today|tomorrow',t) and re.fullmatch(r'(రేపు|ఈ రోజు|ఇవాళ|today|tomorrow)',prior.strip()):stamp=slot(prior+' '+t)
  if stamp:return end(('Interested • ' if status=='Interested' else '')+'Callback requested • '+stamp)
  prior=t
 return end(status+' • time unconfirmed, review')
