import sys,os,subprocess
from pathlib import Path
root=Path(__file__).resolve().parent
lib=root/'cuda36'
sys.path.insert(0,str(lib))
handles=[]
for f in [lib/'llama_cpp/lib',*(lib/'nvidia').glob('*/bin'),*(root/'cuda-libs/nvidia').glob('*/bin'), root/'cuda-bin']:
 if f.is_dir():
  handles.append(os.add_dll_directory(str(f)))
  os.environ['PATH']=str(f)+os.pathsep+os.environ['PATH']
def layers():
 try:
  amount=int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.free','--format=csv,noheader,nounits'],creationflags=0x08000000,timeout=5).splitlines()[0])
  return 37 if amount>=2700 else max(0,min(36,(amount-400)//63))
 except Exception:return 0




