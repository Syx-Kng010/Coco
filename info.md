
# Mô tả dự án 

## Dự án này là gì ?

Tôi đang thiết kế một Robot quản gia thông minh có tích hợp AI, chú robot này tên là Coco.
Coco dùng hệ thống AI local nên sẽ hoạt động được cả offline và online.
## Khả năng của Coco

Coco sẽ quản lý các thiết bị điện của nhà thông minh, Coco có thể nghe, nó, nhìn và di chuyển. 
Lưu ý : coco sẽ không tự ý hoạt động mà chỉ hoạt động khi nhận lệnh của người dùng 
### một số ví dụ 

1.  Ví dụ 1:
	 Người dùng nói : Coco tiến lên trước 5cm 
	 Coco phản hồi : Coco đi đây
	 Coco hành động : tự tiến lên trước 5cm.
2.  Ví dụ 2:
	 Người dùng nói: Mấy giờ rồi Coco 
	 Coco phản hồi : dạ 4 giờ 15 phút ạ 
	 Coco hành động : Không thực hiện hành động gì cả, chỉ trả lời dựa trên API
3.    Ví dụ 3:
	 Người dùng nói : Coco Kiểm tra độ sáng của đèn phòng khách đi 
     Coco phản hồi : Đèn đang sáng ở mức 75%
     Coco hành động : Không có hành động cơ học diễn ra, nhưng Coco sẽ tự kiểm tra hệ thống nhà thông minh để phản hồi 
4.    Ví dụ 4:
	 Người dùng nói : Coco nhìn nè, có thấy tôi đang cầm gì không ?
     Coco phản hồi : Bạn đang cầm 1 quả cà chua 
     Coco hành động : Không có hành cơ học diễn ra, nhưng coco sẽ tự kiểm tra hệ thống nhận diện hình ảnh để đưa ra phản hồi 

## Kiến trúc phần cứng điều khiển 

### Kiến trúc mạch điều khiển 

Chưa bàn về các ngoại vi, phần này chỉ tập trung nói về tất cả các vi điều khiển nằm trên thân của Coco và Vi điều khiển của nhà thông minh. Ta sẽ nói chi tiết về vai trò của từng vi điều khiển luồng dữ liệu và giao thức dùng để giao tiếp với các vi điều khiển khác.

#### Kiến trúc điều khiển nhà thông minh

- Mạch điều khiển : STM32F103C6T8 ( tôi sẽ gọi là STM32B còn STM bên robot tôi sẽ gọi là STM32A ) được tích hợp thêm một ESP32 C3 mini thông qua UART 
- STM32B sẽ đọc các giá trị cảm biến gửi qua ESP, và esp gửi các dữ liệu này lên broker bằng giao thức MQTT và node-red lấy về hiển thị lên dashboard chung, các dữ liệu cũng sẽ liên tục lưu vào InfluxDB. 
- Khi người dùng điều khiển trên dashboard, thì cũng dữa trên giao thức Mqtt, lệnh điều khiển được gửi về ESP và truyền xuống STM32B để kiều khiển. Trạng thái của nhà sẽ được ESP32-C3 gửi chu kỳ đến ESP32-S3 trên robot, thông qua wifi. 
- Đặc biệt, lệnh điều khiển cũng sẽ được gửi đến từ ESP32-S3 ( lệnh điều khiển này xuất hiện như thế nào và cấu trúc như thế nào thì hãy đọc phần Giao tiếp với ESP32 - S3 của mini-PC ở phía dưới nhé ).

#### Kiến trúc điều khiển phân cấp trên thân coco 

Coco sẽ hoạt động với 3 mạch điều khiển nằm trên thân đó là STM32, ESP32 và Mini-PC. Ta sẽ phân tích từng vi điều khiểu riêng biệt, đặc biệt thông Mini-PC sẽ rất đáng chú ý, nó là bộ não của Coco nên hãy đọc kỹ thông tin phần này 

##### Mini-PC 
- **Loại**: Mini-PC thực chất được tội chế lại từ điện thoại samsung galaxy Zflip 5, tôi gỡ bỏ các phần không cần thiết như màn hình khung vỏ. Chỉ giữ lại các phần quan trọng để phần mềm bên trong vẫn chạy được mà không cần tương tác cảm ứng. 
- **Nhiệm vụ**: Mini-PC chính là bộ não của hệ thống nó sẽ đảm nhận đồng thời các nhiệm vụ dưới đây theo 1 workflow hoàn chỉnh
	1. Speech to Text : Ta tận dụng microphone của điện thoại để thu âm, người dùng sẽ ra lệnh điều khiển hoặc hỏi đáp với Coco, khi đó micro sẽ thu âm lại câu nói của người dùng và dùng Whisper với model ggml-medium-q5_0.bin để chuyển Speech đó thành văn bản 
	2. Nhận diện hình ảnh : Tận dụng camera để kết nối với các mô hình pre-trained trên yolo, nhận diện và trả về output dạng json để đưa đến mô hình AI local xử lý. Lưu ý chức năng này chỉ được sử dụng khi người dùng yêu cầu, không bật camera liên tục. 
	3. Model AI local : Để Coco có thể chạy được offline, ta tận dụng phần cứng của z-flip 5 chạy một mô hình AI - local phù hợp. Ta sẽ cho AI vào một harness và dùng langgraph thiết kế trình tự xử lý phù hợp, ta sẽ ép transcript đọc được từ STT hoặc nhận diện hình ảnh vào khung prompt có sẵn cho mỗi trường hợp ( khung prompt này sẽ được thiết kế sau ) sau đó gọi API đến model của llama.cpp và ép structure output theo json schema được thiết kế từ trước. Lưu ý: prompt có thể có nhiều trường hợp tuy nhiên respone thì chỉ có đúng 1 định dạng duy nhất ( Chi tiết về Prompt và Respone sẽ được nhắc đến ở phần sau )
	4. Text to Speech : Ta sẽ tận dụng speaker của phone và thuật toán parser respone của model để làm phản hồi bằng giọng nói của Coco
	5. Database : ta chạy influxDB để lưu các data vào database
	
 - **Giới hạn**: Output mà Model AI local đưa ra không được ngay lập tức đưa đến firmware của các vi điều khiển khác mà phải đi qua hệ thống output validation để kiểm trạ độ hợp lệ trước khi đưa xuống
 - **Giao tiếp**:  Mini-PC chỉ có 1 đầu type-C, vì thế ta sẽ nối đầu type-C này với 1 hub có 1 đầu USB-C data, 1 đầu USB thường và 1 type-C để sạc.
	 - Giao tiếp với ESP32-S3:
		 - Giao thức : UART ( thông qua đầu USB - C data của hub ) 
		 - luồng 1 Mini-PC -> ESP32-S3 : ví dụ khi người dùng hỏi trạng thái của thiết bị nào đó trong nhà thông minh, thì respone sinh ra từ model sẽ được gửi xuống ESP32-S3 và ESP32-S3 sẽ gửi phản hồi này đến ESP32-C3 để mạch điều khiển bên đó xử lý và gửi ngược kết quả về 
		 - luồng 2 ESP32 -S3 -> Mini-PC : như đã nói ở trên, mạch điều khiển bên nhà thông xử lý và gửi ngược kết quả về, kết quả này sẽ truyền lên ESP32 - C3 và truyền đến ESP32-S3 qua wifi, khi này ESP32-S3 gửi data lên database để lưu trữ và giúp mô hình AI biết trạng thái hiện tại của nhà thông minh 
	- Giao tiếp với STM32A :
		- Giao thức UART ( thông qua đầu USB của hub )
		- luồng 1 Mini - PC -> STM32 : Nếu respone qua được bước output validation thì nó sẽ được gửi xuống firmware của STM32A và thuật toán sẽ parse respone ra và điều khiển theo yêu cầu
##### STM32A
- **Loại** : STM32F103C6T8
- **Nhiệm vụ**: Điều khiển và thu thập dữ liệu từ toàn bộ ngoại vi trên Robot, nó sẽ nhận lệnh điều khiển dạng Json được gửi xuống từ Mini-PC và parse ra thành lệnh điều khiển theo thuật toán trong firmware. 
- **Giới hạn** : Có khả năng gửi dữ liệu hệ thống đến mini-PC để lưu trữ, tuy nhiên Không có khả năng tự điều khiển, chỉ hoạt động theo yêu cầu gửi xuống từ mini - PC và các điều khiển của người dùng trên node-red. 
- **Giao tiếp**:
	- Giao tiếp với ESP32 : 
		- Giao thức : UART 
		- Luồng 1 STM32 -> ESP32 : STM32 sẽ giao tiếp với ESP32-S3 để gửi các thông số mà cảm biến thu thập để ESP32-S3 gửi đến node-red trên thiết bị các nhân của người dùng để người dùng nhìn một cách trực quan hơn. 
		- Luồng 2 ESP32 -> STM32 : người dùng sẽ điều khiển di chuyển của robot như một xe điều khiển từ xa, các dữ liệu điều khiển sẽ được nodered gửi về ESP sau đó ESP gửi đến STM, và STM sẽ hoạt động theo. 
		- Giao tiếp với Mini-PC :
			- Giao thức : UART 
			- Luồng 1 STM32 -> Mini-PC : STM32 cũng sẽ đồng thời gửi các dữ liệu thu thập được từ cảm biến đến Mini-PC để Mini-PC lưu trữ vào Database
			- Luồng 2 Mini - PC -> STM32: như đã nói ở trên rồi
##### ESP32-S3
- **Loại** : ESP32-S3 
- **Nhiệm vụ**: là cầu nối vận chuyển dữ liệu giữa Coco với nhà thông minh  và giữa Coco với dashboard điều khiển của người dùng
- **Giới hạn** : chỉ để truyền thông dữ liệu, không có khả năng quyết định hay can thiệp điều khiển gì
- **Giao tiếp** : Cách ESP32-S3 giao tiếp với các ngoại vi khác đều đã được đề cập ở trên nên không nhắc lại nữa, ta sẽ chỉ tìm hiểu về cách thức giao tiếp giữa ESP32-S3 vs dashboard điều khiển của người dùng 
	- **Lưu ý**: chức năng này muốn sử dụng phải có wifi
	- Giao thức : MQTT 
	- ESP32-S3 sẽ điều phối data từ dashboard xuống STM32A và mini-PC theo từng trường hợp khác nhau, ta sẽ gửi data lên các topic thống nhất và 1 server broker thống nhất luôn
	
	

## Prompt và Output của model AI local trên thân Coco

- Như đã đề cập ở trên ta sẽ có các bộ system prompt cố định ứng với từng trường hợp, sau đó ép transcript hoặc output từ hệ thống nhận dạng hình ảnh vào system prompt này. 
- Ta có các trường hợp system prompt sau:
	1. người dùng hỏi Coco thấy gì không : Khi này người dùng vật thể gì đó đến camera và hỏi coco là biết cái gì đây không, text được whisper dịch ra và đồng thời khi này model yolo sẽ phân tích và xuất ra output dạng json, ta ép cả 2 loại output này vào system prompt được thiết kế riêng cho trường hợp này và gửi đến model 
	2. Người dùng ra lệnh bằng giọng nói và ra lệnh điều khiển di chuyển hoặc hỏi đáp, Whisper sẽ phân tích giọng nói thành văn bản và ép văn bản vào system prompt cho trường hợp này và gửi đi. kết quả sau khi validation sẽ được gửi đến STM32A để parse và điều khiển. Các trường hợp dưới đây sẽ dùng system prompt này :
		1. Người dùng hỏi các câu hỏi chung chung như mấy giờ, thời tiết như nào 
		2. Người dùng hỏi các thông số hệ thống 
		3. Người dùng ra lệnh điều khiển di chuyển
	3. Người dùng ra lệnh bằng giọng nói và ra lệnh điều khiển nhà thông, Whisper sẽ phân tích giọng nói thành văn bản và ép văn bản vào system prompt cho trường hợp này và gửi đi, kết quả sau khi validation sẽ được gửi đến ESP32-S3 và để nó truyền qua ESP32-C3 mini ở nhà thông minh