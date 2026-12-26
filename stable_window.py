import win32gui as gui,win32con as con,time
from pathlib import Path
def locate():
 windows=[]
 def add(hwnd,_):
  if gui.GetClassName(hwnd)=='Chrome_WidgetWin_1' and gui.GetWindowText(hwnd)=='Gren Wall Studio • Telugu Voice' and gui.IsWindowVisible(hwnd):windows.append(hwnd)
 gui.EnumWindows(add,None)
 return windows
def apply():
 if not (Path(__file__).parent/'GrenWall.ico').is_file():return
 icons=[gui.LoadImage(0,str(Path(__file__).parent/'GrenWall.ico'),con.IMAGE_ICON,k,k,con.LR_LOADFROMFILE) for k in [20,48]]
 for i in range(15):
  time.sleep(1)
  for hwnd in locate():
   for k,icon in enumerate(icons):
    gui.SendMessageTimeout(hwnd,con.WM_SETICON,k,icon,con.SMTO_ABORTIFHUNG,300)
def show():
 for h in locate():
  gui.ShowWindow(h,con.SW_RESTORE if gui.IsIconic(h) else con.SW_SHOW)
  try:gui.SetForegroundWindow(h)
  except Exception:gui.FlashWindow(h,True)
  return True
 return False
