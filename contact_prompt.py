"""A local, short-lived confirmation for connected calls only."""
import threading

def show(app,target,live):
 stop=app.cancel
 def run():
  try:
   import tkinter as tk
   root=tk.Tk()
   root.title('Gren Wall • Confirm call')
   root.attributes('-topmost',True)
   root.configure(bg='#103d35')
   root.resizable(False,False)
   def valid():return not stop.is_set() and live() and not app.confirmed
   def accept():
    if valid():app.confirmed=True
    root.destroy()
   def decline():
    if valid():stop.set()
    root.destroy()
   root.protocol('WM_DELETE_WINDOW',decline)
   title=tk.Label(root,text='Check the contact',font=('Segoe UI',15,'bold'),bg='#103d35',fg='white')
   title.pack(pady=(18,6))
   tk.Label(root,text='Does Phone Link show the right person?\n'+str(target.get('name',''))[:42]+'  •  ending '+target['phone'][-4:]+'\nConfirm only if they agreed to AI assistance.\nQwen waits for pickup and PC audio.',font=('Segoe UI',11),bg='#103d35',fg='white',wraplength=390).pack(padx=22)
   row=tk.Frame(root,bg='#103d35')
   row.pack(pady=18)
   tk.Button(row,text='Stop Qwen',command=decline,padx=12,pady=7).pack(side='left',padx=5)
   tk.Button(row,text='Confirm contact',command=accept,padx=12,pady=7,bg='#cafa97').pack(side='left',padx=5)
   root.update_idletasks()
   root.geometry('+28+'+str(max(15,root.winfo_screenheight()-root.winfo_height()-105)))
   def tick():
    if not valid():root.destroy();return
    heading={'ringing':'Confirm before pickup','mobile':'Confirm to transfer to PC','connected':'Confirm to start Qwen'}.get(getattr(app,'confirm_phase',''),'Check the contact')
    if title['text']!=heading:title.configure(text=heading)
    root.after(120,tick)
   root.after(100,tick)
   root.mainloop()
  except Exception:
   from early_pickup import trace
   trace('Use Studio to confirm the contact')
 threading.Thread(target=run,daemon=True).start()

