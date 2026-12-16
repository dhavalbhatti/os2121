"""Compile one local theme source into WebKit, GTK, X resources and Openbox assets."""
from pathlib import Path as P
import json,re,shutil
def generate(b):
    s=P('os2121-shell/usr/share/os2121/shell')
    dest=b/s
    base=P('base')/s
    theme=json.loads(P('src/theme.json').read_text())
    original=(base/'palette.css').read_text()
    css=[]
    def rules(selector,values):
        css.append(selector+' {\n'+''.join('  --'+key+': '+val+';\n' for key,val in values.items() if key!='shade')+'}\n')
    rules('html.eclipse.mg21',theme['common'])
    assert len(theme['finishes'])==6
    for name,v in theme['finishes'].items():
        assert set(v)==set(theme['finishes']['magnesium'])
        rules('html.eclipse.mg21[data-finish="'+name+'"]',v)
        gtk=b/'os2121-platform/usr/share/themes'/('Magnesium-'+name)
        assert (gtk/'color-scheme').read_text().strip()==v['shade']
        tokens=dict(theme_bg_color='surface',theme_fg_color='text',theme_text_color='text',theme_base_color='field',
                    theme_selected_bg_color='accent',theme_selected_fg_color='on-accent',borders='line',mg_panel='surface-2',
                    mg_muted='muted',mg_control='control',mg_selected='selected')
        for gen in ('gtk-3.0','gtk-4.0'):
            path=gtk/gen/'gtk.css'
            old=path.read_text()
            path.write_text(re.sub(r'@define-color (\w+) (#[\da-fA-F]+);',lambda m:'@define-color '+m[1]+' '+v[tokens[m[1]]]+';' if m[1] in tokens else m[0],old))
            # Compile compatible toolkit dialog rules from the same finish.
            rules_native=P('src/dialog.css.in').read_text()
            merged={**theme['common'],**v}
            block=re.sub(r'\$([a-z0-9-]+)',lambda m:merged[m[1]],rules_native)
            assert '$' not in block
            path.write_text(path.read_text().split('/* Magnesium dialog tokens */')[0].rstrip()+'\n'+block)
        old=dict(re.findall(r'--([a-z0-9-]+): ([^;]+);',original.split('data-finish="'+name+'"] {')[1].split('}')[0]))
        sub={old[k]:v[k] for k in tokens.values() if old[k]!=v[k]}
        for rel in ('preview.css','openbox-3/themerc','Xresources'):
            path=gtk/rel
            path.write_text(re.sub(r'#[0-9a-fA-F]{6}\b',lambda m:sub.get(m[0],m[0]),path.read_text()))
    (dest/'palette.css').write_text('/* Generated from theme.json. */\n'+''.join(css))
