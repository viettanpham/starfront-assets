# Thả ảnh pilot mới vào đây (tự phát hành)

Cấu trúc: `incoming/pilots/<pilotId>/<ảnh>` hoặc `incoming/pilots/<pilotId>/<loại ảnh>/<ảnh>`
- pilotId: alviss, eric, marcus, victor, kaelen, lyra, selena, valentine, fortuna, aria, rhea, nova (chữ thường)
- Ảnh: .png .jpg .jpeg .webp. Tên file = mã ảnh (trùng tên ảnh cũ = thay ảnh cũ).
- Thư mục con (vd `beach`, `combat`) = loại ảnh; không có thì loại = `base`.

Đẩy lên nhánh `release/r4-pilot-v2-staging-20261112` -> GitHub Action "Auto release pilot assets" tự:
đổi webp (cao tối đa 1600px), tạo ảnh nhỏ 300x400 + 192x192, cập nhật gallery, tạo tag `v4.N-assets-r4.N`,
trỏ kênh `dream-ace-v2-preview` sang tag mới. Ảnh trong thư mục này bị xóa sau khi xử lý.
Muốn người chơi thấy: chạy workflow "Promote dream_ace_v2 channel" trên tab Actions.
