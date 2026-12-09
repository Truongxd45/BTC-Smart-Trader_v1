# BTC Smart Trader 1.0 — hướng dẫn tiếng Việt

## Chức năng và giới hạn an toàn
- Bảng điều khiển BTC/USDT lấy nến 1 giờ từ Binance Spot Testnet.
- Tín hiệu minh họa EMA9/EMA21 + RSI14.
- Telegram nhận cảnh báo khi xuất hiện giao cắt tín hiệu mới (nếu đã cấu hình).
- Nút duyệt chỉ ghi giao dịch vào ví mô phỏng SQLite.
- **Không có chức năng gửi lệnh lên Binance. Không dùng tiền thật.**
- Bản 1.0 chưa phải hệ thống đầu tư hoàn chỉnh; cần kiểm thử, bổ sung bảo mật, MACD, quản lý lệnh và giám sát trước khi cân nhắc các bước tiếp theo.

## Biến môi trường trên Railway
- `DB_PATH=/data/btc_trader.db`
- `DASHBOARD_USER` (tên đăng nhập tự đặt)
- `DASHBOARD_PASSWORD` (mật khẩu mạnh, tối thiểu 16 ký tự)
- `PAPER_INITIAL_USDT=1000`
- `PAPER_TRADE_USDT=50`

## Triển khai bằng Android
1. Tải ZIP và giải nén bằng ứng dụng quản lý tệp.
2. Tạo tài khoản GitHub và đăng nhập bằng Chrome.
3. Tạo repository mới, ví dụ `btc-smart-trader`.
4. Dùng GitHub web để tải lên các tệp trong thư mục dự án (hoặc tạo repo và upload ZIP đã giải nén; GitHub không chạy trực tiếp ZIP).
5. Tạo tài khoản Railway, đăng nhập bằng GitHub.
6. New Project → Deploy from GitHub Repo → chọn `btc-smart-trader`.
7. Railway nhận diện `requirements.txt`; đặt Start Command: `uvicorn app:app --host 0.0.0.0 --port $PORT`.
8. Trong service → Variables, thêm các biến môi trường ở trên, đặc biệt `DASHBOARD_USER` và `DASHBOARD_PASSWORD`. Không dùng mật khẩu trùng với tài khoản khác.
9. Trong service → Settings/Volumes, tạo Volume mount path `/data` để giữ ví và lịch sử sau khi redeploy.
10. Trong Settings → Networking, tạo public domain.
11. Mở URL Railway trên Chrome Android. Thêm vào màn hình chính qua menu Chrome → Add to Home screen.

## Thông báo trực tiếp trên Android
1. Triển khai ứng dụng trên Railway bằng HTTPS; đặt `DASHBOARD_USER` và `DASHBOARD_PASSWORD`.
2. Mở domain Railway trên Chrome Android và đăng nhập.
3. Chọn menu Chrome → Add to Home screen (Thêm vào màn hình chính).
4. Mở ứng dụng từ biểu tượng trên màn hình chính.
5. Nhấn **Bật thông báo trên điện thoại**, sau đó chọn Cho phép.
6. Railway phải có Volume mount path `/data`, để lưu khóa VAPID và các đăng ký thông báo.
7. Khi có tín hiệu mới, máy chủ gửi thông báo đẩy tới điện thoại đã đăng ký. Nhấn thông báo để mở ứng dụng.

Không cần Telegram, Bot Token hoặc Chat ID. Thông báo phụ thuộc vào quyền Chrome/Android và chế độ tiết kiệm pin của điện thoại.

## Binance Testnet
Để kiểm tra endpoint công khai, ứng dụng gọi `https://testnet.binance.vision/api/v3/klines`.
Không cần API key để lấy dữ liệu nến công khai. Bản này không cần API key Testnet vì chưa đặt lệnh.
Binance Spot Testnet: https://testnet.binance.vision/
Tài liệu: https://developers.binance.com/docs/binance-spot-api-docs

## Chi phí
Railway Hobby hiện có mức tối thiểu 5 USD/tháng và bao gồm 5 USD usage credit; phần dùng vượt mức có thể tính thêm. Theo dõi Usage/Billing và đặt giới hạn chi tiêu. Giá và điều kiện có thể thay đổi.

## Bảo vệ truy cập
- Trang và API yêu cầu HTTP Basic Authentication; trình duyệt sẽ hỏi tên đăng nhập/mật khẩu.
- `/health` là endpoint công khai chỉ trả trạng thái, không chứa dữ liệu tài khoản.
- Không chia sẻ URL kèm thông tin đăng nhập. Dùng mật khẩu riêng, mạnh; thay ngay nếu nghi bị lộ.

## Kiểm tra sau triển khai
- Mở `https://<domain>/health` phải trả về `{"ok":true,...}`.
- Mở trang chính và kiểm tra giá, RSI, EMA.
- Nếu giá không tải, kiểm tra Railway Deploy Logs.
- Sau khi cài Telegram, chờ tín hiệu mới để nhận tin; không có tín hiệu thì không có tin nhắn.
- Ví mô phỏng mặc định 1.000 USDT; mỗi lần mua mô phỏng tối đa 50 USDT.
