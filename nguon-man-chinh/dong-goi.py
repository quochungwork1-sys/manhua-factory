"""Đóng màn chỉnh thành tool/edit_page.py. Gói cập nhật chỉ nhận tệp .py nên trang nằm trong đó."""
from pathlib import Path
H=Path(__file__).resolve().parent;doc=lambda n:(H/n).read_text(encoding='utf-8')
trang=doc('khung.html').replace('/*CSS*/',doc('kieu.css')).replace('/*JS*/',doc('app.js'))
if "'''" in trang or trang.endswith('\\'):raise SystemExit('Trang chứa ba dấu nháy')
dich=H.parent/'Project Edit Video/projects/000_system/tool/edit_page.py'
dich.write_text('"""Trang màn chỉnh. Tạo từ nguon-man-chinh/ bằng dong-goi.py, không sửa tay."""\nPAGE=r\'\'\''+trang+'\'\'\'\n',encoding='utf-8',newline='\n')
print(len(trang)//1024,'KB')
