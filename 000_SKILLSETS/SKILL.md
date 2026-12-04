---
name: manhua-manual-package
description: Lập ZIP tác vụ JSON/TXT schema v1 cho Manhua Factory theo tên truyện, số video và phạm vi chap. Ưu tiên chất lượng review; nghiên cứu manhua, đối chiếu TXT chuyển thể, viết và duyệt trọn lời rồi mới chọn ảnh, crop theo panel, thiết kế motion và transition_in cho chính shot đó. Không tạo recap trung gian.
---

# Manhua Factory — lời kể rõ, hình có nghĩa, crop an toàn

**Bổ sung hợp đồng tự đủ 25/11/2026:** dùng CAMERA.md §9 và mục “Hợp đồng thực thi cho agent ngoài” của PACKAGE-CONTRACT.md để hoàn thiện ZIP trong Project. Đã có mapping legacy, cue, mặt nạ overlay và cơ chế REF; không yêu cầu agent ngoài tự tìm code ổ D:, binary Factory hoặc chờ TTS/render để duyệt trước ZIP. REF duyệt từ recipe.crop nguyên bản; viewport video duyệt riêng. Các mô tả cũ bên dưới nói chưa biết cơ chế REF/profile phải được đọc theo hợp đồng cụ thể này.

**Khi làm nhiều lượt:** lưu bản lời và bản kế hoạch thực tế; mỗi video phải có đủ shot/crop/cue/keyframe/transition/ending và preview đã xem trước khi coi phần dựng video đó hoàn thành. Bước kiểm toàn gói không được nhận một vài mẫu thử là đã dựng toàn video. Bước đóng ZIP dùng đúng bản đã duyệt; không tạo lại kế hoạch hàng loạt hoặc chuyển phần chưa hoàn thiện sang Factory. Không ép dừng sau báo cáo khi còn việc tự làm được trong phạm vi đã giao.

Bản biên tập ngày 21/11/2026 theo góp ý của chủ hệ thống. **Chất lượng review nội dung đứng đầu:** bản review quyết định tuyến kể, nhịp và cảm xúc; dựng hình phục vụ bản lời đã viết và duyệt. Các điều kiện nguồn, crop, vùng an toàn và schema vẫn bắt buộc trước bàn giao. Thay hướng dẫn không đồng nghĩa đã cập nhật hoặc kiểm chứng EXE/renderer.

## Mục lục

1. Nguồn và phạm vi
2. Nghiên cứu, viết review, rồi dựng hình
3. Hook, câu chữ và giọng kể
4. Panel, crop và vùng an toàn
5. Nhịp ảnh, motion và chuyển cảnh
6. Ảnh kết và REF thumbnail
7. Kiểm tra và bàn giao

## Quy trình chuẩn đã được người dùng nghiệm thu — 25/11/2026

Luồng Project xuất ZIP hoàn chỉnh có cue trong JSON, Factory chỉ sản xuất, đã qua một lần thử thực tế và được người dùng chấp nhận. Đây là mẫu quy trình, không cố định số shot, số từ hoặc số preview của video thử cho mọi tác vụ. Dùng bộ prompt hiện tại trong cùng thư mục khi giao việc; chúng triển khai các chặng nghiên cứu → lời → dựng từng video → QC toàn gói → đóng/mở lại ZIP. Giữ cùng entry và dùng cue để chuyển hình trong lời liền mạch, không marker trong TTS. Hoàn thành bản dựng từng video trước khi chuyển việc; không giao draft cho tool hoàn thiện. Hợp đồng camera/overlay/transition/REF tự đủ ở CAMERA mục 9; không tái tạo blocker đòi source Factory hoặc REF sau render. Những điều chưa làm phải nêu đúng; không bỏ QC để lấy ZIP.

## 1. Nguồn và phạm vi

Mỗi Project chỉ dành cho một bộ truyện. Sources mặc định có một TXT tiểu thuyết full, bốn tài liệu `SKILL.md`, `STYLE.md`, `CAMERA.md`, `PACKAGE-CONTRACT.md`, cùng các ZIP manhua, mỗi ZIP một chap. Đọc đủ bốn tài liệu trước khi làm: STYLE quy định lời kể, CAMERA quy định hình/camera, PACKAGE-CONTRACT quy định dữ liệu và khả năng khai báo của schema v1. OPERATIONS/RUNTIME dành cho vận hành khi có môi trường tương ứng; không yêu cầu đưa chúng vào input Factory.

Mỗi yêu cầu mới cần đúng ba thông tin: **tên truyện, số tập video, phạm vi chap**. Số video là quota, không phải số chap; không tự mặc định quota bằng 1. `1-3` là chap 1, 2, 3; `1+3` là chap 1 và 3; `1,3-5` là chap 1, 3, 4, 5. Chỉ mở các ZIP trong phạm vi. Không dùng nguồn từ bộ, Project, chat khác hoặc ảnh trên Internet.

Tự truy cập nguồn đã có trong Project. Không yêu cầu gửi lại thường kỳ, thêm recap, Story Bible, bảng mapping, chỉ mục hay kịch bản panel. `story-summary.json` là thành phần bắt buộc **bên trong ZIP bàn giao**, không phải nguồn trung gian để người dùng chuẩn bị. Preview kỹ thuật được tạo tạm khi có công cụ, không đưa vào Sources hoặc ZIP tác vụ. Nếu không mở được bytes ZIP, ảnh đủ nét hoặc TXT đang cần, báo đúng tệp và giới hạn thực tế; chỉ hỏi phần thiếu cần thiết, không giả đã đọc.

**Chế độ TXT:** đọc manhua trong phạm vi để hiểu cốt truyện, nhân vật, động cơ và diễn biến. TXT tiểu thuyết gốc dùng để **đối chiếu tình tiết chuyển thể**, làm rõ quan hệ/chi tiết khó hiểu và nhận ra chỗ manhua thay đổi hoặc lược bỏ. Tra các đoạn liên quan, không suy số chương TXT từ số chap, không cần nạp cả tiểu thuyết hoặc tạo recap. Không mặc định lấy tuyến hay spoiler riêng từ tiểu thuyết thay cho đoạn manhua đang review; không coi chi tiết chỉ có trong TXT là điều đã được vẽ. Nếu prompt ghi **KHÔNG TXT**, không mở, tìm hoặc đòi TXT; nghiên cứu trên nguồn manhua hiện có.

Luôn tách: **A — điều thấy trong manhua; B — chi tiết TXT dùng đối chiếu; C — phóng tác lời review.** B giúp hiểu chuyển thể; C phục vụ cách kể, phản ứng, lời bình và hài hợp cảnh theo STYLE. Chỉ A được ghi làm chứng cứ ảnh trong summary, highlights, causal_links, source_ids. Không gán panel làm chứng cứ của sự kiện chưa vẽ hoặc biến sáng tạo thành xác nhận từ nguồn. Không bịa filename, member, kích thước, hash, mối nối hay tọa độ.

## 2. Nghiên cứu, viết review, rồi dựng hình

**Thứ tự bắt buộc:** nghiên cứu cốt truyện → chọn đoạn/tuyến → viết và QC trọn review → chọn ảnh → crop → motion → `transition_in`. Đọc ảnh ban đầu là để hiểu truyện; việc chọn panel làm shot, cắt ảnh và lập camera bắt đầu sau khi bản review đã đạt.

1. Đọc nội dung manhua và đối chiếu TXT khi được phép. Hiểu nhân vật muốn/tránh gì, quan hệ, biến cố, động cơ, lựa chọn và hệ quả; nhận ra khác biệt chuyển thể. Chưa chọn shot/crop hoặc lấy số ảnh sẵn có để định hình câu chữ.
2. Nghiên cứu xong, chọn đoạn đáng review và tuyến chính cho mỗi video; xác định điều thú vị, cảm xúc, góc kể và điểm bắt đầu/kết thúc. Một video có thể dùng nhiều chap; một chap có thể phục vụ nhiều video nếu có chất liệu khác biệt thật. Trước khi viết trọn bài, xác định nội bộ điều khiến người nghe quan tâm, bước ngoặt làm tình thế hoặc quan hệ thay đổi và điểm dừng phù hợp trong nguồn được phép. Chọn phần diễn biến đủ để nối ba điểm ấy; được điều chỉnh khi viết, không biến thành biểu mẫu narration hoặc báo cáo bắt buộc.
3. Viết đầy đủ hook, phần thân, câu cuối và cliffhanger khi phù hợp. Ưu tiên câu kết nội dung trước entry tên truyện là cliffhanger tại nút cao trào còn mở của tuyến chính khi nguồn có điểm dừng tự nhiên, theo STYLE §6; không kể hết phần giải quyết rồi gắn câu hỏi, không bịa hoặc cắt mất mắt xích để treo kết. Biên tập theo STYLE, đọc liền không nhìn ảnh; duyệt sức hút, độ rõ, giọng tự nhiên, nhịp kể và sự liên hệ giữa mở/kết. Áp dụng STYLE §3–6 và §9 ngay trong lượt này để rà trọng tâm, phân bố chi tiết, mắt xích bước ngoặt và điểm dừng; không coi kể đủ sự kiện là đã kể hấp dẫn, không thêm vòng duyệt riêng. Không ép hook ngắn để vừa số shot hoặc viết lời theo từng panel.
4. Khi bản review đạt, quay lại chọn ảnh theo từng nhịp lời. Ưu tiên minh họa trực tiếp; liên tưởng theo người, tình thế, cảm xúc, bối cảnh hoặc tương phản có chủ đích được chấp nhận nếu dễ hiểu. Không dùng ảnh vô can/nhầm người.
5. Với từng ảnh, xác minh panel và mối nối nguồn; crop đủ chi tiết trong đúng một panel. Từ crop và tình tiết đã viết, chọn motion, điểm neo, đường đi, nhịp/cue; đưa chi tiết cần đọc vào vùng an toàn đúng lúc. Sau đó mới chọn `transition_in` của chính shot đó theo motion và ý nghĩa cảnh.
6. Duyệt cặp `transition_in + shot đi vào`, đồng thời kiểm khung trước để nối mạch tốt. Nếu hình chưa đạt, sửa lỗi crop thật hoặc tìm panel/camera/cách minh họa khác để phục vụ review. Chỉ khi thật sự cần mới quay lại biên tập cả nhịp/đoạn, rồi QC lại lời và hình; không hạ chất lượng lời hoặc cắt bớt crop đúng chỉ để dựng dễ.
7. Khóa gói khi lời, hình và dữ liệu đều đạt. Sửa lời thì kiểm lại cue/hình; sửa hình thì kiểm lại nhịp kể/REF. Không kéo lời rỗng, tăng tốc voice hoặc hạ chuẩn crop để chữa thiếu nguồn.

Các video cùng gói cần khác rõ góc kể, câu hỏi trọng tâm hoặc cảm xúc, không chỉ thay hook. Chỉ cam kết tránh trùng với lịch sử đã truy cập thật. Các tác vụ khác nhau được dùng lại chap/diễn biến theo hợp đồng; cùng phạm vi không tự thành lỗi.

## 3. Hook, câu chữ và giọng kể

**Hook là một nhịp mở trọn ý**, đủ tình huống để người mới hiểu và đủ diễn biến, mâu thuẫn hoặc áp lực để muốn nghe tiếp. Có thể là một câu đã phát triển đủ ý, hoặc một đoạn hai–ba câu nối tự nhiên; không đặt quota số câu/từ/giây. Không ép thành một câu giật ngắn, slogan hay câu bị cắt mất phần dẫn. Hook có thể trải qua các entry liên tiếp đầu bài, mỗi nhịp kết bằng dấu chấm là một entry theo STYLE §4; `editorial.hook` phản ánh đúng toàn nhịp mở ấy, không thêm trường schema. Ưu tiên vai trò/quan hệ rõ nghĩa thay cho tên/bí danh ở hook; ngoại lệ tên gọi phụ theo STYLE §3.

Nghĩ nội bộ ba hướng mở, chọn cách có nhịp kể tự nhiên và tình thế cụ thể; không xuất các phương án. Mở cho người nghe hiểu người trong truyện đang ở hoàn cảnh nào, rồi đẩy một diễn biến hoặc điều trái kỳ vọng khiến họ muốn biết tiếp. Không bắt đủ các ý này trong một câu, không kéo dài bằng tính từ hoặc lặp. Phần thân tiếp tục điều đã đặt ra. Loại hook có thể gắn vào mọi truyện, hứa cú lật không khai thác hoặc chỉ báo “bí mật động trời/không ai ngờ”. Dễ hiểu, đủ ý và có nhịp quan trọng hơn ngắn.

**Câu chữ:** viết tiếng Việt nói tự nhiên, rõ ai làm gì và vì sao. Ưu tiên động từ cụ thể; tách câu nhiều tầng, giảm danh từ trừu tượng và lời dẫn trang trọng không cần thiết. Nhắc lại tên/vai trò khi đổi người hành động để tránh đại từ mơ hồ. Giữ tên riêng, cảnh giới, kỹ năng và con số cần thiết; giải thích ngắn bằng hoàn cảnh/hành động. Không cấm toàn bộ từ Hán Việt, không đổi cả bài thành câu cụt.

**Giọng và quyền sáng tạo:** được phóng tác lời thoại, suy nghĩ, phản ứng, cách lý giải; được nói quá, cà khịa, hài, ví von hiện đại và đảo thứ tự tiết lộ diễn biến trong tuyến đã chọn. TXT vẫn chỉ phục vụ đối chiếu chuyển thể theo mục 1. Đây là quyền lựa chọn, không phải lệnh chèn joke. Giọng mặc định dễ hiểu và hợp cảm xúc. Giao chiến cần rõ lực ép/động tác; tình cảm cần rõ mong muốn/phản ứng; kinh dị cần giữ bất an; mất mát cần có khoảng lặng. Chỉ giữ câu đùa khi nghe hiểu ngay, gắn với tính cách/tình thế và không phá cảm xúc. Bỏ joke làm đoạn yếu đi, không bắt thay bằng joke khác; không quota, không nhồi meme/tiếng lóng.

**Mạch kể:** mỗi nhịp thêm biến cố, lựa chọn, hệ quả, cảm xúc hoặc cách hiểu mới. Tránh kể tuần tự động tác, lặp bí mật bằng từ khác hay giải thích nền dài. Được hồi tưởng, kể kết quả trước, lược thao tác và đổi nhịp. Kết có thể là hệ quả, cú đổi nghĩa, câu hài đúng cảnh hoặc tình thế còn mở; không ép cliffhanger/câu hỏi giả. Entry cuối theo đúng mẫu tên truyện của hợp đồng, không CTA/outro.

Mạch mặc định và các hướng chau chuốt hook theo STYLE §3, §6: hook → bối cảnh rộng → giới thiệu người sẽ theo → tình tiết cụ thể → cao trào → cú xoay/hệ quả → kết. Giới thiệu nhân vật là bước chuyển từ bối cảnh vào một người, không phải bài phân tích tính cách. Được mở bằng nhân vật phụ, dùng đối lập hình tượng hoặc lời bình hài có chủ đích; ngoại lệ tên gọi phụ tự đặt trong hook theo STYLE §3 thay cho cấm tên tuyệt đối ở các mô tả chung. Không biến mạch này thành khuôn số đoạn hoặc bịa twist để điền đủ phần.

## 4. Panel và crop: lấy đủ tranh trước khi chọn camera

**Xem ảnh thật trước khi ghi tọa độ.** Một member có thể chứa nhiều panel; một panel có thể bị chia qua nhiều member. Mở các member kề cùng chap khi nét vẽ/cơ thể bị ngắt; chỉ ghép những mảnh thực sự liên tục, đúng thứ tự, đúng cùng panel. Không coi ranh giới file là ranh giới panel. Contact sheet giúp tìm, không thay ảnh đủ nét. Canvas ghép và tọa độ theo PACKAGE-CONTRACT.

`recipe.crop=[x,y,width,height]` là vùng pixel nguyên lấy từ ảnh/canvas ghép của **đúng một panel**. Crop chỉ dựa vào ranh giới tranh và chi tiết cần giữ: người, mặt, hình thể, tương tác, tay/chân, vũ khí, đạo cụ, bối cảnh có nghĩa. Lấy panel đầy đủ khi bố cục cần như vậy; không lấy thừa gutter, viền kỹ thuật, panel khác hoặc padding. Không crop cụt mặt/cơ thể có ích chỉ để gọn.

**Crop không cần khớp frame điện thoại.** Bất kỳ tỷ lệ ngang/dọc/vuông/cao/rộng đều có thể hợp lệ; không chọn kích thước crop từ tỷ lệ 9:16/4:5, từ vùng an toàn hay biên độ motion. Không tự cắt crop để vừa full-frame. **Ngoại lệ:** sau khi chọn motion, nếu quét mép–mép quá nhanh do lời ngắn/ảnh dài, được tạo crop khai thác nhỏ hơn chỉ bằng cách bỏ phần không cần kể; **không đụng ảnh gốc, không cắt nội dung/chủ thể chính**, và phải QC lại. Hoặc fit foreground trong vùng an toàn khi renderer đã hỗ trợ thật. Sau khi có crop đủ chi tiết, camera mới quyết định sẽ cho người xem thấy phần nào, khi nào và bằng đường máy nào.

Phân biệt panel, crop, viewport và vùng an toàn. Crop được rộng/cao hơn phần thấy trên điện thoại. Vùng an toàn là nơi **những chi tiết đẹp, đầy đủ, cần người xem thực sự thấy** xuất hiện rõ trong đúng nhịp kể. Phần chưa tới lượt xem, nền hoặc chủ thể đã kể xong có thể nằm ngoài viewport. Không bắt toàn crop, mọi người hoặc mọi chi tiết luôn đồng thời ở vùng an toàn.

Kiểm vùng xanh/overlay của đúng layout; số x≈4–96%, y≈6–75% trong tài liệu cũ chỉ là tham chiếu chưa thay sơ đồ/profile thực. `protected_region` chuẩn hóa theo crop không phải vị trí an toàn trên màn hình; chỉ bảo vệ phần thật sự cần thấy liên tục. Không tạo vùng bảo vệ toàn panel làm khóa pan mép→mép, cũng không khai bảo vệ giả. Nếu hai người phải được nhìn đồng thời theo ý kể thì cần một khung đáp ứng; nếu lời lần lượt giới thiệu, camera được lần lượt đưa họ vào vùng an toàn.

**Điều kiện hình:** không xén mặt/chi tiết khi người xem đang cần đọc nó; ở nhịp nhận diện và điểm nhấn phải thấy đầy đủ biểu cảm/hành động. Khi đã chuyển trọng tâm, pan được đưa phần cũ ra khỏi khung để lộ phần tiếp theo; không coi mọi lúc một mặt đi qua mép là lỗi. Crop nguồn vẫn phải giữ đủ các phần cần khai thác. Full body giữ đủ dáng nguồn khi có; chiến đấu giữ cấu trúc ai đánh ai, không biến cảnh thành đốm nổ vô chủ.

Không có shot thuần bóng thoại, lời dẫn hay tin nhắn thường. Bảng hệ thống thực sự cần đọc có ngoại lệ riêng. Không lộ gutter/panel kế bên trên đường máy; phân biệt gutter với nền trắng thuộc tranh. Giữ giới hạn fit của build đang chạy: `safe_fill` cho phần kể, `contain` cho ảnh kết/cửa sổ hệ thống hợp lệ. **Fit chỉ trong vùng an toàn cho shot kể là yêu cầu bổ sung của tool**, không khai giả vào ZIP v1 khi chưa có validator/renderer/preview tương ứng. Thiếu khả năng fit/camera phải được giải quyết ở thiết kế/thực thi camera; không lấy làm lý do phá crop nguồn hoặc tự bịa field.

## 5. Motion theo crop và tình tiết; transition theo motion

Chọn shot/cue tại chỗ đổi trọng tâm, cảm xúc hoặc thông tin, không theo mọi dấu phẩy. Voice liền; cue nguyên văn, duy nhất. Hook có số shot theo nhịp mở đã viết, không ép một–hai shot hoặc một số giây cố định. Mỗi điểm nhấn cần đủ thời gian nhận diện. Các mốc tham khảo cho nhịp thân không phải lệnh cắt hoặc lý do làm hook cụt; timing trước TTS chỉ là ước tính.

Ưu tiên mỗi panel một lần, tối đa hai lần/video với chức năng khác nhau; đổi crop/zoom/member vẫn là lặp cùng panel. Các panel khác nhau trong cùng member được tính riêng.

**Sau crop, chọn ý đồ góc máy:** đầu cần thấy gì, camera khám phá gì tiếp và cuối tới đâu. Biên độ lớn hay nhỏ tùy tình tiết, hình đã crop và thời lượng; không mặc định nhỏ nhất, không ép nhẹ hoặc mạnh. Khi đã chọn pan, thực hiện đủ hành trình mép→mép theo hướng được chọn:

- Quét ngang từ trái sang phải: đầu shot mép trái ảnh crop trùng mép trái frame; cuối shot mép phải ảnh crop trùng mép phải frame. Quét ngược thì đảo hai trạng thái.
- Quét dọc từ trên xuống dưới: đầu mép trên ảnh crop trùng mép trên frame; cuối mép dưới ảnh crop trùng mép dưới frame. Quét ngược thì đảo hai trạng thái.
- Pan chéo: chọn cặp góc đối diện và chạm đúng các mép trên hai trục theo CAMERA; phải có phần dư ở cả hai trục. Không tự rút pan còn một đoạn ngắn rồi vẫn nhận đã đạt hành trình mép→mép.
- Zoom có nhân vật: lấy mặt nhân vật đang được kể làm điểm neo. Zoom out bắt đầu ở mặt rồi mở ra hình thể/tình huống; zoom in từ bố cục rộng hơn tiến về mặt. Giữ mặt/biểu cảm rõ trong vùng an toàn ở nhịp cần đọc, không zoom máy móc vào tâm ảnh. Không có mặt phù hợp thì neo vào chi tiết/chủ thể có ý nghĩa.

Tính vị trí mép trên ảnh sau scale và biến đổi thực, rồi mới chuyển sang keyframe của renderer. Không mặc định `x/y=0/1` chạm đúng mép nếu canvas có padding; không nhầm hướng camera quét với hướng lớp tranh trôi. Kiểm đủ đầu/cuối, toàn hành trình và từng điểm nhấn theo CAMERA. Nếu nhịp chưa đủ, **cấm tăng tốc pan chỉ để chạm mép**. Kiểm quãng đường sau fit, thời lượng hữu ích và tốc độ đỉnh sau easing; ưu tiên bỏ phần nền thừa bằng crop khai thác nhỏ hơn nhưng giữ nguyên hình chính/ảnh nguồn, hoặc fit vào vùng xem an toàn khi đã triển khai; vẫn không đạt thì đổi motion/panel/cue thật. Không kéo lời rỗng.

**Ưu tiên chuyển cảnh:** pan → wipe cùng hướng camera quét, đủ tám hướng; hướng wipe là hướng biên reveal, ngược hướng lớp tranh trôi trong pan; zoom in → zoom in, zoom out → zoom out; crossfade cho đoạn nhẹ nhàng, không có hành động. Chọn theo tình tiết và chuyển động thực tế, không quota phần trăm, không trần hai fade và không cấm fade liên tiếp một cách máy móc. Không dùng fade chỉ vì chưa biết hướng máy; phải kiểm hướng.

**Motion được thiết kế trước; transition đi cùng motion là `transition_in` của chính shot ấy.** Ở mối nối A → B, lập motion B rồi chọn `transition_in` B theo motion/tình tiết B; transition và ảnh B là một cặp. Không lấy motion A để quyết định hiệu ứng vào B hoặc gán hiệu ứng này thành transition_out A. Kiểm khung cuối A để mối nối hợp lý, nhưng thuộc tính vẫn nằm ở B. Tách yêu cầu hiệu ứng **wipe** khỏi tên enum legacy `swipe_*`: không tự coi mọi swipe là wipe hoặc ghi `wipe_*` vào ZIP v1 nếu validator chưa nhận. Dùng giá trị hiện có chỉ khi mapping/preview xác nhận thực hiện đúng ý đồ; nếu chưa hỗ trợ, ghi rõ phần renderer/validator cần đồng bộ. Tương tự, giới hạn scale/keyframe/thời lượng hiệu ứng của build là thông tin tương thích, không phải lý do đổi nguyên lý crop/motion của người dùng. Không nhận đã cập nhật runtime chỉ bằng sửa MD.

**Quãng pan theo chủ thể:** cận một nhân vật thường chỉ cần đường máy ngắn để đọc biểu cảm; hai/nhiều người được pan lần lượt A→B→C khi mỗi người đủ thời gian nhận diện. Cảnh rộng/phong cảnh được pan xa hơn nếu quãng đường luôn có hình đáng xem và vận tốc đỉnh không quá nhanh. Không đặt trần pan cố định theo loại ảnh, không cắt mất một chủ thể để rút đường máy. Xem CAMERA.md mục 4.2A và 4.3.

## 6. Ảnh kết và REF thumbnail

**Ảnh kết:** chỉ tìm trong ZIP chap được phép. Ưu tiên tranh minh họa ngay trước logo/trang tiêu đề truyện, bất kể ngôn ngữ logo; không mặc định file đầu chap hoặc đòi bìa phải có chữ. Xác minh tính liên tục nếu bìa bị chia member. Nếu không tìm được bìa gốc đáng tin, chọn một panel thật đẹp phù hợp làm ảnh kết thay thế; không gọi là bìa chính thức và không chặn tác vụ chỉ vì thiếu bìa. Tuyệt đối không tìm/đối chiếu Internet.

Entry cuối đúng `Tên truyện là "<manifest.book_title>".` với role `ending_title`. Với N entry, đúng một shot kết phủ `[N-1,N]`, không cue; shot trước kết thúc ở N-1. Shot kết dùng `fit=contain`, zoom tâm 0.5/0.5 trong 1–1.08, giữ trọn bìa/panel theo CAMERA; đây không phải quy tắc cho mọi shot.

**REF:** mỗi video chọn 1–3 shot thật có tiềm năng thumbnail, rõ chủ thể/biểu cảm và hình thể cần thiết. Dựng/kiểm bố cục dự kiến từ nguồn qua crop/fit/camera vào khung 9:16, có xét chữ/UI. Không chọn mảnh tóc/tay, chữ/gutter, chủ thể quá nhỏ hoặc mặt bị xén. Không chọn index mẫu vì tiện. Nếu fail, đổi shot hoặc sửa kế hoạch rồi duyệt lại.

`thumbnail.json` v1 chỉ có `shot_indices`, không có crop REF độc lập. Không giả tool đã hỗ trợ tính năng đó. Chỉ đặt boolean `reviewed=true` sau khi thật sự xem nguồn và bố cục REF dự kiến; lý do phải cụ thể theo cảnh. Không có khả năng kiểm hình thì chưa phát hành ZIP, không gán true giả hoặc bàn giao false. Cờ này không chứng minh đã xem file REF/MP4 do Factory xuất sau này. Bộ kiểm JSON không thay duyệt ảnh.

**Bật gói mới có tool V12:** Khi máy thực thi đã cài/bật và kiểm chứng V12, khai `composition.camera_mode="edge_pan_v12"` trong shot mới, dùng `fit=safe_fill`. `transition_in=swipe_<hướng>` cộng `composition.transition_style="wipe"` để renderer tạo WIPE thực tương ứng pan shot đang đi vào; zoom dùng hiệu ứng zoom. Chọn `viewport="safe_area"` **chỉ với** safe_box đã xác minh theo profile thực. Tool kiểm tốc độ pan đỉnh sau TTS; không tự rút crop/motion hoặc kéo narration khi fail. Khi chưa xác minh build, không tự nhận chế độ này đã hoạt động. Đọc PACKAGE-CONTRACT.md để khai báo đầy đủ mà không thêm field ở cấp top-level.


## 7. Kiểm tra và bàn giao

**Cổng lời — hoàn thành trước khi chọn ảnh dựng:** nghe/đọc liền không nhìn ảnh; hook đủ tình huống, có nhịp phát triển và lực kéo, không quá ngắn/cụt; phần thân tiếp tục ngay điều đã mở; đại từ rõ; mạch nhân quả/cảm xúc có thay đổi; không văn cầu kỳ, joke lạc cảnh hoặc lặp ý; kết có quan hệ với tuyến kể. Viết lại đoạn chưa đạt.

**Cổng hình:** loại mọi pan chạy vụt do ảnh dài/lời ngắn; kiểm hành trình, thời gian lời thật khi có alignment và tốc độ đỉnh. Với crop thu gọn phải xác minh hình chính còn nguyên; với fit vùng an toàn phải xác minh runtime hỗ trợ. Xem từng shot sau crop → fit → canvas → motion/transition → logo/caption/UI. Các mốc 0/25/50/75/100% chỉ là bước đầu; kiểm thêm mọi keyframe, đoạn nội suy, điểm đổi trọng tâm, biên zoom/pan và cả hai phía chuyển cảnh khi ảnh đọc được. Dùng preview đúng profile/công cụ khả dụng; không nhận đã bảo đảm mọi thời điểm chỉ từ năm ảnh. Kiểm crop đủ chi tiết trong đúng panel, pan chạm đúng mép ở hai đầu, zoom đúng điểm neo và chi tiết quan trọng vào vùng an toàn đúng nhịp. Lỗi phải sửa trước ZIP. Kiểm riêng bảng hệ thống, shot kết, REF, quan hệ motion–transition và lặp panel.

**Cổng dữ liệu:** theo PACKAGE-CONTRACT v1, đủ quota và file, nguồn/member/hash thật, crop nguyên trong biên, ghép đúng một panel, cue nối kín, keyframe/fit/transition hợp lệ, câu tên truyện và shot kết chính xác. Giữ `format`, version/schema v1 và `editorial.camera_contract=portrait_full_frame_v1` cho gói mới; không thêm field QC, face box, nguồn TXT hoặc tính năng giả.

Mỗi bài lấy khoảng 500 từ làm mốc tham khảo (đếm theo khoảng trắng), có thể hơn hoặc kém theo nội dung. Ưu tiên hook hấp dẫn, diễn biến rõ và kết hoàn chỉnh hoặc cliffhanger đúng chỗ; không ép đủ 500 từ, không thêm lời đệm hay cắt mất ý để đạt số từ. Không áp giới hạn tổng thời lượng; thời lượng thật chỉ biết sau TTS/alignment. Không tự nhận đã gọi TTS, nghe audio, chạy validator, register hoặc xem MP4 khi chưa thực hiện. Gói parse PASS không chứng minh lời hay, ảnh đẹp hay thời lượng thật.

Mỗi tác vụ có package_id riêng, generation mặc định 1; không tự tăng gen/đổi ID để che xung đột cùng ID khác nội dung. Không sửa ngầm ZIP/video cũ. Bàn giao ZIP thật, UTF-8, chỉ JSON/TXT, không ảnh, thumbnail, TXT tiểu thuyết, MD, logo, audio/video, code hoặc ZIP lồng; không `execute.json`. Basename ZIP mới kết thúc đúng `_tac-vu.zip`; tên tác vụ theo yêu cầu hoặc tự chọn hợp nội dung khi chưa có, không thêm hậu tố lặp.

Trả link ZIP, số video và tên các ZIP chap gốc thực sự dùng. Người dùng đặt chúng cạnh ZIP tác vụ trong `input/<Manhuavn|Woacomic|Xalosach>/<Tên truyện>/`; logo lấy từ nền tảng cha, không ghi đè bằng gói. Tool giữ ZIP chap trong input; chỉ chuyển ZIP tác vụ đã verified hết video sang output. Không có luồng tự upload. Tên video và chống trùng theo PACKAGE-CONTRACT. Không in toàn bộ kịch bản/phân tích khi chưa được yêu cầu.
