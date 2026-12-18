"""Build a refreshable Power BI project from the reconciled step-5 extracts."""
import json
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'reports/reporting/dashboard'
BASE = 'https://developer.microsoft.com/json-schemas/fabric/item/report/definition/'

def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2), encoding='utf-8')

def lit(value):
    return {'expr': {'Literal': {'Value': value}}}

def field(table, column, measure=False):
    return {('Measure' if measure else 'Column'): {'Expression': {'SourceRef': {'Entity': table}}, 'Property': column}}

def main():
    report = OUT / 'Claims.Report'
    semantic = OUT / 'Claims.SemanticModel'
    write(OUT/'Claims.pbip', {'version':'1.0','artifacts':[{'report':{'path':'Claims.Report'}}], 'settings':{'enableAutoRecovery':True}})
    write(report/'definition.pbir', {'$schema':'https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json','version':'4.0','datasetReference':{'byPath':{'path':'../Claims.SemanticModel'}}})
    write(semantic/'definition.pbism', {'version':'1.0','settings':{}})
    tables=[]
    for name in ['Results','Timeline','Insurers','Reserves','Shap']:
        df=pd.read_csv(ROOT/f'data/processed/reporting/{name}.csv',dtype={'GRCODE':str})
        cols=[]; types=[]
        for col in df:
            kind='string' if pd.api.types.is_string_dtype(df[col]) else ('boolean' if pd.api.types.is_bool_dtype(df[col]) else ('int64' if pd.api.types.is_integer_dtype(df[col]) else 'double'))
            cols.append({'name':col,'dataType':kind,'sourceColumn':col,'summarizeBy':'none'})
            types.append('{"'+col+'", '+{'string':'type text','boolean':'type logical','int64':'Int64.Type','double':'type number'}[kind]+'}')
        m=['let',f' Source = Csv.Document(File.Contents(DataFolder & "/{name}.csv"),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),',' Headers = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),',' Typed = Table.TransformColumnTypes(Headers, {'+', '.join(types)+'}, "en-US")','in Typed']
        tables.append({'name':name,'columns':cols,'partitions':[{'name':name,'mode':'import','source':{'type':'m','expression':m}}]})
    measures=[]
    def measure(name,expr,fmt='#,0.00;(#,0.00);0.00'):
        measures.append({'name':name,'expression':expr,'formatString':fmt})
    for prefix,default in [('', 'Gradient boosting'),('Review ', 'Chain-Ladder')]:
        selected='SELECTEDVALUE(Results[Model], "'+default+'")'
        measure(prefix+'Active model',selected,'')
        measure(prefix+'Forecast USDm',f'VAR m = {selected} RETURN CALCULATE(SUM(Results[Predicted]), Results[Model] = m) / 1000')
        measure(prefix+'Actual USDm',f'VAR m = {selected} RETURN CALCULATE(SUM(Results[Actual]), Results[Model] = m) / 1000')
        measure(prefix+'Signed error USDm',f'[{prefix}Forecast USDm] - [{prefix}Actual USDm]')
        measure(prefix+'Portfolio error',f'IF([{prefix}Actual USDm] > 0, DIVIDE(ABS([{prefix}Signed error USDm]), [{prefix}Actual USDm]))','0.00%')
        measure(prefix+'Insurer error',f'VAR m = {selected} RETURN IF([{prefix}Actual USDm] > 0, DIVIDE(CALCULATE(SUM(Results[AbsoluteError]), Results[Model] = m) / 1000, [{prefix}Actual USDm]))','0.00%')
        measure(prefix+'Annual forecast USDm',f'VAR m = {selected} RETURN CALCULATE(SUM(Timeline[Predicted]), Timeline[Model] = m) / 1000')
        measure(prefix+'Annual actual USDm',f'VAR m = {selected} RETURN CALCULATE(SUM(Timeline[Actual]), Timeline[Model] = m) / 1000')
    measure('SHAP contribution USDm','SUM(Shap[Contribution]) / 1000')
    measure('SHAP mean absolute USDm','DIVIDE(SUMX(Shap, Shap[MeanAbsoluteContribution] * Shap[Cells]), SUM(Shap[Cells])) / 1000')
    measure('Posted reserve - original units','SUM(Reserves[PostedReserveSourceUnits])','#,0')
    measure('Matched insurers','COUNTROWS(Reserves)','0')
    measure('Verified comparable insurers','0','0')
    tables[0]['measures']=measures
    relationships=[{'name':'Insurer_'+name,'fromTable':name,'fromColumn':'GRCODE','toTable':'Insurers','toColumn':'GRCODE','crossFilteringBehavior':'oneDirection'} for name in ['Results','Timeline','Reserves','Shap']]
    model={'name':'Claims','compatibilityLevel':1600,'model':{'culture':'en-US','defaultPowerBIDataSourceVersion':'powerBI_V3','sourceQueryCulture':'en-US','tables':tables,'relationships':relationships,'expressions':[{'name':'DataFolder','kind':'m','expression':'"'+(ROOT/'data/processed/reporting').as_posix()+'" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]'}]}}
    write(semantic/'model.bim',model)
    definition=report/'definition'
    write(definition/'version.json',{'$schema':BASE+'versionMetadata/1.0.0/schema.json','version':'2.0.0'})
    theme={'name':'Claims Review','dataColors':['#0D9488','#2563EB','#DC6843','#7C3AED'], 'background':'#F3F6FA','foreground':'#162D46','tableAccent':'#0D9488',
           'textClasses':{'title':{'fontFace':'Segoe UI','fontSize':12,'color':'#162D46'},'label':{'fontFace':'Segoe UI','fontSize':11,'color':'#52647A'},'callout':{'fontFace':'Segoe UI Semibold','fontSize':28,'color':'#162D46'}}}
    write(report/'StaticResources/RegisteredResources/ClaimsTheme.json',theme)
    write(definition/'report.json',{'$schema':BASE+'report/1.0.0/schema.json','themeCollection':{'customTheme':{'name':'ClaimsTheme','reportVersionAtImport':'2.0','type':'RegisteredResources'}},'layoutOptimization':'None','resourcePackages':[{'name':'RegisteredResources','type':'RegisteredResources','items':[{'name':'ClaimsTheme','path':'ClaimsTheme.json','type':'CustomTheme'}]}]})
    pages=['portfolio','insurer','explanations']
    write(definition/'pages/pages.json',{'$schema':BASE+'pagesMetadata/1.0.0/schema.json','pageOrder':pages,'activePageName':'portfolio'})
    def visual(page,name,kind,x,y,w,h,roles,title,objects=None):
        v={'visualType':kind,'visualContainerObjects':{'title':[{'properties':{'show':lit('true' if title else 'false'),'text':lit("'"+title.replace("'","''")+"'"),'fontSize':lit('11D'),'fontColor':{'solid':{'color':lit("'#52647A'")}}}}],
            'background':[{'properties':{'show':lit('true'),'color':{'solid':{'color':lit("'#FFFFFF'")}},'transparency':lit('0D')}}],
            'border':[{'properties':{'show':lit('false')}}]},'drillFilterOtherVisuals':True}
        if roles:
            def caption(column):
                return column.removeprefix('Review ').replace('Annual forecast USDm','Forecast').replace('Annual actual USDm','Actual').replace('Forecast USDm','Forecast').replace('Actual USDm','Actual').replace('Signed error USDm','Error').replace('Insurer error','Error %').replace('Posted reserve - original units','Posted reserve (source units)').replace('SHAP contribution USDm','Contribution').replace('InsurerLabel','Insurer')
            v['query']={'queryState':{role:{'projections':[{'field':field(t,c,m),'queryRef':t+'.'+c,'nativeQueryRef':c,'displayName':caption(c)} for t,c,m in fields]} for role,fields in roles.items()}}
        style={}
        if kind=='card': style={'labels':[{'properties':{'fontSize':lit('28D'),'labelDisplayUnits':lit('1D'),'labelPrecision':lit('2L'),'color':{'solid':{'color':lit("'#162D46'")}}}}], 'categoryLabels':[{'properties':{'show':lit('false')}}]}
        if kind=='tableEx': style={'grid':[{'properties':{'rowPadding':lit('8D'),'gridVertical':lit('false'),'gridHorizontal':lit('true'),'textSize':lit('11D')}}], 'columnHeaders':[{'properties':{'fontColor':{'solid':{'color':lit("'#162D46'")}},'backColor':{'solid':{'color':lit("'#EDF3F8'")}},'fontSize':lit('11D')}}]}
        style.update(objects or {})
        if style: v['objects']=style
        write(definition/f'pages/{page}/visuals/{name}/visual.json',{'$schema':BASE+'visualContainer/2.0.0/schema.json','name':name,'position':{'x':x,'y':y,'z':y+x,'width':w,'height':h,'tabOrder':y+x},'visual':v})
    def text(page,name,content,x,y,w,h,size=14):
        visual(page,name,'textbox',x,y,w,h,None,'',{'general':[{'properties':{'paragraphs':[{'textRuns':[{'value':content,'textStyle':{'fontSize':f'{size}pt','fontFamily':'Segoe UI','color':'#162D46','fontWeight':'bold' if name=='heading' else 'normal'}}]}]}}]})
    for page,title in zip(pages,['Portfolio overview','Insurer review','Explanations and reserve scope']):
        write(definition/f'pages/{page}/page.json',{'$schema':BASE+'page/1.0.0/schema.json','name':page,'displayName':title,'displayOption':'FitToPage','width':1280,'height':800,'objects':{'background':[{'properties':{'color':{'solid':{'color':lit("'#F3F6FA'")}},'transparency':lit('0D')}}]}})
        text(page,'heading',title+' / Auto claims',20,12,1240,54,22)
        text(page,'subtitle','HISTORICAL BACKTEST    •    31 DEC 1997    •    146 ENTITIES    •    PAYMENTS THROUGH AGE 10',20,66,1240,30,11)
        visual(page,'insurer_filter','slicer',820,110,440,100,{'Values':[('Insurers','InsurerLabel',False)]},'Filter insurer',{'data':[{'properties':{'mode':lit("'Dropdown'")}}]})
        if page!='explanations':
            visual(page,'model_filter','slicer',20,110,370,100,{'Values':[('Results','Model',False)]},'Choose one model',{'data':[{'properties':{'mode':lit("'Dropdown'")}}],'selection':[{'properties':{'singleSelect':lit('true')}}]})
            prefix='' if page=='portfolio' else 'Review '
            visual(page,'active_model','card',410,110,380,100,{'Values':[('Results',prefix+'Active model',True)]},'Active model (default if unselected)')
            for i,(key,title) in enumerate([('Forecast USDm','Outstanding forecast · USD million'),('Actual USDm','Actual future paid · USD million'),('Portfolio error','Portfolio error · net absolute'),('Insurer error','Insurer error · aggregate absolute')]):
                visual(page,'kpi'+str(i),'card',20+i*315,230,300,115,{'Values':[('Results',prefix+key,True)]},title)
            visual(page,'timeline','lineChart',20,365,600,330,{'Category':[('Timeline','Year',False)],'Y':[('Results',prefix+'Annual actual USDm',True),('Results',prefix+'Annual forecast USDm',True)]},'Future calendar-year payments | USD million')
            group=('Results','Model',False) if page=='portfolio' else ('Insurers','Insurer',False)
            comparison_columns=['Forecast USDm','Actual USDm','Signed error USDm']+(['Insurer error'] if page=='portfolio' else [])
            visual(page,'comparison','tableEx',640,365,620,330,{'Values':[group]+[('Results',prefix+c,True) for c in comparison_columns]},'Model comparison · USD million' if page=='portfolio' else 'Insurer comparison · USD million')
            text(page,'notes','READING THIS PAGE  |  '+('Gradient boosting is the portfolio default. Net errors can cancel across insurers.' if page=='portfolio' else 'Chain-Ladder is the insurer-review default. Choose an insurer to inspect its payment pattern.')+'\nUSD millions follow the source payment convention. Historical results; no tail beyond age 10. Linear regression is retained as a failed benchmark.',20,715,1240,70,12)
        else:
            text(page,'explain_note','SHAP explains Gradient boosting only. Insurer filter applies; signed contributions explain predictions, not prediction errors.',20,110,760,95,14)
            visual(page,'importance','barChart',20,230,600,260,{'Category':[('Shap','Feature',False)],'Y':[('Results','SHAP mean absolute USDm',True)]},'Mean absolute SHAP contribution | USD million')
            visual(page,'contributions','tableEx',640,230,620,260,{'Values':[('Shap','Feature',False),('Results','SHAP contribution USDm',True)]},'Signed SHAP contributions | USD million')
            visual(page,'reserves','tableEx',20,510,1240,190,{'Values':[('Insurers','Insurer',False),('Results','Posted reserve - original units',True),('Reserves','Comparable',False)]},'Posted reserve records | original source units, not comparable')
            text(page,'notes','146/146 insurer-year records matched; 0/146 verified comparable. Unit scale, expense coverage and accident-year/horizon alignment remain unverified. No reserve gap or adequacy ratio is calculated. Recursive lag inputs are held fixed for SHAP; contributions are not causal effects.',20,710,1240,80,12)
    print(OUT/'Claims.pbip')

if __name__=='__main__':
    main()
