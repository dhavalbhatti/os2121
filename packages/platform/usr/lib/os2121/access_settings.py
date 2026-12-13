"""Only the signed-in local shell may manage saved permissions."""
import re

import ai_access
import permissions as access


def group(kind):
    if kind in ('windows','clean_close','calculator'): return 'windows'
    if kind=='app_names': return 'context'
    if kind in ('builder','project_save','project_open'): return 'projects'
    return 'settings' if kind in access.ROUTINE else 'documents'


def manage(con,desktop,action,params,selected,ask):
    account=selected()
    access.prepare(con,account)
    current=ai_access.policy(con,account)
    if action not in ('read','end','revoke') and not (action=='browser' and params.get('operation')=='status') and params.get('account')!=account:
        raise ValueError('The selected account changed.')
    if params.get('account',account)!=account:
        raise ValueError('Open AI access for the current account.')
    book=desktop.book
    generation=desktop.generation
    def confirm(title,text):
        accepted=ask('always' if action in ('routine','setup','folder') else 'confirm',title,text)
        if selected()!=account or generation!=desktop.generation:
            raise ValueError('The session changed. Try again.')
        return accepted
    if action=='browser':
        from browser_access import manage as browser_manage
        return browser_manage(con,account,params.get('operation'),params,desktop)
    def forget_browser():
        if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='browser55'").fetchone():
            con.execute('UPDATE browser55 SET config=? WHERE account=?',('{"state":"off"}',account))
    configured=con.execute('SELECT 1 FROM setup46 WHERE account=?',(account,)).fetchone()
    if action=='setup' and configured:
        return dict(context='context' not in current['blocked'],temporary=book.snapshot(account))
    if action in ('setup','routine'):
        rules=[access.Rule(k) for k in access.ROUTINE if group(k) not in current['blocked']]
        if action=='setup':
            from common import states
            preset=states(con).get('accessPreset')
            if preset=='essential':rules=[]
            if preset=='balanced':
                rules=[r for r in rules if r.kind in ('windows','calculator','appearance','volume','panels')]
        allow=bool(rules) and confirm('Always allow these routine ChatGPT actions?',
            '\n'.join('• '+r.description for r in rules)+'\n\nOnly for this account. Cancel to keep current permissions and ask as needed. Manage in Settings → Security & Privacy → AI access.')
        if allow:
            for rule in rules: access.persist(con,account,rule)
        con.execute('INSERT OR IGNORE INTO setup46 VALUES(?)',(account,))
        access.audit(con,account,'routine','Always allow' if allow else 'Kept current permissions')
        if action=='setup':
            return dict(context='context' not in current['blocked'],temporary=book.snapshot(account))
    elif action=='folder':
        kind=params.get('kind')
        if kind not in access.FOLDERS or 'documents' in current['blocked'] or (kind=='search' and 'projects' in current['blocked']):
            raise ValueError('Enable file requests and choose a folder action.')
        rule=access.folder_rule(kind,params.get('folder'))
        if rule.limit!=access.ALWAYS:
            raise ValueError('Shared and Chats require temporary or individual access.')
        if confirm('Always allow this folder action?',rule.description+'\nNo permission to replace files or share their contents.'):
            access.persist(con,account,rule)
            access.audit(con,account,kind,'Always allow')
    elif action=='remove':
        key=params.get('id')
        if not isinstance(key,str) or not re.fullmatch('[a-f0-9]{64}',key):
            raise ValueError('Choose a permission.')
        book.remove(con,account,key)
        desktop.publish_permissions(account)
    elif action in ('end','revoke'):
        desktop.revoke()
        if action=='revoke':
            forget_browser()
            book.remove(con,account)
    elif action in ('configure','clear'):
        blocked=params.get('blocked',[])
        clear=action=='clear' or ('memory' in blocked and 'memory' not in current['blocked'])
        if not clear or confirm('Clear AI activity and resume points?',
                'Permission history and undo copies will be removed. Chats, documents and saved permissions are kept.'):
            desktop.revoke()
            if clear:
                ai_access.clear(con,account)
                con.execute('DELETE FROM reviews46 WHERE account=?',(account,))
            if action=='configure':
                if 'browser' in blocked:forget_browser()
                ai_access.configure(con,account,blocked)
                for key,kind in con.execute('SELECT key,kind FROM grants46 WHERE account=?',(account,)).fetchall():
                    if group(kind) in blocked or (kind=='search' and 'projects' in blocked) or (kind in ('project_save','project_open') and {'documents','windows'}.intersection(blocked)):
                        con.execute('DELETE FROM grants46 WHERE account=? AND key=?',(account,key))
    elif action!='read':
        raise ValueError('Choose an access setting.')
    return dict(account=account,**ai_access.policy(con,account),activity=ai_access.history(con,account),
                session=False,**book.dashboard(con,account))
