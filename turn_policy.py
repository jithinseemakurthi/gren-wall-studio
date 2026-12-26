"""Shared conversational stages for outbound and consented handoff calls."""
import re
from callback_time import CallbackTime
from te_topics import topic

def conversation(listen,cue,answer,slot,cancel,result,*,handoff=False,interrupted=lambda:False):
    timing=CallbackTime(slot)
    interest=False
    stage='offer' if handoff else 'open'
    retries=questions=0
    asked_for_callback=False
    previous_topic=''
    def ask_time(first=False):
        prompt=timing.retry_prompt()
        cue('webtime' if first and prompt=='repeat_time' else prompt)
    if handoff:
        cue('website')
        cue('services')
        cue('askinterest')
    else:
        result[0]='Permission unclear • no pitch'
        cue('open')
    for _ in range(15):
        if cancel.is_set():raise InterruptedError()
        cut=interrupted()
        text,kind=listen(stage)
        if cancel.is_set():raise InterruptedError()
        t=text.lower().replace('\u200c','').strip(' .,!?।')
        if kind=='dnc':
            result[0]='Do not call'
            return
        if kind=='no':
            if stage=='open':result[0]='Call declined • no callback'
            elif stage=='asktime':result[0]=('Interested • callback declined' if interest else 'Callback declined')
            elif asked_for_callback:result[0]='Callback declined • interest unclear'
            else:result[0]='Not interested'
            return
        if kind=='busy':
            if not interest:result[0]='Busy • needs review'
            return
        if re.search('కొంచెం ఆగ|ఒక్క నిమిషం ఆగ|ఒక్క క్షణం|వెయిట్ చేయ|ఒక్క సెకన్|please wait|hold on|one moment',t):
            if retries>=2:return
            retries+=1
            cue('wait')
            continue
        if stage=='open':
            if kind=='request':
                stage='asktime'
                result[0]='Callback requested • time unconfirmed'
                when=timing.resolve(text)
                if when:
                    result[0]='Callback requested • '+when
                    return
                ask_time(True)
                continue
            if kind=='yes':
                stage='offer'
                retries=0
                result[0]='Interest unclear • needs review'
                if cut:cue('identity')
                cue('services')
                cue('askinterest')
                continue
            if retries>=2:return
            retries+=1
            if kind=='question':
                if topic(t)=='identity':cue('identity')
                else:cue('company')
            elif cut:cue('identity')
            if not t and retries==1:cue('stillthere')
            else:cue('allow')
            continue
        # 'Yes' to 'Do you want a call from the team?' is a callback
        # request, not confirmation of interest in a specific service.
        if kind=='yes' and stage=='offer' and not asked_for_callback:interest=True
        prefix='Interested • ' if interest else ''
        when=timing.resolve(text) if stage=='asktime' or kind in ('request','yes') else slot(text)
        if when and (stage=='asktime' or kind in ('request','yes') or re.search('కాల్|ఫోన్',t)):
            result[0]=prefix+'Callback requested • '+when
            return
        if stage=='offer' and kind in ('yes','request'):
            stage='asktime'
            retries=0
            result[0]=('Interested' if interest else 'Callback requested')+' • time unconfirmed'
            ask_time(True)
            continue
        if kind in ('question','price','more','calls') and not (stage=='asktime' and re.search('గంట|రేపు|ఇవాళ|tomorrow|today',t)):
            questions+=1
            retries=0
            current=topic(t)
            reply=answer(text,'Answer the question directly in one short Telugu sentence. Do not add a question.')
            if interrupted():continue
            if stage=='asktime':ask_time()
            else:
                from voice_lines import LINES
                asked_for_callback=reply in (LINES['review'],LINES['notice'],LINES['human']) or current in ('demo','estimate')
                if asked_for_callback:cue('contact')
                elif questions==1:cue('ask_again')
                elif current and current==previous_topic:cue('understand')
                elif questions%2==0:cue('askservice')
                else:cue('askinterest')
                previous_topic=current
            continue
        if retries>=2:return
        retries+=1
        if stage=='asktime':ask_time()
        elif not t:cue('stillthere' if retries==1 else 'clarify')
        elif re.search('వినిపించ|వినపడ|రిపీట్|repeat|మళ్ళీ చెప్ప|మళ్లీ చెప్ప',t):
            asked_for_callback=False
            cue('services_again')
            cue('askinterest')
        elif re.search('చెప్పండి|వివరాలు|మరింత',t):
            asked_for_callback=False
            cue('asktype')
        elif re.search('ఆలోచి|చూద్దాం|చూసి చెప్తా|తెలియదు|అడిగి చెప్తా|maybe|not sure|think about',t):return
        else:
            asked_for_callback=False
            cue('clarify' if retries==1 else 'webagain')

