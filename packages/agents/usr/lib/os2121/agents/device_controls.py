"""Selected Debian services. Fixed commands, local approval, no shell or privilege delegation."""
import json
import re
import subprocess
import os

from intelligence import review
from workspace_files import share,expect


def command(*args):
    result=subprocess.run(['/usr/bin/'+args[0],*args[1:]],stdin=subprocess.DEVNULL,
                          capture_output=True,text=True,timeout=26,check=False,env={**os.environ,'LC_ALL':'C'})
    if result.returncode:
        raise ValueError('Device operation failed. Check the device in Settings.')
    return result.stdout.strip()


def audio(inputs):
    kind='sources' if inputs else 'sinks'
    rows=json.loads(command('pactl','--format=json','list',kind))
    return {r['name']:r.get('description') or r['name'] for r in rows
            if r.get('name') and not r['name'].endswith('.monitor') and
            (r.get('properties') or {}).get('device.class')!='monitor'}


def networks():
    data=command('nmcli','-t','-f','UUID,TYPE,NAME','connection','show')
    rows=[row.split(':',2) for row in data.splitlines()]
    return {r[0]:r[2] for r in rows if len(r)==3 and re.fullmatch('[0-9a-f-]{36}',r[0])
            and r[1] in ('wifi','802-11-wireless','ethernet','802-3-ethernet')}


def paired():
    rows=command('bluetoothctl','devices','Paired').splitlines()
    return {r[1]:r[2] for r in (s.split(' ',2) for s in rows)
            if len(r)==3 and r[0]=='Device' and re.fullmatch('(?:[0-9A-F]{2}:){5}[0-9A-F]{2}',r[1])}


def device(con,args):
    import native
    op=args['operation']
    no_value={'diagnostics','displays','networks','paired','audio','lock','restart','shutdown'}
    expect(args,{'operation'} if op in no_value else {'operation','value'})
    value=args.get('value','')
    if op=='diagnostics':
        from common import output
        return share(dict(native.status(),services={s:output(['/usr/bin/systemctl','is-active',s])
                          for s in ('open-vm-tools','NetworkManager','bluetooth')}))
    if op=='displays':
        return share(native.dispatch(con,'display.modes',{},None))
    if op=='networks': return share(networks())
    if op=='paired': return share(paired())
    if op=='audio': return share(dict(microphones=audio(True),speakers=audio(False)))
    if op=='panel' and value in ('audio','network','bluetooth','updates','feedback'):
        review('Open native controls?',value+' · Complete any changes in the opened window.')
        native.dispatch(con,'apps.launch',{'id':value},None)
        return 'Requested '+value+' controls. No settings or packages changed.'
    if op=='brightness' and re.fullmatch('[1-9][0-9]?|100',value):
        review('Adjust display backlight?',value+'%')
        native.dispatch(con,'system.brightness',{'value':int(value)},None)
        return 'Brightness set to '+value+'%.'
    if op in ('lock','restart','shutdown'):
        review('Confirm '+op+' on OS2121?', 'Save work first. This affects the running OS2121 session immediately.')
        native.dispatch(con,'system.power',{'action':op},lambda *_:True)
        return 'Requested '+op+'.'
    choices={'speaker':lambda:audio(False),'microphone':lambda:audio(True),
             'connect_network':networks,'connect_bluetooth':paired,'disconnect_bluetooth':paired}
    if op not in choices or not value or value.startswith('-'):
        raise ValueError('Choose one of the supported Settings controls.')
    target=choices[op]().get(value)
    if not target: raise ValueError('Select a listed device or saved connection.')
    review('Confirm '+op.replace('_',' ')+'?',target+'\n'+value)
    if choices[op]().get(value)!=target:
        raise ValueError('Device or connection changed.')
    if op in ('speaker','microphone'):
        kind='sink' if op=='speaker' else 'source'
        command('pactl','set-default-'+kind,value)
        if command('pactl','get-default-'+kind)!=value:
            raise ValueError('Default device did not change.')
    elif op=='connect_network':
        command('nmcli','--wait','20','connection','up','uuid',value)
    else:
        connect=op=='connect_bluetooth'
        command('bluetoothctl','--timeout','18','connect' if connect else 'disconnect',value)
        if ('Connected: yes' in command('bluetoothctl','info',value))!=connect:
            raise ValueError('Bluetooth did not confirm the change.')
    return 'Completed '+op.replace('_',' ')+'.'
