from pathlib import Path
import gi,json,os
gi.require_version('Gtk','3.0')
from gi.repository import Gtk
os.chdir(Path(__file__).resolve().parents[1])
theme=json.loads(Path('src/theme.json').read_text())
for key,v in theme['finishes'].items():
    root=Path('build/os2121-platform/usr/share/themes/Magnesium-'+key)
    for ver in ('gtk-3.0','gtk-4.0'):
        css=(root/ver/'gtk.css').read_text()
        assert css.count('/* Magnesium dialog tokens */')==1
        block=css.split('/* Magnesium dialog tokens */')[1]
        assert v['text'] in block and v['card-edge'] in block and v['surface-2'] in block and '$' not in block
        if ver=='gtk-3.0':Gtk.CssProvider().load_from_data(block.encode())
print('PASS six GTK3 prompt CSS blocks parsed and twelve GTK3/4 theme outputs checked. No live window.')
