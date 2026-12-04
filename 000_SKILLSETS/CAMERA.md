# CAMERA — lấy đủ tranh, dựng góc máy theo câu chuyện

**Hợp đồng sản xuất đã đối chiếu source ngày 25/11/2026:** mục 9 là định nghĩa cụ thể cho camera legacy, overlay, cue và REF. Với profile được nêu ở đó, dùng mục 9 thay các câu cũ yêu cầu agent ngoài tự tìm code/profile hoặc chưa biết mapping. V12 vẫn là opt-in riêng, không bắt buộc để xuất ZIP legacy. Không yêu cầu Project truy cập ổ D: hoặc chạy Factory để hoàn thiện ZIP.

Cập nhật 25/11/2026. Áp dụng cùng `STYLE.md`, `SKILL.md`, `PACKAGE-CONTRACT.md`. **Chất lượng review đứng đầu.** Đọc ảnh và TXT được phép để nghiên cứu, đối chiếu tình tiết chuyển thể; chọn đoạn/tuyến rồi viết trọn review có hook, thân, câu cuối và cliffhanger khi phù hợp. **Viết và QC xong mới chọn ảnh → crop đủ chi tiết → motion/góc máy → kiểm viewport/vùng an toàn → transition gắn với ảnh đi vào.** Không lấy điện thoại, motion hoặc vùng an toàn làm khuôn cắt giảm nguồn.

## Mục lục

1. Nguồn và crop đúng một panel
2. Viewport và vùng an toàn theo nhịp kể
3. Tính camera sau khi đã crop
4. Pan ngang, dọc và bốn hướng chéo
5. Zoom và lựa chọn góc máy theo cảnh
6. Hook, nhịp hình và cue
7. WIPE, zoom và crossfade theo loại cảnh
8. Ảnh kết, REF và QC trước ZIP
9. Hợp đồng tự đủ cho Project — legacy full-frame, 25/11/2026

## 1. Nguồn và crop đúng một panel

### 1.1. Member không đồng nghĩa với panel

Chỉ mở và dùng ảnh từ ZIP chap đúng phạm vi. Lượt đọc ban đầu phục vụ nghiên cứu cốt truyện/đối chiếu chuyển thể, không chọn sẵn shot/crop để dẫn lời. Sau khi review đạt QC mới quay lại chọn hình. Không lấy hay đối chiếu ảnh Internet, chap ngoài phạm vi/bộ khác; không tạo ảnh AI, vẽ thêm hoặc ghép cảnh rời thành sự kiện mới. Chế độ **KHÔNG TXT** không mở, tìm hoặc yêu cầu tiểu thuyết.

Một **member** là file ảnh trong ZIP. Một **panel** là bức tranh/cảnh liên tục: có thể nằm trong một member hoặc bị chia qua nhiều member; một member cũng có thể chứa nhiều panel. Khi tóc, đầu, thân, động tác hoặc nét vẽ còn tiếp ở mép file, xem các member liền kề cùng chap ở độ phân giải đủ rõ. Đối chiếu đường nét, màu, phối cảnh và thứ tự ảnh; chỉ ghép các mảnh thật sự nối thành cùng một panel. Không coi đầu/cuối member là ranh giới tranh. Không xác minh được mối nối thì chọn panel khác, không ghép đoán hoặc cắt cụt phần đang tiếp diễn.

Contact sheet chỉ tìm ứng viên; đo crop, ghép panel và duyệt mặt phải xem ảnh đủ rõ. Không bịa member, kích thước, hash hoặc tọa độ.

### 1.2. Crop là bước lấy tài nguyên hình

`recipe.crop=[x,y,width,height]` là hình chữ nhật pixel trong ảnh hoặc canvas ghép hợp lệ. **Tỷ lệ bất kỳ đều được phép** nếu lấy đủ chi tiết cần khai thác trong đúng một panel. Không chuẩn hóa hàng loạt về 9:16, 4:5, 1:1 hoặc một kích thước cố định. Crop không phải khung hình cuối của video.

Lấy đủ chủ thể, biểu cảm, cơ thể/động tác, người tương tác, đạo cụ và bố cục cần kể. Nếu nguồn có đầy đủ đầu, tóc, tay, chân hoặc vũ khí cần dùng, không xén bớt để “gọn”, vừa điện thoại hoặc dễ zoom. Nếu chỉ chọn một chi tiết có chủ đích, giữ đầy đủ chi tiết và ngữ cảnh nhận diện cần thiết; không gọi một mẩu mặt/tay do cắt sai là cỡ cảnh chi tiết.

Không lấy thừa gutter, viền kỹ thuật, panel kế bên, dải trắng do ghép sai hoặc vùng vô can. Phân biệt chúng với nền trắng/đen, trời, mây, sương, tuyết và khoảng âm vốn thuộc tranh; phần này được giữ khi có vai trò bố cục. Không lấy cả trang nhiều ô. Không kéo rộng crop bằng padding giả hay thêm panel để tạo khoảng chạy máy.

Canvas ghép theo hợp đồng hiện có: rộng bằng chiều rộng lớn nhất, cao bằng tổng chiều cao member, căn trái. Phần padding do ảnh khác chiều rộng không phải tranh thật để camera khai thác. Crop phải nằm trong canvas, chứa phần tranh liên tục hợp lệ; không ghi đường dẫn ảnh đã xử lý thay recipe nguồn.

**Chốt crop gốc theo nội dung ảnh trước.** Sau đó chọn pan/zoom và đối chiếu thời lượng lời. **Ngoại lệ chống pan quá nhanh:** nếu crop ban đầu quá dài/rộng so với nhịp shot, được tạo `recipe.crop` nhỏ hơn từ CÙNG panel chỉ để bỏ phần nền/chi tiết không cần kể; phải giữ nguyên mọi phần hình chính, mặt, dáng, tay/chân, đạo cụ và quan hệ hành động đang cần thấy. Tuyệt đối không sửa/xóa/biến dạng bytes ảnh nguồn hoặc cắt vào chủ thể chính. Sau khi thu gọn, thiết kế lại đường máy và QC toàn shot; không lấy tỷ lệ điện thoại làm khuôn crop. Nếu không thể thu gọn an toàn, giữ crop và chọn cách fit/góc máy/shot khác.

### 1.3. Đúng chủ thể, không lấy chữ làm tranh

Với từng vế của **review đã hoàn chỉnh và qua QC**, xác định người hành động/nhận ra/chịu tác động, cảm xúc và thông tin đổi tình thế. Hình có thể minh họa trực tiếp hoặc qua nhân vật, cảm xúc, bối cảnh, biểu tượng hay tương phản có chủ đích. Quyền phóng tác/hài/spoil không cho phép ảnh vô can, nhầm người hoặc bằng chứng giả. Không hạ lời thành bản mô tả panel để mỗi chữ có minh họa nguyên văn.

Bóng thoại, ô dẫn truyện, tin nhắn thông thường không được trở thành toàn bộ trọng tâm của shot. Một mẩu tóc/tay ở mép không làm shot chữ hợp lệ. Có thể loại bóng thoại không cần thiết bằng crop, nhưng không hy sinh mặt/tư thế cần kể; nếu chữ không thể tách mà bố cục vẫn kém, chọn panel khác. Không giả định có thể xóa, dịch chuyển hay vẽ lại chữ.

Ngoại lệ thuần chữ duy nhất là cửa sổ **hệ thống thật sự có thông tin cần xem**, theo mục 5. Ảnh `ending_title` có quy tắc riêng. Không dùng tỷ lệ diện tích chữ cứng để hợp thức hóa hình khó hiểu.

## 2. Viewport và vùng an toàn theo nhịp kể

### 2.1. Các tầng hình học

| Khái niệm | Vai trò |
|---|---|
| Panel | Tranh liên tục đã xác minh, có thể ghép từ nhiều member. |
| Crop nguồn | Phần tài nguyên được lấy đủ theo nội dung panel, tỷ lệ bất kỳ. |
| Foreground | Crop đã được fit/scale để dựng camera; có thể lớn hơn khung video. |
| Viewport | Cửa nhìn video 9:16 tại từng thời điểm, tương ứng khung đỏ. |
| Vùng an toàn | Nơi chi tiết đẹp, đầy đủ và cần xem xuất hiện đúng nhịp, tránh logo/phụ đề/UI. |

Theo hợp đồng hiện hành, khung xuất là 1080×1920/60fps, intermediate camera 720×1280. Gói mới dùng `editorial.camera_contract="portrait_full_frame_v1"`, `fit=safe_fill` theo full frame. Gói cũ `portrait_safe_fill_v1` giữ framed 720×900 và snapshot đã đăng ký; không tự đổi kế hoạch cũ.

Không yêu cầu toàn crop, toàn thân hoặc tất cả khuôn mặt cùng nằm trong viewport/vùng xanh liên tục. Máy được lần lượt cho thấy các phần khác nhau của tranh. Nền, phần cơ thể hoặc người chưa phải trọng tâm được ở ngoài cửa nhìn; khi tới nhịp cần xem thì phải đưa đúng chi tiết vào vùng nhìn rõ và đủ.

### 2.2. Vùng xanh và overlay thực

Vùng xanh biên tập là **x=4%–96%, y=6%–75%** viewport. Với profile mặc định, trừ thêm mặt nạ logo/caption đã công bố ở §9.4 để duyệt trước ZIP. Đây là vùng lập kế hoạch, không phải cam kết runtime tự tránh overlay hay ảnh chụp UI điện thoại.

| Viewport | Trái | Trên | Phải | Dưới | Kích thước vùng tham chiếu |
|---|---:|---:|---:|---:|---:|
| 720×1280 | 28,8 | 76,8 | 691,2 | 960 | 662,4×883,2 px |
| 1080×1920 | 43,2 | 115,2 | 1036,8 | 1440 | 993,6×1324,8 px |

Các giá trị tính từ phần trăm, chưa trừ overlay hoặc làm tròn pixel. Bounding box này có tỷ lệ **3:4**, không phải 4:5. Framed 720×900 hoặc inset 4:5 là cơ chế hiển thị khác, không phải tỷ lệ crop bắt buộc.

Vùng an toàn thực là phần vùng xanh không bị logo, phụ đề và UI che. Dùng dấu chân hiển thị thật khi profile/preview cung cấp; nếu chỉ có hộp giới hạn đáng tin cậy, kiểm theo cả hộp. Phụ đề có thể thay đổi theo câu nên phải xem đúng nhịp, không chỉ một ảnh không overlay.

### 2.3. Chủ thể được đọc theo thời gian

Tại frame chủ đạo và nhịp đọc biểu cảm, giữ mặt đủ trán, hai mắt, mũi, miệng, cằm và hai bên má, có khoảng thở phù hợp; không đặt mép khung hoặc chữ ngang phần cần đọc. Với hành động, bảo vệ tay/vũ khí/đối tượng tác động cần hiểu. Với cảnh rộng, bảo vệ công trình, đường dẫn mắt hay địa hình đang kể, không ép bố cục theo vị trí mặt người.

**Pan được rời mặt để sang thân, chân, vật thể hoặc người khác.** Không tự coi việc một phần tranh ra ngoài viewport trong hành trình là lỗi. Phải phân biệt đoạn máy chuyển trọng tâm với frame chủ đạo để đọc mặt: không dừng hoặc dành nhịp biểu cảm trên khuôn mặt bị xén; không để lời đã nhắc chi tiết mới mà máy vẫn chạy qua vùng vô nghĩa. Pan tuần tự không buộc nhiều mặt hiện đủ đồng thời, trừ khi tình tiết cần đọc quan hệ đồng thời.

Cận đôi mắt có thể là shot chi tiết riêng khi đôi mắt thật sự mang ý nghĩa; giữ đủ hai mắt và bố cục có chủ đích. Không đổi nhãn một crop lỗi thành “cận mắt” để cứu cảnh vốn cần toàn mặt. Nguồn thiếu phần biểu cảm cần đọc thì chọn panel khác, không vẽ phục hồi.

`protected_region` chuẩn hóa theo crop, không phải mask viewport. Chỉ khai phần thật sự phải thấy **liên tục** trong shot. Với pan chuyển chủ thể tuần tự, không bao tất cả mặt/toàn thân vào một vùng bảo vệ rồi khiến clamp khóa đường máy; dùng `purpose/subject`, cue và QC theo nhịp để mô tả điều cần xem. Trường này không tự đưa mặt tới vị trí đẹp hoặc tránh overlay. Không thu nó để che lỗi của một chủ thể thực sự cần bảo vệ liên tục.

## 3. Tính camera sau khi đã crop

### 3.1. Scale và hệ tọa độ

Các phép tính trong mục này phục vụ **camera trên crop đã chốt**, không dùng để chọn tỷ lệ hoặc cắt giảm crop. Với crop rộng `w`, cao `h`, viewport `W=720`, `H=1280`, full-frame lý tưởng dùng:

`s = max(W/w, H/h)`.

Ở zoom `z`, foreground hiển thị có kích thước `Fw=s*z*w`, `Fh=s*z*h`. Cửa nhìn quy về nguồn là `W/(s*z)` × `H/(s*z)`. Full-frame có thể chỉ thấy một phần panel tại một thời điểm; camera khai thác lần lượt phần còn lại. Đó không phải lý do tự động cắt bớt tranh; ngoại lệ thu gọn phần không cần kể khi pan vượt tốc độ cho phép được quy định ở mục 4.3.

Dùng scale/offset thực của renderer khi có làm tròn raster, giới hạn bộ nhớ, canvas padding hoặc clamp. Trong tài liệu này, **X,Y là tọa độ hiển thị của góc trên trái crop thật trong viewport**. Chúng không phải `x/y` chuẩn hóa của keyframe. Không gán `x=0/1`, `y=0/1` theo suy đoán nếu renderer dùng canvas có padding hoặc quy ước khác.

### 3.2. Kiểm cửa nhìn và đường máy

Với điểm nguồn cục bộ `p=(px,py)`, biến đổi camera không xoay có dạng:

`u = a(t)*px + X(t)`; `v = a(t)*py + Y(t)`.

Trường hợp fit/zoom đơn giản có `a(t)=s*z(t)`. Cửa nhìn quy về nguồn:

`V(t)=[-X/a,(W-X)/a] × [-Y/a,(H-Y)/a]`.

Kiểm `V(t)` nằm trong phần tranh thật của crop ở các đoạn full-frame. Hợp các cửa nhìn `U=union(V(t))` dùng kiểm toàn hành trình, **không phải khuôn crop mặc định**; chỉ được thu gọn những phần thật sự không cần kể khi kiểm tốc độ pan thất bại, theo mục 4.3. Canvas trong suốt, blur hoặc mép phản chiếu không được tính thành nội dung nguồn. Sau đó chiếu vùng chi tiết cần đọc qua cùng biến đổi, kiểm đúng thời điểm nó là trọng tâm.

Zoom, pan và overlay tác động khác nhau mỗi phía; padding cố định không bảo đảm mọi đường máy. Zoom tâm từ 1 lên `z` mất mỗi mép `(1-1/z)/2` cửa nhìn ban đầu; đổi neo/pan làm mức mất khác nhau. Tính để chọn camera, không để xén nguồn.

### 3.3. Giới hạn fit phải được thực thi thật

Ưu tiên foreground phủ viewport khi phù hợp bố cục, độ nét và ý đồ. Không ép toàn crop hoặc hai người ở xa cùng xuất hiện nếu cảnh được kể tuần tự. Nếu tình tiết thật sự cần một khung bao quát, chọn góc máy/scale/khả năng fit có thể hiển thị quan hệ ấy.

**Ưu tiên mới khi pan không đủ thời gian:** cho phép foreground chỉ fit trong **vùng xem an toàn thực** (sau trừ logo/phụ đề/UI), thay vì phải phủ kín 9:16; video xuất vẫn 9:16, phần ngoài vùng foreground có nền trung tính/blur tối thiểu, không coi nền là ảnh nguồn. Nếu dùng cửa nhìn inset, nguyên lý mép–mép tính trên **cửa nhìn foreground bên trong vùng an toàn**, không nhầm với mép ngoài khung video. Chủ thể phải đủ lớn, sắc nét và dễ đọc; không được thu nhỏ đến mức mất sức hút.

**Giới hạn runtime:** schema v1 hiện chưa có fit theo vùng an toàn dành cho shot kể chuyện; `fit=contain` chỉ dành cho `ending_title` và cửa sổ hệ thống hợp lệ. Cần triển khai và xác minh cơ chế chọn fit theo shot, lưu đúng snapshot, đồng bộ preview/validator/renderer và tương thích ZIP cũ **trước khi xuất ZIP sử dụng chế độ này**. Không tự bịa enum/field hoặc lạm dụng `contain` để giả hỗ trợ; nếu runtime chưa có, dùng phương án crop/shot hợp lệ khác hoặc báo blocker.

## 4. Pan ngang, dọc và bốn hướng chéo

### 4.1. Pan khai thác từ mép này sang mép kia

Sau crop, chọn hướng quét dựa vào tình tiết và thứ tự chi tiết cần thấy. Khi chọn pan ngang, đầu shot cho một mép ngang crop trùng mép frame tương ứng; cuối shot cho mép đối diện trùng mép frame. Pan dọc tương tự với mép trên/dưới. Đảo chiều thì đổi đầu/cuối. Pan chéo đi giữa cặp góc tương ứng.

Định nghĩa **hướng camera** là thứ tự người xem khám phá nội dung trên ảnh: quét phải nghĩa là nhìn từ phần trái sang phần phải. Foreground chuyển động theo hướng ngược lại. Với pan scale cố định, `Fw≥W`, `Fh≥H`, đặt `L=W-Fw≤0`, `T=H-Fh≤0`:

| Hướng quét camera | Offset hiển thị đầu → cuối | Mép/góc đọc từ đầu đến cuối | Hướng tranh trôi |
|---|---|---|---|
| Phải | `X: 0 → L`, Y giữ theo bố cục | Trái → phải | Trái |
| Trái | `X: L → 0`, Y giữ theo bố cục | Phải → trái | Phải |
| Xuống | `Y: 0 → T`, X giữ theo bố cục | Trên → dưới | Lên |
| Lên | `Y: T → 0`, X giữ theo bố cục | Dưới → trên | Xuống |
| Xuống–phải | `(0,0) → (L,T)` | Trên trái → dưới phải | Lên–trái |
| Lên–trái | `(L,T) → (0,0)` | Dưới phải → trên trái | Xuống–phải |
| Lên–phải | `(0,T) → (L,0)` | Dưới trái → trên phải | Xuống–trái |
| Xuống–trái | `(L,0) → (0,T)` | Trên phải → dưới trái | Lên–phải |

Với pan ngang, Y phải ở vị trí hợp bố cục, trong miền `[H-Fh,0]` khi cần full-frame. Pan dọc chọn X trong `[W-Fw,0]`. Không ép trục còn lại về tâm nếu làm sai chủ thể. Bảng mô tả **offset của crop thật**, chưa phải giá trị JSON; phải chuyển qua mapping canvas/keyframe thực của renderer và kiểm mép trên preview.

Nếu `Fw=W`, không có hành trình ngang thực ở scale đó; `Fh=H` tương tự cho dọc. Pan chéo cần hành trình ở cả hai trục. Có thể chọn scale khác phù hợp ý đồ và giới hạn hiện hành, hoặc chọn zoom/hướng/cảnh khác. Không ghi pan có hai đầu giống nhau rồi nhận đã quét. Padding canvas không tạo thêm tranh để đi.

### 4.2. Biên độ và nhịp theo tình tiết

Motion được lớn hoặc nhỏ tùy cảnh; **không mặc định nhỏ nhất, nhẹ nhất hoặc chỉ zoom**. Một panel ngang có tương tác hai đầu có thể cần quét rộng; một biểu cảm có thể cần zoom mạnh để nhấn, hoặc chuyển động dịu để giữ cảm xúc. Chọn loại máy trước theo điều người xem cần nhận, rồi tính đường đi.

**Pan chỉ hợp lệ khi vừa đạt mép–mép VÀ đủ thời gian để nhìn dễ chịu.** Không rút đường pan thành một đoạn giả mép–mép, không tăng tốc vô hạn để đi hết crop, không viết thêm lời/kéo im lặng hoặc làm chậm TTS để chữa ảnh dài. Nếu hành trình quá xa so với lời ngắn, áp dụng cổng chống pan quá nhanh ở mục 4.3; có thể bỏ phần nền thừa bằng crop phụ **nhưng tuyệt đối giữ ảnh/chủ thể chính**, hoặc chuyển sang bố cục chỉ fit vùng an toàn khi runtime hỗ trợ. Nếu vẫn quá nhanh, đổi loại máy/panel/cue có nghĩa trong lời đã duyệt; không xuất shot lỗi.

Theo hợp đồng v1, keyframe có 2–3 mục `{at,scale,x,y}`, `at` tăng từ 0 tới 1 và đủ hai đầu; `x/y` trong 0–1, scale 1–1,2 theo validator/source legacy đã đối chiếu ở §9.2. Nếu ý đồ vượt giới hạn, chọn camera/panel hợp lệ khác; khả năng mở rộng thuộc cập nhật hợp đồng/runtime riêng, không ghi gói giả vượt trần. Pan giữ scale cố định theo profile; không dùng hai key liên tiếp cùng transform hoặc `hold` cho gói mới. Nếu giới hạn scale/keyframe/clamp không thể diễn đạt đúng đường máy yêu cầu, ghi rõ phần cần đồng bộ runtime; không giả mapping hoặc sửa ngầm dữ liệu để qua validator.

`linear`, `smooth`, `speed_ramp` được chọn theo nhịp, không bắt tất cả cùng easing. Kiểm hình thực sau clamp: thay đổi nhiều số x/y mà tranh không di chuyển đúng không phải đạt. Mức thay đổi scale 0,20 cần ít nhất 2 giây theo giới hạn hiện hành; phải xét thời lượng thực khi đã có alignment, không tự ép timing.

### 4.2A. Quy tắc pan theo loại chủ thể — không giới hạn quãng đường cứng

- **Một nhân vật, cận mặt/bán thân:** ưu tiên biểu cảm và chi tiết đang kể; đường pan thường ngắn hơn vì không có lý do quét nền dài. Vẫn được pan từ mặt tới tay, vũ khí, chân hoặc toàn thân khi câu chuyện đòi hỏi và thời lượng đủ.
- **Hai hoặc nhiều chủ thể:** được đi từ A tới B hoặc C trong cùng một panel, cả khi khoảng cách lớn. Mỗi chủ thể phải đủ thời gian nhận diện trong vùng an toàn ở đúng đoạn lời nhắc đến; không buộc cả hai xuất hiện cùng lúc trừ khi lời yêu cầu thấy tương tác đồng thời. Đừng cắt mất một người để giảm tốc độ pan; nếu shot ngắn, tìm bố cục/fit/cue hoặc panel khác.
- **Phong cảnh, kiến trúc, chiến trường rộng:** được pan dài hơn cảnh cận nhân vật để lần lượt khám phá bờ biển, công trình, địa hình hoặc quy mô chiến trường. Đường đi phải liên tục có thông tin thị giác; không đi qua nhiều vùng trống chỉ để tới mép.
- **Không có trần quãng pan theo loại ảnh.** Đường máy dài hay ngắn là kết quả của bố cục, số chủ thể, thứ tự tình tiết và thời lượng. Mọi pan đều phải qua kiểm vận tốc **đỉnh sau easing**, mốc nhìn đủ lâu và an toàn thực; không cho phép phong cảnh chạy vụt chỉ vì là ảnh rộng.

 — bắt buộc cho shot ngắn/ảnh dài

Sau khi chọn crop và đường máy, **ước tính thời gian có ích `T` từ cue/lời**; sau TTS lấy **thời gian thực từ alignment** trừ thời gian không thể đọc tranh do transition (không chia đều chữ hoặc ước lượng thay thời gian thật). Với cửa nhìn đang dùng rộng `Wv`, cao `Hv`, và foreground đã fit/zoom rộng `Fw`, cao `Fh`, pan ngang mép–mép dài `Dx=max(0,Fw-Wv)`; dọc `Dy=max(0,Fh-Hv)`; chéo dùng cả hai. Đánh giá `vx=Dx/(Wv*T)`, `vy=Dy/(Hv*T)` (đơn vị khung nhìn/giây) và **vận tốc đỉnh sau easing**, không chỉ `x/y` trong JSON. Với cửa nhìn inset fit vùng an toàn, dùng kích thước **cửa nhìn inset thật**, không lấy 9:16 ngoài làm Wv/Hv. Ngưỡng tốc độ/độ đọc hình phải cấu hình, hiệu chuẩn bằng video mẫu/fixture; không tự đặt một mức an toàn giả chỉ từ MD. Bất kỳ pan nào bị đánh giá chạy vụt, không kịp thấy nội dung đều **FAIL trước render**, không xuất bản với lý do phải chạm mép.

**Thứ tự xử lý bắt buộc (không đổi review chỉ để cứu camera):**
1. Xem lại mục tiêu đang kể; tạo **crop khai thác nhỏ hơn** từ cùng panel nếu có phần nền/thừa thật sự không cần thấy, giữ nguyên bytes ảnh nguồn và **không được chạm/cắt mất phần hình chính, toàn bộ chi tiết cần đọc hoặc liên hệ hành động**. Không làm một panel thành panel khác, không lấy gutter.
2. Nếu phải giữ đủ panel/crop rộng: ưu tiên **fit foreground vào vùng xem an toàn** thay vì full-screen 9:16 khi và chỉ khi tool có chế độ đã xác minh; nền ngoài foreground không được giả làm tranh. Đảm bảo chủ thể vẫn đủ lớn/nét và đoạn chuyển động phù hợp.
3. Nếu vẫn không đủ: chọn zoom neo mặt/chi tiết, bố cục khác hoặc panel khác có liên quan; chỉ điều chỉnh cue tại **điểm đổi ý có thật**. Không kéo lời rỗng, tăng tốc camera, tách lời sai hoặc cắt phần chính.
4. Lập lại `motion → transition_in` cho **shot đi vào**, chạy QC tốc độ, mép–mép (nếu vẫn pan), vùng an toàn và REF. Không đạt bất kỳ cổng nào thì loại shot, không âm thầm sửa ZIP lúc render.

Pan mép–mép là **nguyên lý của một pan được chấp nhận**, không phải mệnh lệnh phải pan hết mọi ảnh bất kể thời lượng. Hiện tài liệu chưa chứng minh validator/preview/EXE đã có cổng tốc độ hoặc fit vùng an toàn; cần patch code và fixture riêng.

## 5. Zoom và lựa chọn góc máy theo cảnh

### 5.1. Zoom có điểm neo

**Có khuôn mặt phù hợp trọng tâm:** zoom-in tiến về khuôn mặt; zoom-out mở từ khuôn mặt ra phần rộng hơn của tranh. Không mặc định zoom quanh tâm ảnh. Chọn gương mặt cần kể khi có nhiều người; điểm neo có thể dẫn sang tương tác nếu tình tiết cần, nhưng phải có chủ đích và đúng cue.

**Không có mặt hoặc mặt không phải chủ thể:** neo vào chi tiết có ý nghĩa như bàn tay, bảo vật, quái vật, công trình, hướng lực hoặc điểm tụ. Không neo theo điểm sáng mạnh nhất khi điều đó làm mất thông tin chính. Mức zoom theo cảm xúc, hành động và bố cục; không ép một biên độ cho mọi shot.

Để giữ điểm nguồn `(p_x,p_y)` tại vị trí màn hình `(q_x,q_y)`, offset lý tưởng là `X=q_x-a*p_x`, `Y=q_y-a*p_y`. Chuyển bằng mapping renderer thực; không gán keyframe x/y bằng tọa độ mặt. Nếu clamp làm neo trôi hoặc đích zoom mất mặt, sửa bố cục/loại máy hoặc báo giới hạn, không crop sát mặt để giả đạt.

### 5.2. Chọn theo nội dung panel

| Loại cảnh | Phần crop phải giữ và cách khai thác |
|---|---|
| Cận mặt/bán thân | Đủ mặt, biểu cảm, tay/đạo cụ đang mang nghĩa. Zoom neo mặt; pan chỉ khi có tuyến chi tiết cần xem. |
| Giới thiệu toàn thân | Giữ dáng nguồn, đầu/tóc, tay/chân, trang phục, vũ khí/cánh/đuôi liên quan. Pan tuần tự hoặc zoom mở dáng theo lời; không bắt mọi phần cùng hiện liên tục. |
| Hai/nhiều người | Giữ tương tác và quan hệ trong crop. Máy được lần lượt giới thiệu mỗi người; chỉ cần thấy đồng thời khi ý kể đòi hỏi. |
| Chiến đấu | Giữ người ra đòn, bên nhận/phòng thủ khi nguồn có, tư thế, tay/vũ khí, hướng lực và điểm chạm. Không lấy mỗi vụ nổ bỏ mất hành động. |
| Quái vật/sủng thú | Giữ dáng và đặc điểm nhận diện, tương quan kích thước khi có nghĩa. Máy chọn theo hành động/tạo hình. |
| Tay/bảo vật/dấu vết | Chi tiết có thể làm chủ thể độc lập; crop đủ nhận diện, zoom neo chi tiết khi không có mặt cần kể. |
| Bóng lưng/che mặt | Giữ hình dáng và bối cảnh có ý nghĩa; không bắt nguồn phải lộ mặt nếu bí ẩn là dụng ý. |
| Phố/công trình/hành lang | Giữ kiến trúc, đường dẫn mắt và chiều sâu. Pan hoặc zoom theo tuyến thông tin thực. |
| Biển/rừng/núi/phong cảnh | Giữ địa hình và bố cục; pan theo đường bờ, dãy núi hoặc zoom mở quy mô. Không dừng ở vùng trống vô nghĩa. |
| Bird's-eye view | Zoom mở quy mô hoặc tiến vào địa điểm khi thích hợp; pan vẫn hợp lệ nếu có tuyến cảnh rõ. Không mặc định zoom nhỏ. |
| Hiệu ứng/trận pháp | Giữ cấu trúc và liên hệ bối cảnh; nếu là đòn đánh, ưu tiên đọc được hành động và tương quan. |

Không mặc định panel ngang phải pan ngang, panel dọc phải pan dọc hoặc luôn dùng 2/3 đất–1/3 trời. Một ảnh thành phố dọc có lâu đài bé phía xa không bắt buộc dẫn máy lên đó nếu lời đang kể hai công trình lớn hai bên. Chọn hướng/cỡ máy từ nội dung, không từ tỷ lệ file.

**Cửa sổ hệ thống cần đọc:** ngoại lệ kỹ thuật giữ đủ cạnh, tiêu đề và nội dung, tránh overlay. Theo hợp đồng v1: `fit=contain`, `protected_region=[0,0,1,1]`, `zoom_in/out`, mọi keyframe `x=y=0.5`, scale 1–1,04, hai đầu khác nhau. Nhánh này fit vào 94% khung chia mức zoom lớn nhất; kiểm profile thực. Không pan quét dòng, không dùng cho bóng thoại/tin nhắn hoặc panel nhân vật. Zoom tâm ở ngoại lệ này không áp sang shot kể chuyện có mặt.

### Runtime V12 — xử lý pan dài khi câu ngắn

Khi chạy bản tool có tích hợp V12, `composition.camera_mode="edge_pan_v12"` trong shot chọn hình học pan theo **mép foreground thật**, kiểm vận tốc đỉnh và cấm pan vụt trước render. Hai chủ thể ở xa hoặc panorama có thể đi toàn hành trình nếu đủ thời gian; không tự động chạy nhanh để đến đích. Nếu quá nhanh, tác vụ cần quay lại bước chọn crop khai thác, safe-area fit, zoom, cue hoặc panel; renderer chỉ báo lỗi, không sửa ZIP.

Cho cảnh inset, đặt `composition.viewport="safe_area"` và `safe_box` theo vùng xanh thực đã xác minh với logo/phụ đề, giữ `fit=safe_fill`. Nội dung foreground nhìn trong vùng này chứ không phải ép nguồn thành 9:16. `transition_in=swipe_<huong>` cộng `composition.transition_style="wipe"` cho WIPE thật trên shot đi vào; zoom dùng `zoom_in/out`. ZIP cũ không opt-in tiếp tục tương thích hiệu ứng cũ. Xem PACKAGE-CONTRACT.md và TOOL_PATCH_SPEC.md; mã mới phải qua test trên runtime thực trước khi dùng sản xuất.


## 6. Hook, nhịp hình và cue

Hook là **nhịp mở trọn ý**, đủ để nêu tình thế, gây tò mò và dẫn vào truyện. Có thể một câu đủ ý hoặc vài câu liên kết; hai–ba câu là gợi ý, không phải trần. Không khóa số câu, số từ hoặc số giây. Lấy hook đã qua QC STYLE để chọn khung mở có chủ thể/tình thế/cảm xúc rõ ngay; không chờ máy qua vùng trống mới có điều để xem. So sánh panel thật, không chọn tấm đầu vì tiện hoặc tấm đẹp nhưng vô can.

Số shot theo chuyển ý, không theo số câu. Một câu có thể dùng nhiều ảnh; một ảnh có thể giữ qua hơn một câu khi cùng nhịp và máy có ý nghĩa. Hook thường ít shot mạnh; mỗi ảnh cần thời gian nhận diện, tham khảo tối thiểu khoảng 1,5 giây khi đọc biểu cảm. Phần thân tham khảo 1,8–3,5 giây/shot; cảnh trên 4 giây được xem lại nhưng không tự loại nếu hành trình, cảm xúc hoặc reveal cần. Đây là ước tính trước TTS, không phải quota ép cắt.

Dấu phẩy chỉ gợi điểm chuyển, không phải lệnh cắt. `from_cue/to_cue` là cụm nguyên văn khớp duy nhất trong entry; hai shot kề dùng cùng mốc/cue, không hở/chồng. `from_phrase/to_phrase` là chỉ số entry, không phải giây. Giữ voice liên tục, không tách TTS theo ảnh; thời gian thật do alignment, không chia đều theo chữ hay bịa duration.

Mỗi panel ưu tiên một lần, tối đa hai lần/video; lần hai có lý do như đối chiếu hoặc lật nghĩa. Đổi crop/member/zoom vẫn là lặp panel; panel riêng trong cùng member được tính riêng. Không lặp cho đủ nhịp hoặc chèn hình vô can. Thiếu hình thì đổi cách minh họa/cue hoặc nêu giới hạn, không viết lại tuyến đã duyệt chỉ để chiều ảnh.

## 7. WIPE, zoom và crossfade theo loại cảnh

### 7.1. Ý đồ chuyển cảnh

**Mỗi transition và ảnh ngay sau nó là một cặp.** `transition_in` thuộc shot đang đi vào, được chọn theo ảnh/camera/cảm xúc của shot đó trong review đã duyệt. Không chọn hay đếm hiệu ứng tách rời hình. **Pan ưu tiên WIPE tám hướng tương ứng hướng quét; zoom dùng transition cùng hướng; crossfade dành cho đoạn nhẹ, không hành động.** Số lần do cảnh quyết định; cảnh nhẹ có thể fade liên tiếp, không phủ fade lên hành động vì tiện hoặc chưa hiểu hướng.

Ví dụ **A → B**: thiết kế motion B trước, rồi chọn `transition_in` của B theo motion/tình tiết B; không chọn theo motion A hoặc gán thành `transition_out` của A.

Ở đây, hướng **WIPE** là hướng biên chuyển/reveal quét trên màn hình: wipe phải đi trái→phải; wipe xuống đi trên→dưới; hướng chéo đi giữa cặp góc tương ứng. Nó khác hướng foreground đang trôi. Ví dụ camera quét phải thì tranh trôi trái, còn yêu cầu wipe tương ứng là biên reveal đi phải. Áp dụng cùng định nghĩa cho trái, lên, xuống, lên–trái, lên–phải, xuống–trái, xuống–phải. Zoom-in đi với zoom-in; zoom-out đi với zoom-out. Không suy hướng chỉ từ tên hàm nếu quy ước renderer chưa rõ.

Không spam hiệu ứng chỉ vì đã đổi ảnh. Chuyển cảnh phải nối ý và để người xem đọc được frame chủ đạo của cảnh mới. Một mối nối chỉ một hiệu ứng, không chồng fade thêm trước/sau WIPE hoặc zoom. Không thêm BGM/SFX mặc định; caption/logo theo pipeline đã xác minh.

### 7.2. Yêu cầu mới và enum hiện hành

Hợp đồng v1 đang liệt kê `auto`, `fade`, các `swipe_left/right/up/down/up_left/up_right/down_left/down_right`, `zoom_in/out`. **Source legacy đã xác định `swipe_*` là trượt có blur, không phải WIPE** (xem §9.3). Không đồng nhất hai hiệu ứng hoặc ghi `wipe_*` vào JSON v1. WIPE thật chỉ ở nhánh V12 opt-in đã nghiệm thu riêng.

Cần kiểm renderer/validator/preview để xác nhận loại hiệu ứng, ý nghĩa hướng và cách mapping tám hướng. Chỉ ánh xạ ý đồ WIPE sang enum hiện có khi đã xác minh đúng hành vi. Nếu chưa khớp, ghi rõ yêu cầu cần đồng bộ runtime; không thay WIPE bằng swipe khác bản chất rồi nhận đã đạt. `auto` chưa biết resolve ra gì cũng không thay việc xác minh.

Hiệu ứng khác fade hiện được mô tả dài 0,4 giây, fade theo `transition_frames/fps`; không tự đổi duration hoặc kéo voice. WIPE mới cần đồng bộ thời lượng/hướng giữa validator, preview và renderer. Không thêm `cut/none`, field hoặc enum ngoài schema.

Xem cả ảnh cũ đi ra và ảnh mới đi vào để nối tốt, nhưng thuộc tính transition vẫn gắn với **ảnh đến**. Quá trình chuyển được dịch/che/reveal từng phần, không buộc toàn crop hiện đủ mọi frame. Frame chủ đạo của ảnh đến phải rõ, đẹp, không dừng ở mặt bị xén hoặc mất chi tiết đang kể. Blur, padding/phản chiếu mép không phải nguồn thật để cứu crop sai.

## 8. Ảnh kết, REF và QC trước ZIP

### 8.1. Ảnh `ending_title`

Chỉ tìm trong ZIP chap được phép. Ưu tiên tranh minh họa ngay **trước logo/trang tiêu đề truyện**, bất kể ngôn ngữ; không mặc định file đầu hoặc buộc bìa có chữ. Xác minh tranh liên tục. Nếu không tìm được bìa đáng tin, chọn panel đẹp, rõ chủ thể từ cùng nguồn làm ảnh kết thay thế; không gọi bìa chính thức và không chặn chỉ vì thiếu bìa. Không đối chiếu Internet.

Với `N` entry narration, đúng một shot `[N-1,N]`, không cue, phủ entry cuối `ending_title`; shot trước dừng tại `N-1`. Giữ source/member/hash/crop thật. Ngoại lệ kỹ thuật này dùng `fit=contain`, `zoom_in/out` nhẹ, scale 1–1,08, keyframe `x=y=0.5`, không pan; giữ đủ bìa/panel và phần cần đọc. Quy tắc tâm ở ảnh kết không biến thành mặc định cho zoom mặt ở phần kể. Câu đọc tên truyện theo PACKAGE-CONTRACT.

### 8.2. REF thumbnail

Mỗi video chọn 1–3 shot thật có tiềm năng thumbnail, không mặc định shot 0 hoặc sao chép index/lý do. Xem nguồn và bố cục REF dự kiến: rõ mặt/cảm xúc/tương tác hoặc tình thế có sức hút, đủ hình thể cần thiết; không tóc/tay vụn, gutter, bóng thoại hoặc chủ thể quá nhỏ. Cảnh đối đầu cần đọc được quan hệ, full body cần đủ dáng khi đó là mục đích.

`thumbnail.json` v1 chỉ có `shot_indices`, không có `ref_crop` hay thời điểm keyframe độc lập. Factory hiện xuất nguyên crop nguồn như §9.5, không camera/fit/overlay. Dựng và xem đúng crop dự kiến đó; một frame đẹp do agent chọn trên đường máy không thay việc duyệt REF. Không thêm field hoặc phá camera kể chuyện đúng để ép tỷ lệ REF.

Chỉ ghi `reviewed=true` sau khi xem và duyệt thật; `selection_reason` nêu lý do riêng. FAIL thì chọn/chỉnh lại và xem lại. Không có phương tiện xem đủ nguồn/preview thì chưa xuất ZIP chính thức, không true giả hoặc bàn giao `reviewed=false`. Cờ này xác nhận bố cục dự kiến đã duyệt, không phải đã xem REF/MP4 do Factory tạo sau đó.

### 8.3. Hai cổng chất lượng và kiểm toàn đường máy

**Review phải qua QC trước bước chọn hình:** hook có sức kéo, câu tự nhiên, hài hợp cảnh, mạch truyện và câu cuối có ý nghĩa. Sau đó duyệt hình theo review ấy: nguồn thật, crop đủ một panel, camera và cặp transition–ảnh đến đúng ý/nhịp. Nếu phát hiện sai lệch nội dung cần sửa, hoàn chỉnh và QC lại lời rồi mới chọn hình lại; không viết theo crop/panel song song.

1. Xem ảnh gốc, xác minh panel/mối nối và crop. Kiểm crop có lấy thiếu chi tiết, lấy thừa gutter/panel khác hoặc bị ép theo điện thoại/motion không.
2. Duyệt chuỗi nguồn → crop → fit → canvas → camera → transition → logo/phụ đề/UI theo đúng snapshot/profile.
3. Kiểm keyframe và tối thiểu 0/25/50/75/100%; bổ sung mẫu ở cue, đổi hướng/easing, điểm sát biên và transition; **đo vận tốc trung bình/đỉnh so với thời gian đọc hữu ích để chặn pan vụt**. Năm mốc không chứng minh toàn đường máy; kiểm miền hoặc lấy mẫu đủ dày theo rủi ro, không nhận PASS khi chưa có căn cứ.
4. Pan kiểm mép/góc đầu–cuối trên crop thật, hướng quét và trình tự chủ thể; zoom kiểm neo mặt/chủ thể và đích mở/thu. Không lấy x/y 0/1 hoặc tên motion làm bằng chứng đã đúng.
5. Ở frame chủ đạo/nhịp cần đọc, kiểm đủ mặt/động tác/chi tiết trong vùng an toàn. Pan tuần tự được chuyển/rời chủ thể; không đánh lỗi chỉ vì nền hoặc phần tranh chưa cần xem nằm ngoài viewport.
6. Duyệt từng **cặp transition_in + shot đi vào** theo review: pan→WIPE đúng hướng, zoom→zoom cùng hướng, cảnh nhẹ→fade khi phù hợp. Xem khung cũ/mới để nối tốt; không đếm/chọn hiệu ứng rời hình. Xác minh enum, thời gian nhận diện, lặp panel và REF.

Nếu camera pan quá nhanh, cho phép **thu gọn crop dẫn xuất chỉ ở phần tranh không cần kể** hoặc fit foreground trong vùng an toàn khi tool hỗ trợ, rồi tính lại toàn bộ keyframe/transition/REF. Không thay đổi ảnh gốc, không xén ảnh/chủ thể chính, không làm mất tình tiết. Nếu không cứu được thì đổi motion/panel hoặc báo blocker; **không PASS shot chạy vụt**. Nếu schema/renderer chưa diễn đạt được fit này, nêu đúng phần phải triển khai; không bịa tham số hay nhận đã hỗ trợ.

Dùng `review_plan.py` hoặc phương tiện tương đương khi được cấp. Preview là tài nguyên tạm, không nhúng ảnh/code vào ZIP hay thêm file trung gian vào Sources. Chỉ nhận những bước đã kiểm; validator parse không chứng nhận thẩm mỹ, preview tĩnh không chứng nhận MP4/audio chưa chạy. Không dùng gen/TTS/render thật để chữa kế hoạch, không nhận sửa MD là sửa EXE, không đẩy lỗi sơ chế sang hậu kiểm MP4.


## 9. Hợp đồng tự đủ cho Project — legacy full-frame, 25/11/2026

### 9.1. Phạm vi và trách nhiệm

Profile được đối chiếu: `portrait_full_frame_v1`, 1080×1920, 60 fps, intermediate W=720/H=1280; Bangers, caption size 225, outline 11/14; `transition_policy=follow_incoming`, transition_frames=12, motion_transition_seconds=0.4. Đây là hợp đồng lập ZIP trên source hiện có, không xác nhận đã thay hoặc kiểm binary EXE đang mở. Không đổi snapshot của tác vụ cũ.

Project hoàn thiện lời, crop, cue, camera, transition, REF và ZIP ngay trong cuộc trò chuyện. Factory kiểm dữ liệu, TTS, alignment và sản xuất; không chọn lại ảnh hoặc hoàn thiện bản dựng tham chiếu. Agent ngoài dùng các công thức và mặt nạ dưới đây để tạo/xem preview bằng công cụ sẵn có, không cần code, font/logo gốc hay validator Factory trong Project. Không có validator chính thức không tự chặn bàn giao nếu các kiểm hợp đồng và QC bắt buộc đã làm thật. Không có khả năng mở nguồn/tạo và xem preview vẫn là thiếu điều kiện thật, không được tự nhận PASS.

Các kiểm tốc độ/timing trước TTS là sàng lọc ước tính, không phải phép đo thực. Không bắt có alignment thật trước xuất ZIP. Không dùng V12 hoặc field lạ để bù một phép tính legacy chưa làm.

### 9.2. Mapping camera legacy chính xác

Với crop nguồn w×h, shot thường `safe_fill` full-frame:

1. `s=max(720/w,1280/h)`; `fw=max(2,2*ceil(w*s/2))`, `fh=max(2,2*ceil(h*s/2))`.
2. `n=ceil(max(fw/9,fh/16,720/9,1280/16))`; `cw=9*n`, `ch=16*n`. Foreground đặt giữa canvas trong suốt này, không phải kéo giãn crop thành canvas.
3. Raster thực có thể supersample/downsample: `g=gcd(cw,ch)`, `uw=cw/g`, `uh=ch/g`, `pref=4 nếu cw*ch<3500000, ngược lại 2`; `k=min(g*pref,floor(8192/max(uw,uh)),isqrt(floor(32000000/(uw*uh))))`. `rw=uw*k`, `rh=uh*k`, `r=rw/cw`; `rwf=max(1,min(rw,round(fw*r)))`, `rhf=max(1,min(rh,round(fh*r)))`. Dùng làm tròn ties-to-even như Python. Crop nguồn được resize thành rwf×rhf, paste tại `px=floor((rw-rwf)/2)`, `py=floor((rh-rhf)/2)`.
4. Nội suy z/x/y từ keyframes. Trong mỗi khoảng hai key, u chuẩn hóa 0–1; `linear: e=u`, `smooth: e=u*u*(3-2*u)`, `speed_ramp: e=u-sin(2*pi*u)/(2*pi)`. Nội suy từng giá trị bằng e.
5. Zoom FFmpeg là `Z=(cw/720)*z`. Cửa nhìn trên raster: `vw=rw/Z`, `vh=rh/Z`. Offset cửa nhìn `cx=(rw-vw)*x`, `cy=(rh-vh)*y` trước protected_region. Đây là mapping canvas; KHÔNG dùng `(fw-720/z)*x` thay thế.
6. Một điểm cục bộ nguồn `(a,b)` hiện tại intermediate:
   `U=(px+a*rwf/w-cx)*720/vw`, `V=(py+b*rhf/h-cy)*1280/vh`.
   Nhân U,V với 1.5 để sang output 1080×1920. Khi mô phỏng số thực, chừa khoảng thở ít nhất 2 px intermediate cho lượng tử hóa crop/resampling FFmpeg; không đặt chi tiết quan trọng sát đúng một pixel biên.

Đảo mapping để đặt điểm nguồn `(a,b)` tại tọa độ màn hình `(U,V)`:
`cx=px+a*rwf/w-U*vw/720`; `cy=py+b*rhf/h-V*vh/1280`;
`x=cx/(rw-vw)`, `y=cy/(rh-vh)`. Mẫu số bằng 0 thì trục đó không dịch được, dùng 0.5 và kiểm vị trí thực. Nếu kết quả ngoài [0,1], bố cục không biểu diễn được với scale đã chọn; đổi camera/panel/cue hợp lệ và QC lại, không clamp số rồi nhận giữ đúng neo.

**Pan mép–mép:** giữ z cố định. Trên trục ngang, camera phải đi từ `cx=px` tới `cx=px+rwf-vw` (đảo lại khi pan trái). Trục dọc tương tự với py/rhf/vh. Chuyển cx/cy sang keyframe bằng bước đảo ở trên; đầu/cuối không mặc định là 0/1. Cần `rwf>vw` để pan ngang và `rhf>vh` để pan dọc; trục còn lại chọn theo chủ thể. Pan chéo cần phần dư cả hai trục. Kiểm tranh thật, không lấy padding làm hành trình.

**Zoom neo mặt:** tính x/y riêng cho từng scale đầu/cuối bằng phép đảo; không gán x/y bằng tọa độ mặt trong crop. Với 2–3 key, đường nội suy có thể làm neo trôi giữa các key: kiểm toàn đường và các điểm nhấn, không chỉ hai đầu. Không bắt điểm neo bất động tuyệt đối nếu ý đồ chuyển trọng tâm, nhưng phải giữ chi tiết cần đọc rõ đúng nhịp.

**protected_region:** nếu không cần bảo vệ liên tục, bỏ field. Đây không phải cơ chế tránh logo/caption. Khi có `[l,t,r,b]`, renderer tính `cap=min(720/(fw*(r-l)),1280/(fh*(b-t)))`, lỗi nếu cap<1, rồi có thể hạ scale từng key xuống cap. Vùng bảo vệ trên canvas chuẩn hóa là `L=((cw-fw)/2+l*fw)/cw`, `R=((cw-fw)/2+r*fw)/cw`, tương tự T/B. Sau mapping cửa nhìn, clamp theo `cx=max(0,min(rw-vw,min(rw*L,max(rw*R-vw,cx))))`, tương tự y. Để giữ ý đồ tác giả, chỉ xuất khi scale/camera đã phù hợp mà không phải dựa clamp sửa hộ; mô phỏng cả tác động clamp nếu dùng field này.

**Giới hạn source hiện hành:** 2–3 key, scale 1–1.2; x/y trong [0,1]; pan giữ scale. Source renderer còn giới hạn tốc độ đổi scale 0.1/giây trên đoạn camera sau alignment và có thể giảm biên độ zoom khi shot ngắn. Đây là hành vi kỹ thuật hiện có, không phải quyền biên tập lại gói hoặc bằng chứng timing trước TTS. Sàng lọc biên độ theo thời lượng ước tính, tránh thiết kế nhạy với ngưỡng; không khẳng định scale sau render luôn bất biến. `review_plan.py` cũ chưa mô phỏng đầy đủ rate limit/clamp/rounding; không lấy riêng preview đó làm chứng nhận khớp mọi frame.

**Ending và cửa sổ hệ thống:** giữ quy tắc riêng. Ending dùng `s=min(720/w,1280/h)*0.90/max_scale_cua_shot`; cửa sổ hợp lệ contain + protected_region toàn crop dùng hệ số 0.94 thay 0.90. Raster fw/fh làm tròn xuống số chẵn (tối thiểu 2), rồi các bước canvas/mapping như trên. Ending tâm 0.5, scale 1–1.08; cửa sổ tâm 0.5, scale 1–1.04.

### 9.3. Cue, hiệu ứng và audio

- `from_phrase/to_phrase` đánh số entry từ 0. Cue là chuỗi token nguyên văn khớp duy nhất trong entry; dùng số nguyên entry kèm cue để chia trong câu. So khớp runtime theo token `\w+` casefold; vẫn viết cue đúng nguyên văn để tự kiểm, không dựa việc bỏ dấu câu để làm cue mơ hồ.
- Timestamp cue = thời điểm BẮT ĐẦU từ đầu tiên của cụm cue sau alignment, làm tròn frame 60 fps. `to_cue` shot A và `from_cue` shot B dùng cùng mốc. Không cue ở đầu entry thì dùng biên entry; mốc 0 của video bắt đầu tại 0, mốc N kết thúc video. Không dùng phân số entry để đoán thời gian.
- Tại mốc cue A→B, hiệu ứng `transition_in` của B BẮT ĐẦU. B hiện hoàn chỉnh sau hiệu ứng; không hiểu cue là lúc hiệu ứng đã hoàn tất. Legacy không-fade dài 0.4 giây (24 frame); fade 12 frame/60fps = 0.2 giây. Thời lượng hiệu ứng phải nằm trong shot B. Bắt đầu cue sớm hơn chỉ khi đúng chuyển ý trong lời, không thêm lời hoặc khoảng nghỉ để chữa hiệu ứng.
- Với camera scene, source có render thêm phần đuôi để ghép transition sang scene sau: `F=round(end*60)-round(start*60)+transition_frames_cua_shot_ke_tiep` (scene cuối không cộng); tiến độ keyframe là `frame_index/(F-1)`. Khi QC trước TTS, rà toàn đường 0–1 và cả đoạn đầu B bị transition che; không giả thời gian hữu ích bằng toàn shot.
- `swipe_right` legacy: hướng camera phải, lớp tranh trôi trái; `swipe_left` ngược lại. Bốn hướng dọc và chéo cùng nguyên tắc. Đây là **trượt/zoom nhẹ kèm directional blur**, không phải WIPE reveal. Gói legacy được dùng hiệu ứng này theo enum hợp đồng, phải gọi đúng tên/bản chất khi duyệt, không coi là bằng chứng đã đạt WIPE. WIPE thật chỉ thuộc opt-in V12 đã nghiệm thu riêng; không bắt nâng V12 để xuất ZIP legacy. Zoom dùng transition cùng hướng; fade cho cảnh phù hợp. Để preview hiệu ứng legacy: u<0.5 dùng A, còn lại B; `strength=(2*u nếu u<0.5, ngược lại 2*(1-u))^3`; scale swipe `1+0.10*strength`, dịch A ngược hướng camera tối đa 0.72 kích thước trục, dịch B từ phía đối diện về tâm; blur theo hướng đó với bán kính khoảng `0.075*kích_thước_trục*strength`. Zoom-in scale A=`1+1.8*strength`, B=`1-0.28*strength`; zoom-out A=`1-0.45*strength`, B=`1+1.8*strength`; overscan phản chiếu chỉ là hiệu ứng, không phải phần tranh thật để cứu crop lỗi. Xem hai phía và các mẫu hiệu ứng nếu trọng tâm gần biên. Đây là mô phỏng hành vi, không nhận pixel-identical với blur backend.
- Cue chỉ chuyển hình, không đưa vào text TTS, không chia audio theo shot. Audio chuẩn mới tự mang nhịp dấu câu theo STYLE §4, timeline không cộng thêm 0.18 giây giữa các entry có speech_rhythm_version=1. Audio legacy chưa có marker vẫn giữ khoảng 0.18 giây để không đổi kế hoạch đã chạy. Lead-in 0.15 giây, đuôi khoảng 0.4 giây. Thêm shot không thêm khoảng nghỉ. Không chạy TTS thật ở khâu lập ZIP.

### 9.4. Mặt nạ overlay để agent duyệt trước TTS

Các tọa độ ở đây là trên OUTPUT, gốc trên trái. Đây là mặt nạ lập kế hoạch có biên dự phòng, không phải fit/crop mới hoặc field JSON. Có thể vẽ bằng hình chữ nhật trong preview; không cần có ảnh logo hoặc font gốc trong Project để dùng mặt nạ này.

- Vùng biên tập/UI dự phòng giữ x∈[0.04,0.96], y∈[0.06,0.75]. Phần ngoài không phải nơi đặt chi tiết đang cần đọc; không khẳng định đây là ảnh chụp UI thực của mọi nền tảng/điện thoại. UI người dùng khác ngoài profile này cần yêu cầu riêng, không chặn mặc định chỉ vì chưa có screenshot điện thoại.
- **Manhuavn hiện hành:** logo sau alpha-trim và resize có bbox output `[610,48,1042,168]`, chuẩn hóa `[0.564815,0.025,0.964815,0.0875]`. Để có khoảng thở, dùng mặt nạ bảo thủ `[0.55,0.02,0.98,0.10]`. Không đặt mắt/mặt cần đọc trong hộp đó.
- **Woacomic:** giới hạn logo 0.16W×0.075H; **Xalosach:** giới hạn 0.40W×0.14H. Cả hai neo phải cách `round(.035W)`, trên `round(.025H)`. Khi không có aspect logo để đo hộp chính xác, dùng toàn hộp giới hạn: Woacomic `[0.80,0.02,0.98,0.11]`; Xalosach `[0.55,0.02,0.98,0.17]`. Đây là mặt nạ bảo thủ, không nói bằng dấu chân alpha thật.
- Caption hiện hành là **mỗi từ một event**, uppercase, không phải toàn câu nhiều dòng. Bangers size=225; hai lớp outline 11 và 14; `an5`, tâm `(round(.5W),round(.745H))=(540,1430)`. Logo và caption được đặt SAU chuyển cảnh, không bị hiệu ứng đẩy đi. Trước TTS có thể liệt kê các từ trong nhịp lời; không cần biết timestamp để tránh vùng chữ.
- Nếu không có Bangers/libass để mô phỏng glyph thật, dùng dải caption dự phòng **x=[0,1], y=[0.65,0.85]**, tương ứng `[0,1248,1080,1632]`. Đây là vùng loại trừ bảo thủ cho lập kế hoạch, KHÔNG phải bbox glyph thực mọi từ, không nhận đã dựng phụ đề thật. Không yêu cầu phần thân/chân/nền luôn tránh dải này; chỉ chi tiết đang cần đọc theo lời. Nếu cảnh cần chi tiết trong dải, chọn camera/panel/cue khác hoặc mô phỏng đúng glyph bằng font/libass phù hợp rồi kiểm hộp thật có khoảng thở. Không bỏ mask hoặc hạ chuẩn để nhận PASS.
- Phần vùng xanh còn lại sau trừ mặt nạ là nơi duyệt chi tiết đúng nhịp. Không bắt toàn panel hay mọi nhân vật ở đó đồng thời; không thu nhỏ/cắt mất hình chính cho vừa mask. Dùng mặt nạ đã công bố này đủ để QC trước ZIP theo profile mặc định; không đợi Factory xuất caption/logo mới duyệt.

### 9.5. REF và điều kiện chốt

Cơ chế đã đối chiếu `thumbnail_package.publish`: mỗi `shot_indices` chọn một shot; tool lấy ảnh ghép nguồn → `recipe.crop` và lưu PNG nguyên kích thước crop. **Không fit 9:16, không camera/keyframe, không lấy frame tại 50%, không logo/caption/UI.** Vì vậy trước xuất ZIP, agent tự dựng/mở đúng crop đó và duyệt; không cần đợi Factory hoặc giả định REF luôn 9:16. Ưu tiên crop có bố cục hữu ích cho thumbnail 9:16 nhưng không phá camera/crop kể chuyện để ép tỷ lệ.

Duyệt riêng hai việc: (1) REF crop đẹp, đúng panel, đủ chủ thể và không gutter; (2) viewport video theo mapping và mặt nạ trên. Một bên PASS không thay bên kia. `reviewed=true` xác nhận REF crop dự kiến đã xem thật. Không yêu cầu file -thumb-ref sau gen để cho phép xuất ZIP.

Khi nghiên cứu/lời/hình/nguồn/cue/camera/REF/schema đều đã kiểm và đạt, Project tự đóng ZIP rồi mở lại kiểm. Không coi việc chưa có binary Factory, TTS/alignment hoặc ảnh REF thành phẩm trong Project là blocker mặc định. Số shot, số preview và báo cáo PASS không thay việc xem hình, sửa lỗi và lưu kế hoạch hoàn chỉnh.

## Phụ đề không dấu câu

Phụ đề từng từ chỉ hiện chữ/số, không hiện dấu câu. “ở nhà.” hiện lần lượt “Ở” rồi “NHÀ”. Giữ dấu tiếng Việt, thứ tự từ và thời gian alignment; bỏ token chỉ chứa dấu câu, không tạo sự kiện phụ đề rỗng. Không sửa narration/TTS hoặc khoảng nghỉ để phục vụ quy tắc hiển thị này.
