"""Generate OS2121 toolkit themes from the desktop's Appearance palettes."""
from pathlib import Path
import re
from string import Template

TEMPLATES = Path(__file__).resolve().parent / 'themes'
COLORS = {
    'theme_bg_color': 'surface', 'theme_fg_color': 'text',
    'theme_base_color': 'field', 'theme_text_color': 'text',
    'theme_selected_bg_color': 'accent', 'theme_selected_fg_color': 'on-accent',
    'borders': 'line', 'mg_panel': 'surface-2', 'mg_muted': 'muted',
    'mg_control': 'control', 'mg_selected': 'selected',
}


def install_finishes(staged, stylesheet):
    rules = (TEMPLATES / 'gtk.css').read_text()
    decorations = Template((TEMPLATES / 'themerc').read_text())
    installed = set()
    for name, body in re.findall(r':root\[data-finish="([a-z-]+)"\]\s*\{([^}]+)\}', stylesheet.read_text()):
        tokens = dict(re.findall(r'--([a-z0-9-]+):\s*([^;]+);', body))
        if 'surface' not in tokens:
            continue
        scheme = re.search(r'color-scheme:\s*(light|dark);', body)[1]
        installed.add(name)
        theme = staged / 'usr/share/themes' / ('Magnesium-' + name)
        definitions = ''.join(f'@define-color {key} {tokens[token]};\n' for key, token in COLORS.items())
        bases = {'gtk-3.0': 'Adwaita/gtk-contained' + ('-dark' if scheme == 'dark' else ''),
                 'gtk-4.0': 'Default/Default-' + scheme}
        for version, base in bases.items():
            directory = theme / version
            directory.mkdir(parents=True, exist_ok=True)
            css = f'@import url("resource:///org/gtk/libgtk/theme/{base}.css");\n'
            # GTK 3 lacks :focus-within. Keep its entry:focus equivalent.
            css += definitions + (rules.replace(', entry:focus-within', '') if version == 'gtk-3.0' else rules)
            (directory / 'gtk.css').write_text(css)
            (directory / 'gtk-dark.css').symlink_to('gtk.css')
        ob = theme / 'openbox-3'
        ob.mkdir()
        (ob / 'themerc').write_text(decorations.substitute(
            tokens, panel=tokens['surface-2'], ink=tokens['on-accent']))
        (theme / 'color-scheme').write_text(scheme + '\n')
        # The local, script-free document viewer can refresh its CSS without
        # reloading the file or losing its scroll position.
        preview = ''.join(f'--{key}: {tokens[key]} !important; ' for key in ('surface', 'text', 'line', 'muted'))
        (theme / 'preview.css').write_text(':root { ' + preview + 'color-scheme: ' + scheme + ' !important; }\n')
        resources = {'XTerm*VT100.background': 'field', 'XTerm*VT100.foreground': 'text',
                     'XTerm*VT100.cursorColor': 'accent', 'Xmessage*background': 'surface',
                     'Xmessage*foreground': 'text', 'Xmessage*borderColor': 'line'}
        (theme / 'Xresources').write_text(''.join(f'{key}: {tokens[token]}\n' for key, token in resources.items()))
    if not installed:
        raise ValueError('Missing desktop finishes')
