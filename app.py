"""LIMIT desktop workbench; numerical jobs run outside the Tk event loop."""
import json, tkinter as tk, queue, threading, csv, copy, math
from tkinter import ttk, filedialog, messagebox, simpledialog
from limit import Model
from models import MODELS
from cli import analysis, inverse, export_csv

BG='#f5f7fa'; INK='#172a3a'; ACCENT='#176b87'; COLORS={'enclosed_pass':'#91cbb3','excluded':'#e7a3a1','unresolved':'#d7dce4'}
class App:
    def __init__(self,root):
        self.root=root; self.result=None; self.busy=False; self.events=queue.Queue(); self.buttons=[]; self.notes=''; self.last_model=None
        root.title('LIMIT | Engineering constraint workbench'); root.geometry('1280x850'); root.minsize(860,600); root.configure(bg=BG)
        style=ttk.Style(root); style.theme_use('clam'); style.configure('TFrame',background=BG); style.configure('TLabel',background=BG,foreground=INK,font=('Arial',10)); style.configure('TButton',padding=(8,5)); style.configure('Heading.TLabel',font=('Arial',18,'bold')); style.configure('Treeview',rowheight=24); style.configure('Accent.TButton',background=ACCENT,foreground='white'); style.map('Accent.TButton',background=[('active','#12526a')]);
        top=ttk.Frame(root,padding=(16,12)); top.pack(fill='x'); ttk.Label(top,text='LIMIT',style='Heading.TLabel').pack(side='left'); ttk.Label(top,text=' /  Constraint workbench',foreground='#506475').pack(side='left',padx=(6,16)); self.preset=tk.StringVar(value=next(iter(MODELS))); cb=ttk.Combobox(top,textvariable=self.preset,values=list(MODELS),state='readonly',width=32); cb.pack(side='left'); cb.bind('<<ComboboxSelected>>',lambda e:self.load(MODELS[self.preset.get()]) if not self.busy else None); self.preset_box=cb
        for label,fn in [('New',self.new),('Open',self.open),('Save',self.save),('Export JSON',self.export),('Export CSV',self.export_grid)]: self.btn(top,label,fn).pack(side='left',padx=2)
        self.status=tk.StringVar(value='Ready'); ttk.Label(root,textvariable=self.status,padding=(16,6)).pack(side='bottom',fill='x')
        pane=ttk.Panedwindow(root,orient='horizontal'); pane.pack(fill='both',expand=True,padx=12,pady=(0,8)); left=ttk.Frame(pane,padding=8); right=ttk.Frame(pane,padding=8); pane.add(left,weight=2); pane.add(right,weight=3)
        ttk.Label(left,text='01   Define model',style='Heading.TLabel').pack(anchor='w',pady=(0,6)); ttk.Label(left,text='Edit rows by double-clicking. Equations run top to bottom.').pack(anchor='w')
        tabs=ttk.Notebook(left); tabs.pack(fill='both',expand=True,pady=6); self.tables={}
        for name,cols in [('Parameters',('name','min','value','max','unit','distribution')),('Equations',('name','expression')),('Constraints',('label','lhs','op','rhs','scale','rhs_unit'))]:
            tab=ttk.Frame(tabs,padding=6); tabs.add(tab,text=name); frame=ttk.Frame(tab); frame.pack(fill='both',expand=True); tree=ttk.Treeview(frame,columns=cols,show='headings',selectmode='browse'); vs=ttk.Scrollbar(frame,orient='vertical',command=tree.yview); hs=ttk.Scrollbar(frame,orient='horizontal',command=tree.xview); tree.configure(yscrollcommand=vs.set,xscrollcommand=hs.set); vs.pack(side='right',fill='y'); hs.pack(side='bottom',fill='x'); tree.pack(fill='both',expand=True)
            for col in cols: tree.heading(col,text=col); tree.column(col,width=100 if col not in ('expression','label') else 180,minwidth=55,stretch=True)
            tree.bind('<Double-1>',lambda e,n=name:self.edit_row(n)); self.tables[name]=(tree,cols); row=ttk.Frame(tab); row.pack(fill='x',pady=6)
            for label,fn in [('Add',lambda n=name:self.edit_row(n,True)),('Edit',lambda n=name:self.edit_row(n)),('Remove',lambda n=name:self.remove(n)),('↑',lambda n=name:self.move(n,-1)),('↓',lambda n=name:self.move(n,1))]: self.btn(row,label,fn).pack(side='left',padx=2)
        self.notes_var=tk.StringVar(); ttk.Label(left,textvariable=self.notes_var,wraplength=390,justify='left').pack(anchor='w',pady=4)
        self.btn(left,'Validate model / refresh axes',self.apply,accent=True).pack(fill='x')
        ttk.Label(right,text='02   Analyze and optimize',style='Heading.TLabel').pack(anchor='w'); bar=ttk.Frame(right); bar.pack(fill='x',pady=8); self.x=tk.StringVar(); self.y=tk.StringVar(); self.ax=ttk.Combobox(bar,textvariable=self.x,state='readonly',width=10); self.ay=ttk.Combobox(bar,textvariable=self.y,state='readonly',width=10); ttk.Label(bar,text='X').pack(side='left'); self.ax.pack(side='left',padx=(2,8)); self.ax.bind('<<ComboboxSelected>>',lambda e:self.invalidate()); ttk.Label(bar,text='Y').pack(side='left'); self.ay.pack(side='left',padx=(2,8)); self.ay.bind('<<ComboboxSelected>>',lambda e:self.invalidate()); self.btn(bar,'Analyze',self.run,True).pack(side='left'); self.btn(bar,'Inverse design',self.inverse).pack(side='left',padx=4); self.btn(bar,'Settings',self.settings).pack(side='left')
        self.config={'samples':5000,'grid':81,'budget':2047,'seed':42}; self.canvas=tk.Canvas(right,height=350,bg='white',highlightthickness=1,highlightbackground='#dce3e9'); self.canvas.pack(fill='both',expand=True); self.canvas.bind('<Configure>',lambda e:self.draw())
        self.summary=tk.StringVar(value='No analysis yet.'); self.summary_label=ttk.Label(right,textvariable=self.summary,wraplength=500,justify='left',padding=(0,8)); self.summary_label.pack(anchor='w',fill='x'); right.bind('<Configure>',lambda e:self.summary_label.configure(wraplength=max(200,e.width-20)));  book=ttk.Notebook(right); book.pack(fill='both',expand=True); tab=ttk.Frame(book); book.add(tab,text='Report'); self.out=tk.Text(tab,height=12,font=('Consolas',10),wrap='word',bg='white',fg=INK); sb=ttk.Scrollbar(tab,command=self.out.yview); self.out.configure(yscrollcommand=sb.set); sb.pack(side='right',fill='y'); self.out.pack(fill='both',expand=True); self.out.configure(state='disabled')
        self.load(MODELS[self.preset.get()]); root.after(80,self.poll)
    def btn(self,parent,label,fn,accent=False):
        b=ttk.Button(parent,text=label,command=fn,style='Accent.TButton' if accent else 'TButton'); self.buttons.append(b); return b
    def invalidate(self):
        self.result=None; self.summary.set('Model changed. Run analysis for current results.'); self.draw(); self.show_report({})
    def load(self,s):
        if self.busy:return
        m=Model(s); self.preset.set(next((name for name,model in MODELS.items() if model==s),'Custom / loaded model')); self.notes=s.get('notes',''); self.notes_var.set(self.notes or 'Use coherent SI values; unitless models are explicitly marked unchecked.')
        entries={'Parameters':[(k,p['min'],p['value'],p['max'],p.get('unit',''),p.get('distribution','uniform')) for k,p in m.params.items()],'Equations':list(m.spec['equations'].items()),'Constraints':[(c['label'],c['lhs'],c['op'],c['rhs'],c.get('scale',1),c.get('rhs_unit','')) for c in m.spec['constraints']]}
        for name,rows in entries.items():
            t,_=self.tables[name]; t.delete(*t.get_children()); [t.insert('','end',values=row) for row in rows]
        self.x.set(''); self.y.set(''); self.invalidate(); self.apply()
    def new(self): self.load({'parameters':{'x':{'min':0,'value':1,'max':2,'unit':'1'}},'equations':{'y':'x**2'},'constraints':[{'label':'Upper limit','lhs':'y','op':'<=','rhs':'2','scale':2,'rhs_unit':'1'}]})
    def rows(self,name):
        t,_=self.tables[name]; return [t.item(i,'values') for i in t.get_children()]
    def model(self):
        params={}; eq={}; constraints=[]
        for k,lo,v,hi,u,d in self.rows('Parameters'):
            if k in params: raise ValueError('Duplicate parameter: '+k)
            params[k]={'min':float(lo),'value':float(v),'max':float(hi),'distribution':d};
            if u: params[k]['unit']=u
        for k,e in self.rows('Equations'):
            if k in eq:raise ValueError('Duplicate equation: '+k)
            eq[k]=e
        for label,lhs,op,rhs,scale,u in self.rows('Constraints'):
            c={'label':label,'lhs':lhs,'op':op,'rhs':rhs,'scale':float(scale)}
            if u:c['rhs_unit']=u
            constraints.append(c)
        return Model({'parameters':params,'equations':eq,'constraints':constraints,'notes':self.notes})
    def edit_row(self,name,add=False):
        if self.busy:return
        t,cols=self.tables[name]; selected=t.selection(); item=None if add else (selected[0] if selected else None)
        if not add and not item:return
        defaults={'Parameters':['x','0','1','2','1','uniform'],'Equations':['output','x'],'Constraints':['Constraint','output','<=','1','1','1']}; values=t.item(item,'values') if item else defaults[name]; win=tk.Toplevel(self.root); win.title('Edit '+name.lower()); win.transient(self.root); win.grab_set(); fields=[]
        for i,(col,v) in enumerate(zip(cols,values)):
            ttk.Label(win,text=col).grid(row=i,column=0,padx=10,pady=5,sticky='w'); var=tk.StringVar(value=v); fields.append(var)
            if col=='op': w=ttk.Combobox(win,textvariable=var,values=['<=','>='],state='readonly')
            elif col=='distribution':w=ttk.Combobox(win,textvariable=var,values=['uniform','triangular','fixed'],state='readonly')
            else:w=ttk.Entry(win,textvariable=var,width=42)
            w.grid(row=i,column=1,padx=10,pady=5,sticky='ew')
        def save():
            vals=[v.get().strip() for v in fields]
            if item:t.item(item,values=vals)
            else:t.insert('','end',values=vals)
            self.invalidate(); win.destroy()
        ttk.Button(win,text='Apply',command=save).grid(row=len(cols),column=0,columnspan=2,pady=10); win.bind('<Return>',lambda e:save())
    def remove(self,name):
        t,_=self.tables[name]; t.delete(*t.selection()); self.invalidate()
    def move(self,name,delta):
        t,_=self.tables[name]; sel=t.selection()
        if sel:t.move(sel[0],'',max(0,t.index(sel[0])+delta)); self.invalidate()
    def apply(self):
        try:
            m=self.model(); self.ax['values']=self.ay['values']=m.names; keys=[k for k in m.names if m.params[k]['min']!=m.params[k]['max']] or m.names
            if self.x.get() not in m.names:self.x.set(keys[0])
            if self.y.get() not in m.names:self.y.set(keys[1] if len(keys)>1 else keys[0])
            self.status.set('Model validated — dimensional status: '+m.dimensions['status']); return m
        except Exception as e:messagebox.showerror('Model error',str(e)); return None
    def settings(self):
        win=tk.Toplevel(self.root); win.title('Numerical settings'); win.transient(self.root); win.grab_set(); fields={}
        for i,(k,v) in enumerate(self.config.items()):
            ttk.Label(win,text=k).grid(row=i,column=0,padx=8,pady=4); f=tk.StringVar(value=str(v)); fields[k]=f; ttk.Entry(win,textvariable=f).grid(row=i,column=1,padx=8,pady=4)
        def save():
            try:
                q={k:int(v.get()) for k,v in fields.items()}
                if not (1<=q['samples']<=100000 and 2<=q['grid']<=301 and 1<=q['budget']<=20001 and 0<=q['seed']<2**32):raise ValueError('Samples 1–100000; grid 2–301; budget 1–20001; seed 0–2^32−1')
                self.config=q; self.invalidate(); win.destroy()
            except ValueError as e:messagebox.showerror('Settings',str(e),parent=win)
        ttk.Button(win,text='Apply',command=save).grid(row=len(fields),column=0,columnspan=2,pady=8)
    def launch(self,fn):
        if self.busy:return
        self.busy=True; self.result=None; self.draw(); self.show_report({}); self.summary.set('Computing…'); self.status.set('Running numerical analysis…'); self.preset_box.configure(state='disabled'); self.ax.configure(state='disabled'); self.ay.configure(state='disabled')
        for b in self.buttons:b.configure(state='disabled')
        def worker():
            try:self.events.put((True,fn()))
            except Exception as e:self.events.put((False,str(e)))
        threading.Thread(target=worker,daemon=True).start()
    def poll(self):
        try:
            ok,value=self.events.get_nowait(); self.busy=False; self.preset_box.configure(state='readonly'); self.ax.configure(state='readonly'); self.ay.configure(state='readonly')
            for b in self.buttons:b.configure(state='normal')
            if ok:
                self.result=value; self.draw(); self.show_report(self.compact(value)); self.status.set('Analysis complete. See report for assumptions and unresolved regions.')
            else:self.status.set('Analysis failed'); self.summary.set('No current result'); messagebox.showerror('Analysis error',value)
        except queue.Empty:pass
        self.root.after(80,self.poll)
    @staticmethod
    def compact(r):
        if isinstance(r,dict):return {k:App.compact(v) for k,v in r.items() if k not in ('grid','leaves','model')}
        return r
    def show_report(self,r):
        self.out.configure(state='normal'); self.out.delete('1.0','end'); self.out.insert('1.0',json.dumps(r,indent=2,allow_nan=False)); self.out.configure(state='disabled')
    def run(self):
        m=self.apply()
        if m:
            x,y=self.x.get(),self.y.get(); q=dict(self.config); self.launch(lambda:analysis(m,x,y,q['grid'],q['samples'],q['budget'],q['seed']))
    def inverse(self):
        m=self.apply()
        if not m:return
        keys=simpledialog.askstring('Design variables','Comma-separated adjustable variables; all others remain nominal during optimization.',initialvalue=','.join(k for k,p in m.params.items() if p['min']<p['max']),parent=self.root)
        if not keys:return
        obj=simpledialog.askstring('Objective','Expression to minimize; blank maximizes minimum normalized margin.',parent=self.root)
        if obj is None:return
        q=dict(self.config); self.launch(lambda:inverse(m,[k.strip() for k in keys.split(',')],obj.strip() or None,q['budget'],q['seed']))
    def draw(self):
        cv=self.canvas;cv.delete('all');w=max(cv.winfo_width(),200);h=max(cv.winfo_height(),170)
        if not self.result:cv.create_text(w/2,h/2,text='Operating envelope appears here',fill='#718096');return
        r=self.result
        if 'inverse' in r:
            a=r['inverse']; cv.create_text(20,25,anchor='nw',text='Inverse design  /  '+a['evaluation']['status'].upper(),font=('Arial',15,'bold'),fill=INK)
            for i,(k,v) in enumerate(a['parameters'].items()):
                if 65+i*22<h-20:cv.create_text(25,65+i*22,anchor='nw',text=f'{k}: {v:.8g}',fill=INK,font=('Consolas',12))
            b=r.get('objective_bounds',{}); self.summary.set('Candidate checked against the model. '+(f"Objective numerical gap: {b.get('gap')}" if b else 'Maximum-margin heuristic.')+' See report for uncertainty screening.'); return
        inter=r['interval']; leaves=inter['leaves']; axes=list(leaves[0]['bounds']); x=axes[0]; y=axes[-1]; p=r['model']['parameters']; l,t,rr,b=65,32,w-22,h-62; xl,xh=p[x]['min'],p[x]['max']; yl,yh=p[y]['min'],p[y]['max']; one=len(axes)==1 or xl==xh or yl==yh
        if one and xl==xh and yl!=yh:x=y;xl,xh=yl,yh
        def xx(v):return l+(rr-l)*((v-xl)/(xh-xl) if xh!=xl else .5)
        def yy(v):return b-(b-t)*((v-yl)/(yh-yl) if yh!=yl else .5)
        cv.create_rectangle(l,t,rr,b,fill='#f1f3f5',outline='')
        for leaf in leaves:
            box=leaf['bounds']; a,z=box[x]; u,v=box[y]; x1,x2=xx(a),xx(z); y1,y2=(t,b) if one else (yy(v),yy(u));
            if x1==x2:x1,x2=l,rr
            cv.create_rectangle(x1,y1,x2,y2,fill=COLORS[leaf['status']],outline='')
        cv.create_rectangle(l,t,rr,b,outline='#8293a2');
        for i in range(5):
            xval=xl+(xh-xl)*i/4; xpos=xx(xval); cv.create_line(xpos,b,xpos,b+4,fill='#8293a2'); cv.create_text(xpos,b+13,text=f'{xval:.4g}',fill=INK,font=('Arial',8));
            if not one:
                yval=yl+(yh-yl)*i/4; ypos=yy(yval); cv.create_line(l-4,ypos,l,ypos,fill='#8293a2'); cv.create_text(l-7,ypos,text=f'{yval:.4g}',anchor='e',fill=INK,font=('Arial',8))
        nx=xx(p[x]['value']); ny=(t+b)/2 if one else yy(p[y]['value']); cv.create_oval(nx-4,ny-4,nx+4,ny+4,fill=INK,outline='white',width=1);
        cv.create_text((l+rr)/2,h-34,text=f"{x} [{p[x].get('unit','?')}]  {xl:g} – {xh:g}",fill=INK)
        if not one:cv.create_text(16,(t+b)/2,text=f"{y} [{p[y].get('unit','?')}]  {yl:g} – {yh:g}",angle=90,fill=INK)
        cv.create_text(l,15,anchor='w',text='Adaptive interval operating envelope',fill=INK,font=('Arial',10,'bold'));cv.create_text(l,h-12,anchor='w',text='Green: enclosed pass   Red: excluded   Gray: unresolved',fill=INK)
        low,high=inter['pass_volume_bounds']; self.summary.set(f"Nominal: {r['nominal']['status'].upper()}  |  Enclosed feasible fraction: {low:.2%}–{high:.2%} (selected range, not probability)  |  Sampled pass: {r['uncertainty']['pass_fraction']:.2%} (all parameters)")
    def open(self):
        path=filedialog.askopenfilename(filetypes=[('JSON','*.json')]);
        if path:
            try:
                with open(path,encoding='utf-8') as f:self.load(json.load(f))
            except Exception as e:messagebox.showerror('Open error',str(e))
    def save(self):
        m=self.apply()
        if m:
            path=filedialog.asksaveasfilename(defaultextension='.json',filetypes=[('JSON','*.json')]);
            if path:
                try:
                    with open(path,'w',encoding='utf-8') as f:json.dump(m.spec,f,indent=2,allow_nan=False)
                except OSError as e:messagebox.showerror('Save error',str(e))
    def export(self):
        if not self.result:messagebox.showinfo('Export','Run an analysis first.');return
        path=filedialog.asksaveasfilename(defaultextension='.json');
        if path:
            try:
                with open(path,'w',encoding='utf-8') as f:json.dump(self.result,f,indent=2,allow_nan=False)
            except (OSError,ValueError) as e:messagebox.showerror('Export error',str(e))
    def export_grid(self):
        if not self.result or 'grid' not in self.result:messagebox.showinfo('Export','Run a two-dimensional analysis first.');return
        path=filedialog.asksaveasfilename(defaultextension='.csv');
        if path:
            try:export_csv(self.result,path)
            except OSError as e:messagebox.showerror('Export error',str(e))
if __name__=='__main__':
    root=tk.Tk(); App(root);root.mainloop()
