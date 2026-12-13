"""One local policy and action path for ChatGPT text and voice turns."""
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import uuid

import ai_access
import security60
from awareness import preference
from common import database,states
from device_controls import device
from intelligence import directory,parts,guard,review_hook
from workspace_files import document,expect,manage,reverse,share

WINDOWS={'open_app','tile_apps'}
DOCUMENTS={'create_note','save_draft','share_selected_text','manage_files','documents'}
SETTINGS={'change_preference','set_volume','open_updates','system_information','device','check_updates'}
WORKSPACE={'live':'context','minimize':'windows','close':'windows','calculate':'windows',
           'show_folder':'documents','show_word':'documents','show_note':'documents',
           'project_open':'projects','project_save':'projects','build':'projects','extension':'settings'}


def scope_for(tool,op):
    if tool=='computer':return 'context'
    if tool=='developer':return 'projects'
    if tool in WINDOWS: return 'windows'
    if tool in DOCUMENTS: return 'documents'
    if tool in SETTINGS: return 'settings'
    if tool=='workspace': return WORKSPACE[op]
    if tool=='control_desktop': return 'windows' if op=='show_desktop' else 'settings'
    return {'read_active_app':'context','activity':'memory','browser_tab':'browser','browser':'browser','library':'projects'}[tool]


def library(con,args):
    op=args['operation']
    expect(args,{'operation'},{'query','path'} if op=='search' else {'query'})
    if op=='search':
        from native import library_index
        root=args.get('path','Projects')
        with directory(parts(root)) as fd:
            rows=library_index(Path('/proc/self/fd')/str(fd))['items']
    elif op=='history':
        rows=[dict(r) for r in con.execute('SELECT * FROM events ORDER BY rowid DESC LIMIT 60')]
    elif op=='projects':
        from projects import project_action
        rows=[r for r in project_action(con,'list',{}) if r['workspace']=='chatgpt']
    elif op=='extensions':
        enabled=states(con)['extensions']
        rows=[dict(name=k,enabled=bool(enabled.get(k))) for k in ('wordCount','readingTime')]
    elif op=='apps':
        rows=[dict(name=a.get('name'),kind=a.get('kind')) for a in states(con)['customApps']]
    else:
        raise ValueError('Choose a Library operation.')
    query=args.get('query','').casefold()
    return share([r for r in rows if query in str(r).casefold()][:100])


class Controller:
    def __init__(self,account,*,bridge=False):
        self.disclosure=False
        self.changes={}
        self.trace=[]
        self.frames=0
        self.bridge=bridge
        self.account=account
        self.task=uuid.uuid4().hex[:12]

    def check(self,con,scope,available):
        if not available(): raise ValueError('Desktop session changed.')
        if scope in ai_access.policy(con,self.account)['blocked']:
            raise ValueError('This action is off in Settings → Security & Privacy → AI access.')
        if scope=='context' and not preference({'provider':'chatgpt'}):
            raise ValueError('Screen awareness is off.')

    def run_plan(self,steps,host,available):
        import task_plan
        try:
            task_plan.validate(steps)
            with closing(database()) as con:
                for s in steps:
                    self.check(con,scope_for(s['tool'],s['arguments'].get('operation')),available)
                    security60.authorize(con,security60.identity('chatgpt',self.account),s['tool'],s['arguments'])
            response=host(dict(op='permission_plan',arguments={'steps':steps}))
            if not response.get('ok'): return response
            mode=response['message']
            if mode not in ('review','task','granted','ten'): raise ValueError('Choose a task permission.')
        except (ValueError,TypeError,KeyError) as exc:
            return dict(ok=False,message=str(exc)[:200])
        done=[]
        last_word=''
        try:
            for n,step in enumerate(steps):
                args=step['arguments'].copy()
                ref=args.get('id')==task_plan.LAST
                if ref:
                    if not last_word: raise ValueError('No new Word draft.')
                    args['id']=last_word
                res=self.run(dict(op=step['tool'],arguments=args),host,available,
                             original=step['arguments'],force_review=mode=='review')
                if not res.get('ok'):
                    return dict(ok=False,message=f'{n} of {len(steps)} steps completed. Step {n+1} stopped. '+res.get('message',''))
                if step['tool']=='documents' and args.get('app')=='word' and args.get('operation')=='create':
                    last_word=res['message'].split()[-1]
                done.append(res['message'])
            return dict(ok=True,message='\n'.join(done))
        finally:
            host(dict(op='permission_done',arguments={}))

    def run(self,action,host,available,*,original=None,force_review=False):
        if action.get('op')=='run_task':
            return self.run_plan(action['arguments'].get('steps'),host,available)
        with closing(database()) as con:
            tool=action['op']
            args=action['arguments']
            operation=args.get('operation','')
            label='Desktop request'
            hook=token=step=None
            try:
                if not isinstance(operation,str) or not isinstance(tool,str):
                    raise ValueError('Invalid desktop action.')
                scope=scope_for(tool,operation)
                # Record only fixed operation names, never arguments or captured content.
                from intelligence import TOOLS
                enums={t['name']:t['parameters']['properties'].get('operation',{}).get('enum',()) for t in TOOLS}
                if tool in enums and enums[tool] and operation not in enums[tool]:
                    raise ValueError('Unsupported desktop operation.')
                label=tool.replace('_',' ')+(' · '+operation.replace('_',' ') if operation in enums.get(tool,()) else '')
                subject=security60.identity('chatgpt',self.account)
                self.check(con,scope,available)
                if tool in ('computer','developer') and not self.bridge:
                    raise ValueError('Use the signed-in desktop client.')
                revision=security60.authorize(con,subject,tool,args,verify=self.bridge)
                def verify():
                    self.check(con,scope,available)
                    if revision!=security60.authorize(con,subject,tool,args):
                        raise ValueError('Access changed during the task. Ask again.')
                    if tool=='developer':
                        reply=host(dict(op='developer_check',arguments={}))
                        if not reply.get('ok'):raise ValueError(reply.get('message','Developer Mode is off.'))
                    if (tool=='library' and operation=='search') or (tool=='activity' and operation=='undo'):
                        self.check(con,'documents',available)
                    if tool=='workspace' and operation in ('project_open','project_save'):
                        self.check(con,'windows',available)
                        self.check(con,'documents',available)
                verify()
                token=guard.set(verify)
                if self.bridge:
                    def authorize(title,content,details):
                        verify()
                        request=dict(tool=tool,args=original if original is not None else args,
                                     title=title,content=content,detail=details,individual=force_review)
                        reply=host(dict(op='permission_review',arguments=request))
                        if not reply.get('ok'): raise ValueError(reply.get('message','Access denied.'))
                        verify()
                    hook=review_hook.set((authorize,self.account,con))
                if tool in ('computer','developer','workspace','documents','library','device','activity','manage_files','browser_tab','browser'):
                    if not all(isinstance(v,str) and '\0' not in v and len(v)<=32768 for v in args.values()):
                        raise ValueError('Use bounded text arguments.')
                if tool!='activity':
                    with con: step=ai_access.record(con,self.account,self.task,label,'Unconfirmed')
                if tool in ('computer','developer','documents','manage_files','read_active_app','share_selected_text','library','activity','browser_tab') or (tool=='workspace' and operation=='live'):
                    self.disclosure=True
                result,inverse=self.apply(con,tool,operation,args,host)
                if result.get('ok') and tool not in ('developer','computer') and 'memory' not in security60.disabled(con,subject):
                    # No titles, URLs, typed text, arguments or screenshot bytes.
                    self.trace.append(dict(step=label,app=args.get('app') if args.get('app') in security60.APPS else None))
                if not result.get('ok'):
                    con.rollback()
                verify()
                with con:
                    outcome='Completed' if result.get('ok') else 'Stopped'
                    ai_access.finish(con,self.account,step,outcome,inverse)
                    security60.audit(con,subject,label,outcome)
                return result
            except Exception as exc:
                con.rollback()
                try:
                    with con:
                        security60.audit(con,security60.identity('chatgpt',self.account),label,'Blocked')
                        if step: ai_access.finish(con,self.account,step,'Stopped')
                        else: ai_access.record(con,self.account,self.task,label,'Stopped')
                except (ValueError,sqlite3.Error): pass
                message='Request stopped. Review the target and any changes in the desktop.'
                if isinstance(exc,FileExistsError): message='The destination already exists. Nothing was overwritten.'
                elif isinstance(exc,ValueError) and not isinstance(exc,UnicodeError): message=str(exc)[:300]
                return dict(ok=False,message=message)
            finally:
                if hook is not None: review_hook.reset(hook)
                if token is not None: guard.reset(token)

    def live_context(self,host):
        # Requery the shell on each read. Never reuse a previous pane or silently
        # escalate to screenshots, website access or any other disclosure.
        result=host(dict(op='workspace_action',arguments={'operation':'live'}))
        if not result.get('ok'):return result
        snapshot=json.loads(result['message'])
        pane=snapshot.get('active')
        if pane not in security60.APPS or pane=='chromium' or not (snapshot.get('excerpt') or '').strip():
            return dict(ok=False,unavailable=True,message='No readable app text is visible. I can still summarize the completed steps.')
        return dict(ok=True,message=share(result['message'],pane=pane))

    def apply(self,con,tool,op,args,host):
        inverse=None
        if tool=='read_active_app' and self.bridge:
            expect(args,set())
            return self.live_context(host),None
        if tool=='developer':
            from developer75 import execute
            return dict(ok=True,message=execute(self.changes,args)),None
        if tool=='computer':
            if op=='view':
                if self.frames>=4:raise ValueError('Four reviewed images per request. Start a new request.')
                reply=host(dict(op='share_window_context',arguments={'mode':'screenshot'}))
                if not reply.get('ok'):return reply,None
                self.frames+=1
                return dict(ok=True,message='Reviewed still attached.',frame=reply['jpeg']),None
            if op=='report':
                from developer75 import save
                if not self.trace:raise ValueError('Run an inspection or audit in this request first.')
                for record in self.trace:
                    security60.check(con,security60.identity('chatgpt',self.account),record.get('scopes',()))
                data=json.dumps({'steps':self.trace,'units':'CSS pixels'},indent=2,ensure_ascii=False)
                return dict(ok=True,message=save('diagnostic','json',data)),None
            reply=host(dict(op='computer',arguments=args))
            if reply.get('ok'):
                result=json.loads(reply['message'])
                if result.get('error'):raise ValueError(result['error'])
                subject=security60.identity('chatgpt',self.account)
                if 'memory' not in security60.disabled(con,subject):
                    self.trace.append(dict(step=op,app=args['app'],scopes=sorted(security60.required(tool,args)),
                        action=args.get('target','').split(':')[0],option=args.get('value') if op in ('menu','scroll','key') else None,
                        **{k:result[k] for k in ('viewport','deviceScale','unit','geometry','gaps','issues','section','screen','menu','elapsedMs') if k in result}))
            return reply,None
        if tool=='browser' and self.disclosure and op in ('open','search','fill','follow','click'):
            return host(dict(op=tool,arguments=dict(args,_review='required'))),None
        if tool=='manage_files':
            message,inverse=manage(args)
        elif tool=='documents':
            message,inverse=document(con,args)
        elif tool=='library':
            message=library(con,args)
        elif tool=='activity':
            if op=='list':
                expect(args,{'operation'})
                message=share(ai_access.history(con,self.account)[:40])
            else:
                expect(args,{'operation','id'})
                if not re.fullmatch('[0-9]{1,18}',args['id']): raise ValueError('Choose a step number.')
                key=(self.account,int(args['id']))
                row=con.execute('SELECT reversal FROM ai_activity WHERE account=? AND id=?',key).fetchone()
                if not row or not row[0]: raise ValueError('No undo is available for this step.')
                reverse(con,json.loads(row[0]))
                con.execute("UPDATE ai_activity SET reversal=NULL,outcome='Undone' WHERE account=? AND id=?",key)
                ai_access.record(con,self.account,self.task,'undo','Completed')
                message='Restored the previous version.'
        elif tool=='check_updates':
            from intelligence import review
            from update_check import check
            expect(args,set())
            review('Check for Magnesium updates?', 'Verify the signed desktop catalog. No packages will be installed.')
            message=check()
        elif tool=='device' and op not in ('resolution','scale'):
            message=device(con,args)
        elif tool in ('device','workspace'):
            params=args.copy()
            if op=='close':
                expect(args,{'operation','app'})
                if self.bridge and args['app'] in ('notes','files','word'):
                    status=host(dict(op='workspace_action',arguments=dict(operation='clean_status',app=args['app'])))
                    if status.get('ok') and status.get('message')=='saved': params['clean']=True
            if op=='build':
                expect(args,{'operation','kind','value'},{'text'})
                params['items']=params.pop('text','').splitlines()
            if op=='show_folder': parts(args['value'])
            if op=='live':
                expect(args,{'operation'})
                return self.live_context(host),None
            return host(dict(op='workspace_action',arguments=params)),None
        else:
            return host(dict(op=tool,arguments=args)),None
        return dict(ok=True,message=message),inverse
