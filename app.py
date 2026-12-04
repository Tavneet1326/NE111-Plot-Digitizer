import streamlit as st
import numpy as np
import pandas as pd
import altair as alt
from PIL import Image, ImageDraw, ImageOps
from streamlit_image_coordinates import streamlit_image_coordinates
from io import BytesIO, StringIO
import csv, json, base64, zipfile, math, uuid

st.set_page_config(page_title='NE111 Plot Digitizer', page_icon='📊', layout='wide')
COLORS = ['#0072B2','#D55E00','#009E73','#CC79A7','#E69F00','#56B4E9','#7851A9']
def uid(): return uuid.uuid4().hex

def dataset(i):
    return dict(id=uid(), name=f'Dataset {i+1}', color=COLORS[i%len(COLORS)], points=[], rev=0)
def workspace(name):
    d=dataset(0)
    return dict(name=name,image=None,cal=[],values=None,scales=['Linear','Linear'],labels=['X','Y'],title='Digitized Plot',datasets=[d],active=d['id'],zoom=700,kind='Line and Scatter',grid=True,rev=0)

def transform(w):
    p=np.asarray(w['cal'],float)
    v=np.asarray(w['values'],float).reshape(2,2)
    for i,s in enumerate(w['scales']):
        if s=='Logarithmic':
            if np.any(v[i]<=0): raise ValueError('Logarithmic tick values must be positive.')
            v[i]=np.log10(v[i])
    if not np.isfinite(v).all() or np.any(v[:,0]==v[:,1]): raise ValueError('Each axis needs two distinct finite values.')
    B=np.column_stack((p[1]-p[0],p[3]-p[2]))
    if min(np.linalg.norm(B,axis=0))<2 or abs(np.linalg.det(B))/np.prod(np.linalg.norm(B,axis=0))<0.15: raise ValueError('Choose well-separated ticks on two different axes.')
    inv=np.linalg.inv(B)
    # Each axis coordinate is measured along its own basis direction.
    origin=np.array([(inv@p[0])[0],(inv@p[2])[1]])
    def forward(pixel):
        a=v[:,0]+(inv@np.asarray(pixel)-origin)*(v[:,1]-v[:,0])
        for i,s in enumerate(w['scales']):
            if s=='Logarithmic': a[i]=10.0**a[i]
        if not np.isfinite(a).all(): raise ValueError('Coordinate outside numerical range.')
        return a.tolist()
    def backward(data):
        a=np.array(data,float)
        for i,s in enumerate(w['scales']):
            if s=='Logarithmic':
                if a[i]<=0: raise ValueError('Logarithmic coordinates must be positive.')
                a[i]=np.log10(a[i])
        p=B@(origin+(a-v[:,0])/(v[:,1]-v[:,0]))
        if not np.isfinite(p).all(): raise ValueError('Invalid coordinate.')
        return p.tolist()
    return forward,backward

def csv_data(w):
    out=StringIO(); writer=csv.writer(out); ds=w['datasets']
    writer.writerow([x for d in ds for x in (d['name'],'')]); writer.writerow(w['labels']*len(ds))
    for i in range(max((len(d['points']) for d in ds),default=0)):
        writer.writerow([x for d in ds for x in ([format(n,'.12g') for n in d['points'][i]] if i<len(d['points']) else ['', ''])])
    return out.getvalue()

def chart_for(w):
    rows=[dict(X=p[0],Y=p[1],Dataset=d['name'],Series=d['id'],Order=i) for d in w['datasets'] for i,p in enumerate(d['points'])]
    if not rows: return None
    ds=w['datasets']; names=[d['name'] for d in ds]
    base=alt.Chart(pd.DataFrame(rows)).encode(x=alt.X('X:Q',title=w['labels'][0],scale=alt.Scale(type='log' if w['scales'][0]=='Logarithmic' else 'linear',zero=False),axis=alt.Axis(grid=w['grid'],tickCount=7,labelOverlap=True,format='~g')),y=alt.Y('Y:Q',title=w['labels'][1],scale=alt.Scale(type='log' if w['scales'][1]=='Logarithmic' else 'linear',zero=False),axis=alt.Axis(grid=w['grid'],tickCount=7,labelOverlap=True,format='~g')),color=alt.Color('Dataset:N',scale=alt.Scale(domain=names,range=[d['color'] for d in ds])),detail='Series:N',tooltip=['Dataset','X','Y'])
    if w['kind']=='Scatter': c=base.mark_circle(size=65)
    else: c=base.mark_line(point=w['kind']=='Line and Scatter').encode(order='Order:Q')
    return c.properties(title=w['title'],height=420)

s=st.session_state
if 'project_v5' not in s:
    s.project_v5={'plots':{uid():workspace('Plot 1')}}; s.project_v5['active']=next(iter(s.project_v5['plots']))
project=s.project_v5
with st.sidebar:
    st.header('Plot workspaces')
    if st.button('+ New Plot'):
        k=uid(); project['plots'][k]=workspace(f"Plot {len(project['plots'])+1}"); project['active']=k; st.rerun()
    ids=list(project['plots']); pid=st.selectbox('Switch plot',ids,index=ids.index(project['active']),format_func=lambda k:project['plots'][k]['name'],key='switch_'+project['active']); project['active']=pid
    w=project['plots'][pid]
    w['name']=st.text_input('Plot name',w['name'],key=pid+'name') or 'Untitled plot'
    if st.checkbox('Confirm plot deletion',key=pid+'del') and st.button('Delete plot',disabled=len(ids)==1):
        del project['plots'][pid]; project['active']=next(iter(project['plots'])); st.rerun()
    st.download_button('Save project (JSON)',json.dumps(project,allow_nan=False),'digitizer_project.json','application/json')
    restore=st.file_uploader('Restore saved project',type=['json'])
    if restore and st.button('Restore project (replaces current work)'):
        try:
            candidate=json.loads(restore.getvalue()); plots=candidate['plots']; assert plots and candidate['active'] in plots
            for q in plots.values():
                assert q['datasets'] and q['active'] in [d['id'] for d in q['datasets']]
                if q['image']: Image.open(BytesIO(base64.b64decode(q['image']))).verify()
                if q['values'] is not None: transform(q)
                q['rev']+=1
            s.project_v5=candidate; st.rerun()
        except Exception as e: st.error(f'Cannot restore project: {e}')
    st.caption('Save a project before closing the tab. Restore it to resume work.')
    buf=BytesIO()
    with zipfile.ZipFile(buf,'w') as z:
        for i,q in enumerate(project['plots'].values(),1):
            z.writestr(f'plot_{i}/data.csv',csv_data(q)); c=chart_for(q)
            if c is not None:
                try:
                    b=BytesIO(); c.properties(width=900).save(b,format='png'); z.writestr(f'plot_{i}/graph.png',b.getvalue())
                except Exception: z.writestr(f'plot_{i}/warning.txt','PNG export unavailable.')
    st.download_button('Export all plots (ZIP)',buf.getvalue(),'all_plots.zip','application/zip')

st.title('NE111 Plot Digitizer')
st.caption('Extract numerical data from graph images.')
with st.expander('How to use'):
    st.markdown('1. Upload a graph. GIF/TIFF use the first frame/page.\n2. Select two known ticks on each axis, even if the scan is rotated. Enter their values and axis scales.\n3. Name a dataset and click its points. Switch datasets to trace another line.\n4. Edit the table, customize the graph and export CSV. Save your project before leaving.')
u=st.file_uploader('Step 1: Upload a plot',type=['png','jpg','jpeg','gif','tif','tiff'],key=pid+'upload')
if u:
    raw=base64.b64encode(u.getvalue()).decode()
    if raw!=w['image']:
        try:
            Image.open(BytesIO(u.getvalue())).verify()
            w.update(image=raw,cal=[],values=None,rev=w['rev']+1)
            for d in w['datasets']: d['points']=[]; d['rev']+=1
        except Exception as e: st.error(f'Invalid image: {e}')
if not w['image']: st.info('Upload an image to begin.'); st.stop()
im=ImageOps.exif_transpose(Image.open(BytesIO(base64.b64decode(w['image'])))).convert('RGB'); W,H=im.size
key=pid+str(w['rev']); left,right=st.columns([3,2])
with right:
    st.subheader('Step 2: Calibrate')
    n=len(w['cal']); st.progress(n/4,text=f'{n}/4 calibration points')
    if n<4: st.info(['Click first X-axis tick','Click second X-axis tick','Click first Y-axis tick','Click second Y-axis tick'][n])
    elif w['values'] is None:
        st.caption('Enter the actual values of the selected ticks. For logarithmic axes, enter 100 for 10² or 1000 for 10³; never enter zero or the exponent alone.')
        with st.form(key+'cal'):
            a,b=st.columns(2)
            with a: x1=st.number_input('X1 value',value=0.0); x2=st.number_input('X2 value',value=1.0); xs=st.selectbox('X scale',['Linear','Logarithmic'])
            with b: y1=st.number_input('Y1 value',value=0.0); y2=st.number_input('Y2 value',value=1.0); ys=st.selectbox('Y scale',['Linear','Logarithmic'])
            if st.form_submit_button('Lock calibration'):
                w['values']=[x1,x2,y1,y2]; w['scales']=[xs,ys]
                try: transform(w); st.rerun()
                except ValueError as e: w['values']=None; st.error(str(e))
    else: st.success('Calibration locked: '+ ' / '.join(w['scales']))
    if st.checkbox('Confirm reset (clears points)',key=key+'resetcheck') and st.button('Reset calibration'):
        w['cal']=[]; w['values']=None; w['rev']+=1
        for d in w['datasets']: d['points']=[]; d['rev']+=1
        st.rerun()
    if w['values'] is not None:
        st.subheader('Step 3: Digitize datasets')
        if st.button('+ New Dataset'):
            d=dataset(len(w['datasets'])); used={q['color'] for q in w['datasets']}; d['color']=next((c for c in COLORS if c not in used), '#'+uid()[:6]); w['datasets'].append(d); w['active']=d['id']; st.rerun()
        ds=w['datasets']; dids=[d['id'] for d in ds]; w['active']=st.selectbox('Active dataset',dids,index=dids.index(w['active']),format_func=lambda i:next(d['name'] for d in ds if d['id']==i),key=key+'dataset'+w['active']); d=next(d for d in ds if d['id']==w['active'])
        name=st.text_input('Dataset name',d['name'],key=d['id']+'name')
        if name.strip() and not any(q is not d and q['name']==name.strip() for q in ds): d['name']=name.strip()
        else: st.warning('Use a unique nonempty dataset name.')
        chosen = st.color_picker('Dataset colour', d['color'], key=d['id']+'colour')
        if any(q is not d and q['color'].lower()==chosen.lower() for q in ds):
            st.warning('Choose a different colour from the other datasets.')
        else: d['color']=chosen
        w['active_only']=st.checkbox('Show only active dataset markers',value=w.get('active_only',False),key=key+'activeonly')
        st.caption('Click the image to add points directly.'); st.write(f"{len(d['points'])} points in this dataset")
        if st.button('Undo last point',disabled=not d['points']): d['points'].pop(); d['rev']+=1; st.rerun()
        if st.checkbox('Confirm dataset deletion',key=d['id']+'delete') and st.button('Delete dataset'):
            ds.remove(d)
            if not ds: ds.append(dataset(0))
            w['active']=ds[0]['id']; st.rerun()
        w['labels']=[st.text_input('X-axis label',w['labels'][0],key=key+'xl'),st.text_input('Y-axis label',w['labels'][1],key=key+'yl')]
with left:
    st.subheader('Original plot')
    w['zoom']=st.slider('Image width (pixels)',300,1600,w['zoom'],50,key=key+'zoom'); z=w['zoom']; hh=max(1,round(H*z/W)); marked=im.resize((z,hh)); draw=ImageDraw.Draw(marked)
    def mark(p,c,label):
        x,y=p[0]*z/W,p[1]*hh/H; r=5
        draw.ellipse((x-r,y-r,x+r,y+r),outline=c,width=2); draw.line((x-8,y,x+8,y),fill=c,width=2); draw.line((x,y-8,x,y+8),fill=c,width=2); draw.text((x+8,y-12),label,fill=c,stroke_width=1,stroke_fill='white')
    for i,p in enumerate(w['cal']): mark(p,'#E53935',['X1','X2','Y1','Y2'][i])
    if w['values'] is not None:
        forward,backward=transform(w)
        for q in w['datasets']:
            if w.get('active_only',False) and q['id']!=w['active']: continue
            for i,p in enumerate(q['points']): mark(backward(p),q['color'],str(i+1))
    click=streamlit_image_coordinates(marked,key=key+'image'+str(z))
    token=json.dumps(click,sort_keys=True) if click else None
    tokenkey=key+'last'+str(z)
    if click and token!=s.get(tokenkey):
        s[tokenkey]=token; p=[click['x']*W/click.get('width',z),click['y']*H/click.get('height',hh)]
        if len(w['cal'])<4:
            w['cal'].append(p); st.rerun()
        elif w['values'] is not None:
            try:
                a=forward(p)
                if any(np.linalg.norm(np.array(backward(q))-p)<2 for q in d['points']): st.warning('This point is already in the active dataset.')
                else: d['points'].append(a); d['rev']+=1; st.rerun()
            except (ValueError,OverflowError) as e: st.error(str(e))
if w['values'] is not None:
    st.subheader('Collected data — edit active dataset')
    df=pd.DataFrame(d['points'],columns=['X','Y'],dtype=float)
    edited=st.data_editor(df,hide_index=True,num_rows='dynamic',key=d['id']+'table'+str(d['rev']),column_config={'X':st.column_config.NumberColumn(w['labels'][0]),'Y':st.column_config.NumberColumn(w['labels'][1])})
    if not edited.equals(df):
        try:
            if edited.isna().any().any(): raise ValueError('Complete both coordinates before saving.')
            pts=edited.to_numpy(float).tolist()
            for p in pts: backward(p)
            d['points']=pts; d['rev']+=1; st.rerun()
        except ValueError as e: st.warning(str(e))
    st.subheader('Reconstructed plot')
    with st.expander('Customize graph'):
        w['title']=st.text_input('Graph title',w['title'],key=key+'title'); w['grid']=st.checkbox('Show gridlines',w['grid'],key=key+'grid'); kinds=['Line','Scatter','Line and Scatter']; w['kind']=st.radio('Plot type',kinds,index=kinds.index(w['kind']),horizontal=True,key=key+'kind')
    c=chart_for(w)
    if c is not None:
        st.altair_chart(c,use_container_width=True)
        st.download_button('Download CSV',csv_data(w),'digitized_data.csv','text/csv')
        try:
            b=BytesIO(); c.properties(width=900).save(b,format='png'); st.download_button('Download graph (PNG)',b.getvalue(),'reconstructed_plot.png','image/png')
        except Exception: st.caption('PNG export requires vl-convert-python.')
        