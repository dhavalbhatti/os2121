"""Restore only the personal desktop layout and visual settings."""
from common import database, note_event

VISUAL_KEYS = ('layout', 'finish', 'motion', 'scale', 'lastApp')


def reset_layout(con):
    con.executemany('DELETE FROM settings WHERE key=?', ((key,) for key in VISUAL_KEYS))
    note_event(con, 'Restored layout', 'Magnesium defaults')


def main():
    import gi
    gi.require_version('Gtk', '3.0')
    from gi.repository import Gtk
    dialog = Gtk.MessageDialog(message_type=Gtk.MessageType.QUESTION, text='Restore the Magnesium layout?')
    dialog.set_title('OS2121 Recovery')
    dialog.format_secondary_text('This restores window positions, appearance and display scale. Your documents, accounts, notes and saved apps stay on this device.')
    dialog.add_button('Cancel', Gtk.ResponseType.CANCEL)
    dialog.add_button('Restore layout', Gtk.ResponseType.OK)
    dialog.set_default_response(Gtk.ResponseType.CANCEL)
    result = dialog.run()
    dialog.destroy()
    if result == Gtk.ResponseType.OK:
        con = database()
        try:
            with con:
                reset_layout(con)
        finally:
            con.close()


if __name__ == '__main__':
    main()
