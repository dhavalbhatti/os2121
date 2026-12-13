"""Named Magnesium targets only. No synthetic X11 input or user-provided scripts."""
import re

APPS=('desktop','files','notes','word','settings','calculator','history','library','store','builder')
OPERATIONS=('inspect','audit','click','type','key','scroll','menu','view','report')
EXTRA={'click':{'target'},'type':{'target','value'},'key':{'target','value'},
       'scroll':{'target','value'},'menu':{'value'}}
VALUES={'key':('Home','End','ArrowLeft','ArrowRight','Backspace','Delete'),
        'scroll':('up','down','top','bottom'),'menu':('hub','stack','quick','dismiss')}


def scopes(args):
    app,op=args['app'],args['operation']
    needs={'windows','context'}
    if app!='desktop':needs.add(app)
    if app in ('notes','word','files','library'):needs.add('documents')
    if app in ('library','builder'):needs.add('projects')
    if app=='history':needs.add('memory')
    if op in ('click','scroll','menu'):needs.add('pointer')
    if op in ('type','key'):needs.add('keyboard')
    if op=='view':needs.add('screen')
    if op=='report':needs.update(('documents','files','memory'))
    return needs


def validate(args):
    if not isinstance(args,dict) or not all(isinstance(v,str) for v in args.values()):
        raise ValueError('Use a named Magnesium control.')
    app,op=args.get('app'),args.get('operation')
    if app not in APPS or op not in OPERATIONS or set(args)!={'app','operation'}|EXTRA.get(op,set()):
        raise ValueError('Choose a supported app and action.')
    if (op in ('view','menu','report') and app!='desktop') or (op in ('click','type','key') and app=='desktop'):
        raise ValueError('Choose the matching window first.')
    if op in VALUES and args['value'] not in VALUES[op]:
        raise ValueError('Choose a supported key, direction or menu.')
    value=args.get('value','')
    if op=='type' and (not 0<len(value)<=160 or not value.isprintable()):
        raise ValueError('Use one short line of ordinary text.')
    ref=args.get('target','')
    if 'target' in args and not re.fullmatch('[a-z0-9-]{1,48}:[a-f0-9]{32}',ref):
        raise ValueError('Inspect this app for a fresh control reference.')
    label=ref.partition(':')[0].replace('-',' ')
    question={'inspect':'Inspect controls and layout','audit':'Measure spacing, type and clipping',
              'click':'Click '+label,'scroll':'Scroll '+label,'type':'Replace text in '+label,
              'key':'Use an editing key in '+label,'menu':'Change the desktop menu',
              'view':'Review a fresh image','report':'Save a diagnostic report'}[op]
    return question+' · '+app.title()+'?',dict(operation='computer',action=op,app=app,target=ref,value=value)
