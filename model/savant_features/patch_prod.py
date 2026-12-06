"""Switch the production base from Mwk to Mspd (Mwk + sprint speed shift). Backs up the 12-05 files first."""
import shutil, os
for f in ('fit_prod.py', 'export_board.py', 'prod_model.pkl', 'data.json', 'ui/data.json'):
    if os.path.exists(f) and not os.path.exists(f + '.v1205'): shutil.copy(f, f + '.v1205')
s = open('fit_prod.py').read()
if "BASE='Mspd'" not in s:
    s = s.replace("Z=pd.read_parquet('frame_true.parquet'); Z['Mwk']=Z.Mwk.fillna(Z.Mwk.median())",
                  "Z=pd.read_parquet('frame_true.parquet'); Z['Mwk']=Z.Mwk.fillna(Z.Mwk.median())\nBASE='Mspd'   # 12-06: Mwk + sprint speed shift (speed_term.py). 12-05 base was 'Mwk'")
    s = s.replace("b,se=fit(Z[Z.oos==0],['Mwk'],F)", "b,se=fit(Z[Z.oos==0],[BASE],F)")
    s = s.replace("logit(Z.Mwk.values)]+[Z[c].values for c in F]); Z['q']", "logit(Z[BASE].values)]+[Z[c].values for c in F]); Z['q']")
    s = s.replace("pickle.dump(dict(b=b,c=np.array([0.,1.]),F=F)", "pickle.dump(dict(b=b,c=np.array([0.,1.]),F=F,base=BASE)")
    s = s.replace("[12-05: 47.0, 45.6, 196, .5534]", "[12-06 with speed: 47.6, 46.1, 203, .5531; 12-05 Mwk: 47.0, 45.6, 196, .5534]")
    open('fit_prod.py', 'w').write(s)
e = open('export_board.py').read()
if "P.get('base'" not in e:
    e = e.replace("X=np.column_stack([np.ones(len(Z)),logit(Z.Mwk.values)]+[Z[c].values for c in FE])",
                  "X=np.column_stack([np.ones(len(Z)),logit(Z[P.get('base','Mwk')].values)]+[Z[c].values for c in FE])")
    open('export_board.py', 'w').write(e)
print('fit_prod uses BASE:', "BASE='Mspd'" in open('fit_prod.py').read(), '| export_board reads base from pickle:', "P.get('base'" in open('export_board.py').read())
