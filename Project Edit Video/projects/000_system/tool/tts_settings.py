"""Validate editable LAN TTS endpoints without making a generation request."""
from urllib.parse import urlsplit

DEFAULT_URL='http://192.168.1.67:8002/api2/convert-tts'

def endpoint(value):
    value=value.strip().rstrip('/')
    try:
        parts=urlsplit(value)
        port=parts.port
    except ValueError as exc:raise ValueError('Địa chỉ hoặc cổng TTS không hợp lệ') from exc
    if parts.scheme not in {'http','https'} or not parts.hostname or parts.username or parts.password or parts.query or parts.fragment:
        raise ValueError('Nhập URL HTTP/HTTPS của TTS, không có tài khoản hoặc query')
    if parts.path in {'','/'}:value+='/api2/convert-tts'
    elif parts.path!='/api2/convert-tts':raise ValueError('Đường dẫn TTS phải là /api2/convert-tts')
    return value
