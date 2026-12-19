"""Publish reviewed source references and a thumbnail prompt; never generates media."""
import json
from pathlib import Path
from PIL import Image, ImageOps


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def shot_image(project, shot):
    recipe = shot.get('recipe')
    if not recipe:
        with Image.open(project / shot['image']) as im:
            return ImageOps.exif_transpose(im).convert('RGB')
    from image_sources import source_crop
    return source_crop(project,recipe)


def publish(project, output):
    project, output = Path(project), Path(output)
    plan_path = project / 'thumbnail.json'
    job_file = next((project / name for name in ['execute.json','job.json','timeline.json'] if (project / name).exists()))
    job = read(job_file)
    plan = job.get('thumbnail') or (read(plan_path) if plan_path.exists() else None)
    if not plan:
        raise ValueError('Missing reviewed thumbnail plan: ' + str(project))
    indices = plan['shot_indices']
    if not 1 <= len(indices) <= 3 or len(set(indices)) != len(indices):
        raise ValueError('Select 1–3 distinct thumbnail references')
    output.parent.mkdir(parents=True, exist_ok=True)
    names = []
    for n, index in enumerate(indices, 1):
        image = shot_image(project, job['shots'][index])
        target = output.with_name(f'{output.stem}-thumb-ref-{n}.png')
        try:image.save(target)
        finally:image.close()
        names.append(target.name)
    prompt = build_prompt(job,output,names)
    output.with_name(output.stem+'-thumbnail-prompt.txt').write_text(prompt, encoding='utf-8-sig')
    return names


def build_prompt(job,output,names):
    output=Path(output)
    return f'''THUMBNAIL TRUYỆN TRANH 9:16

Tôi gửi kèm text lời review và ảnh tham chiếu cho video. Đọc nội dung để hiểu tình huống, mâu thuẫn và điểm gây tò mò, rồi thiết kế một thumbnail dọc 1080×1920 hoàn chỉnh. Chủ đề tham khảo: {job.get('title',output.parent.parent.name)}.
Text lời review: {output.with_suffix('.txt').name}
Ảnh tham chiếu: {', '.join(names)}

Tự chọn câu chữ tiếng Việt ngắn gọn, giật tít và gây tò mò dựa trên nội dung thật; không chép nguyên hook dài, không kể hết đáp án, không bịa sự kiện để câu view. Bạn tự quyết định câu nào hiệu quả nhất khi kết hợp text và hình, không bị khóa vào một câu có sẵn. Chỉ dùng một tiêu đề chính ngắn, có thể chia 2–3 dòng; tránh nhiều dòng chữ phụ.

Giữ nhận diện và thiết kế nhân vật từ ảnh: gương mặt, tóc, mắt, tỷ lệ, trang phục, phụ kiện, bảng màu và nét vẽ. Chọn khoảnh khắc/chủ thể rõ cảm xúc và đủ lớn; không thêm nhân vật, không ghép tình huống sai nguồn, không cắt cụt đầu/cằm hoặc che mắt/mặt. Nếu chỉ có một ảnh, dùng chính ảnh đó làm chủ đạo. Với 2–3 ảnh, chọn ảnh hợp ý tưởng nhất làm chủ đạo, ảnh còn lại hỗ trợ khi có ích; không nhồi đủ mọi ảnh hoặc nhân đôi cùng một người.

Thiết kế lại toàn bộ bố cục có tiền cảnh, chủ thể và hậu cảnh với phân lớp chiều sâu rõ. Sắp xếp điểm nhìn, ánh sáng, tương phản và nền để dẫn mắt vào nhân vật rồi tới chữ. Có thể tách chủ thể, xử lý hậu cảnh và thêm hiệu ứng vừa đủ phù hợp tình huống, nhưng không đổi cấu trúc nhân vật. Không để thumbnail trông như ảnh chụp nguyên trang nhiều panel với chữ đặt lên cho có.

Text đơn giản, dễ nhìn trên điện thoại nhưng có thiết kế, không quá cơ bản hoặc cầu kỳ. Chọn font đậm, phân cấp rõ, có thể nhấn ít từ khóa bằng màu; viền/bóng hoặc mảng nền mềm chỉ khi giúp đọc tốt, tránh hiệu ứng rối. Giữ đúng dấu tiếng Việt. Toàn khối chữ trong vùng y=57–76%, gần 2/3 chiều cao; cả chữ và hiệu ứng không vượt y=78%, cách đáy tối thiểu 22%, lề ngang ít nhất 7%. Điều chỉnh bố cục người để có chỗ cho chữ, không che mặt và không đẩy sát cạnh dưới.

Bỏ chữ thoại/watermark của panel khỏi bố cục mới khi có thể mà không đổi nhân vật; không tự thêm logo hoặc CTA. Trả thumbnail hoàn chỉnh, câu chữ do bạn lựa chọn theo text và ảnh đính kèm.
'''


def validate_plan(project, job):
    plan = job.get('thumbnail')
    sidecar = Path(project) / 'thumbnail.json'
    if not plan and sidecar.exists():
        plan = read(sidecar)
    if not plan or not plan.get('reviewed'):
        raise ValueError('Thumbnail needs a visually reviewed plan (thumbnail.json)')
    indices = plan.get('shot_indices', [])
    if not 1 <= len(indices) <= 3 or len(set(indices)) != len(indices):
        raise ValueError('Thumbnail requires 1–3 distinct reference shots')
    if 'text' in plan and (not isinstance(plan['text'],str) or len(plan['text'].split())>12):
        raise ValueError('Optional thumbnail text suggestion must be a short string')
    for index in indices:
        if not isinstance(index, int) or not 0 <= index < len(job['shots']):
            raise ValueError('Thumbnail shot index outside storyboard')
        with shot_image(Path(project), job['shots'][index]):pass
    return plan
