# Cấu hình bộ kit (router đẩy dữ liệu)

## 1. EGA và DTI
- EGA: option 2 (Communications ID) = 1.
- DTI, Boiler settings: MM Enable = 0, EGA Enable = 1 (không có MM).
- DTI settings: 8 = 0 (hệ mét), 20 = 1 (chỉ đọc), 21 = 1, 53 = 502.
- Mạng: 43 = 0, 40 = 192.168.8.50, 41 = 255.255.255.0, 42 = 192.168.8.1.
- 25 = 2 và 26 = 192.168.8.1: chỉ router được đọc.
- I/O module: Analogue Input 1 Type = 1 (4-20 mA), Min/Max theo dải lưu lượng kế, chọn đúng Rate Type.

## 2. Địa chỉ thanh ghi (bắt buộc)
Điền vào `router/config.json`, lấy từ manual DTI mục 9.1.4 (EGA, trang 102) và 9.1.5 (I/O, trang 104).
Nhập đúng số trong manual (ví dụ 3xxxx), script tự đổi sang offset. Kiểm tra lại cả hệ số `scale`.
Thử nhanh khi có MM (MM ID 1): O2 30115, CO2 30116, CO 30117, nhiệt độ khói 30118, NO 30120, scale 0.1.

## 3. Turso
Tạo database tại app.turso.tech, lấy Database URL và token (read & write).

## 4. Render
Đẩy thư mục `backend` lên GitHub, tạo Web Service (region Singapore).
- Build: `pip install -r requirements.txt`
- Start: `uvicorn app:app --host 0.0.0.0 --port $PORT`
- Environment: `TURSO_URL`, `TURSO_TOKEN`, `API_KEY`, `READ_KEY` (hai chuỗi ngẫu nhiên dài, khác nhau)

## 5. Router GL-X3000
Lắp SIM, có internet, rồi sửa `server_url`, `api_key` trong config.json. Từ máy tính:

    ssh root@192.168.8.1 "mkdir -p /root/kit-agent"
    scp -O router/agent.py router/config.json root@192.168.8.1:/root/kit-agent/
    scp -O router/kit-agent root@192.168.8.1:/etc/init.d/

Trên router (ssh):

    opkg update && opkg install python3 python3-sqlite3 ca-bundle
    sed -i 's/\r$//' /etc/init.d/kit-agent
    python3 /root/kit-agent/agent.py --test

So kết quả với màn hình DTI. Khớp thì chạy:

    chmod +x /etc/init.d/kit-agent
    /etc/init.d/kit-agent enable
    /etc/init.d/kit-agent start
    logread -f

## 6. Kiểm tra
- Mở `https://TEN-APP.onrender.com/docs`, gọi `/api/latest` với `device_id=kit-01` và READ_KEY.
- Rút SIM 5 phút, cắm lại, gọi `/api/history`: không được hổng dữ liệu (`start`, `end` là Unix time).
- Trước mỗi đợt khảo sát, chờ router có internet để đồng bộ giờ.
- Nâng firmware có thể xóa gói và script, cần cài lại.
