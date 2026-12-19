"""First-use connection check belongs to the app, never to offline Setup."""
from storage import read,update
from tts_settings import endpoint


def needs_check(settings):
    try:return settings.get('tts_verified_url')!=endpoint(settings.get('tts_url',''))
    except ValueError:return True


def remember_verified(root,url):
    def remember(settings):
        try:
            if endpoint(settings.get('tts_url',''))==url:settings['tts_verified_url']=url
        except ValueError:pass
    update(root/'settings.json',{},remember)


def first_open(app):
    if app.closing:return
    if app.alive() or app.dialog_open or app.scan_in_progress or app.scan_decision_pending:
        app.root.after(500,lambda:first_open(app));return
    from settings_windows import app_settings_root,background,tts_connection,show_tts
    root=app_settings_root(app);settings=read(root/'settings.json',{})
    if not needs_check(settings):return
    def done(ok,result):
        if ok and result['ready']:remember_verified(root,result['url']);return
        text=result['message'] if ok else str(result)
        def show():
            if app.closing:return
            if app.dialog_open or app.scan_in_progress or app.scan_decision_pending:
                app.root.after(500,show);return
            show_tts(app,notice='Lần mở đầu: chưa kết nối được TTS. Nhập URL và bấm Lưu địa chỉ. '+text)
        show()
    background(app.root,lambda:tts_connection(settings.get('tts_url','')),done)
