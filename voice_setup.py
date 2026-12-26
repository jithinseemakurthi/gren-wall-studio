"""Interactive enrollment, exclusively on the built-in laptop microphone."""
import base64,io,time,threading,os
import numpy as np,soundfile as sf
from personal_tone import Profile,VoiceError,speech_sample,FILE,PENDING
from voice_lines import LINES

def record(stop,progress):
    import sounddevice as sd,audio_health
    audio_health.require_isolated()
    hits=[(i,d) for i,d in enumerate(sd.query_devices()) if d['name'].lower().startswith('microphone array (realtek') and d['max_input_channels'] and sd.query_hostapis(d['hostapi'])['name']=='Windows WASAPI']
    if len(hits)!=1:raise VoiceError('Enable the Realtek microphone array in Windows and try again.')
    idx,device=hits[0]
    rate=int(device['default_samplerate'])
    parts=[]
    with sd.InputStream(device=idx,channels=1,samplerate=rate,dtype='float32') as stream:
        for i in range(200):
            if stop.is_set():raise InterruptedError()
            progress('Recording · '+str(20-i//10)+' seconds left')
            data,over=stream.read(rate//10)
            if over:raise VoiceError('Recording interrupted. Please try again.')
            parts.append(data[:,0].copy())
    return np.concatenate(parts),rate

def wav(clip):
    buf=io.BytesIO()
    sf.write(buf,*clip,format='WAV')
    return base64.b64encode(buf.getvalue()).decode()

class Setup:
    def __init__(self,app):
        self.app=app
        self.draft=None
        self.message=''
        self.task=''
        self.stop=threading.Event()
        self.version=0
        self.pending=False
        self.count=0
        self.total=len(LINES)
    def mark(self,phase):
        # No audio, user details or speaker vectors in the restart guard.
        path=self.app.voice.root/'voice-setup.active'
        if phase:
            path.write_text(str(os.getpid())+' '+phase,'ascii')
        else:path.unlink(missing_ok=True)
    def status(self):
        return dict(saved=bool(getattr(self.app.voice,'personal',None)),draft=self.draft is not None,task=self.task,message=self.message,version=self.version,
                    stored=self.pending,done=self.count,total=self.total)
    def resume(self):
        s=self.app
        if not (s.voice.root/PENDING).exists():
            self.mark('')
            return False
        self.pending=True
        try:self.draft=Profile.load(s.voice.root,pending=True)
        except Exception:
            self.message='Could not restore the saved voice. Check your Windows account or record again.'
            return False
        self.start('voiceSave')
        return True
    def handle(self,d):
        op=d['op']
        s=self.app
        if op=='voiceCancel':
            # Closing the recorder never cancels a committed save.
            if self.pending and not d.get('discard'):return 200,{}
            self.stop.set()
            if self.pending:
                (s.voice.root/PENDING).unlink(missing_ok=True)
                self.pending=False
            self.draft=None
            if not self.task:
                self.message=''
                if getattr(s,'voice',None):self.mark('')
            return 200,{}
        if not s.ai or s.busy or s.in_demo or s.pending or s.prefetching:return 409,{}
        if op=='voiceListen':
            profile=self.draft if d.get('draft') else s.voice.personal
            if not profile or 'open' not in profile.clips:return 409,{}
            return 200,dict(audio=wav(profile.clips['open']))
        if op=='voiceRemove':
            if s.profile=='personal':
                code,info=s.handle(dict(op='voiceStyle',style='warm',token=s.token))
                if code!=200:return code,info
            (s.voice.root/PENDING).unlink(missing_ok=True)
            (s.voice.root/FILE).unlink(missing_ok=True)
            self.pending=False
            s.voice.personal=self.draft=None
            s.voice.clips.pop('personal',None)
            s.result=None
            self.version+=1
            self.message='Voice profile removed.'
            self.mark('')
            return 200,{}
        if op=='voiceRecord':
            if d.get('own') is not True or not s.vad:return 400,{}
            if self.pending:return 409,{}
            self.draft=None
        elif op!='voiceSave' or not self.draft:return 409,{}
        if op=='voiceSave':
            try:self.draft.save_reference()
            except Exception:
                self.message='Voice could not be saved. Keep the preview open and try again.'
                return 507,{}
            self.pending=True
        self.start(op)
        return 200,dict(stored=self.pending)
    def start(self,op):
        s=self.app
        self.mark(op)
        self.task=op
        self.count=0
        self.total=len(LINES)
        if op=='voiceSave' and self.draft:
            self.total+=len(self.draft.carriers(s.voice))
        self.stop.clear()
        s.busy=True
        self.update('Opening Realtek microphone…' if op=='voiceRecord' else 'Preparing your voice…')
        threading.Thread(target=self.run,args=(op,),daemon=True).start()
    def update(self,msg):
        self.message=self.app.state=msg
    def run(self,op):
        s=self.app
        try:
            if op=='voiceRecord':
                raw,rate=record(self.stop,self.update)
                self.update('Making a local preview…')
                sample,style=speech_sample(raw,rate,s.vad)
                del raw
                profile=Profile.create(s.voice,sample,style)
                del sample
                profile.prepare(s.voice,'open')
                with s.lock:
                    if self.stop.is_set():raise InterruptedError()
                    self.draft=profile
                    self.message='Listen to the greeting before saving.'
            else:
                profile=self.draft
                for i,key in enumerate(LINES):
                    if self.stop.is_set():raise InterruptedError()
                    self.update('Preparing replies · '+str(i+1)+' / '+str(self.total))
                    profile.prepare(s.voice,key)
                    self.count=i+1
                def progress(i,n):
                    self.count=len(LINES)+i
                    self.update('Preparing new examples · '+str(self.count)+' / '+str(self.total))
                if self.total>len(LINES):
                    profile.prepare_phrases(s.voice,self.stop.is_set,progress)
                self.update('Finishing your voice profile…')
                if self.stop.is_set():raise InterruptedError()
                sealed=profile.seal(True)
                with s.lock:
                    if self.stop.is_set():raise InterruptedError()
                    profile.commit(sealed,True)
                    s.voice.personal=profile
                    s.voice.clips['personal']=profile.clips
                    self.version+=1
                    s.busy=False
                    code,_=s.handle(dict(op='voiceStyle',style='personal',token=s.token))
                    if code!=200:raise VoiceError('Voice saved. Retry preparation to select it for calls.')
                    (s.voice.root/PENDING).unlink(missing_ok=True)
                    self.pending=False
                    self.draft=None
                    self.message='My voice is selected for calls and new replies.'
        except InterruptedError:self.message='Setup cancelled.'
        except VoiceError as exc:self.message=str(exc)
        except Exception as exc:
            self.message=('Check Realtek microphone access and try again.' if 'Audio' in type(exc).__name__ else 'Voice setup failed. Please retry. ' +type(exc).__name__)
            if self.pending:self.message='Voice saved. Open My voice to retry preparation.'
        finally:
            with s.lock:
                self.task=''
                s.busy=False
                s.state='Qwen ready'
                self.mark('preview' if self.draft and not self.pending else '')

