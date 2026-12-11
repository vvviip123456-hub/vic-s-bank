# 升級說明 — Lisa & Rody 雲端銀行（質感版）

## 改了什麼
- 視覺：暖米底色、深藍金漸層存款大卡、圓角白卡、柔和陰影、Noto Sans TC 字體
- 存款卡直接顯示本月存入 / 本月支出
- 打卡區加上進度條和「本週已完成 X / 7 天」以及目前可領獎金
- 今天的打卡改成一顆大按鈕，不用在小圓圈裡找今天
- 新增「近 6 個月收支趨勢」長條圖（綠＝存入、紅＝支出）
- 交易紀錄金額顯示 +$ / -$，千分位逗號
- 花錢改用表單，送出後自動清空

## 功能完全沒動
每月 10 日配息（0.797%）、週一 14:00 結算打卡獎金（1 天 $10 … 7 天 $100）、
小孩支出、爸爸新增存款 / 修改 / 刪除紀錄，邏輯都和舊版一樣。

## ⚠️ 安全：一定要先做這件事
舊版把爸爸密碼直接寫在 main.py，而且 repo 是公開的，
等於密碼已經公開了。**新版已經把密碼從程式碼裡拿掉，改用 Secrets。**

1. 到 Streamlit Cloud 打開這個 App → Settings → Secrets
2. 貼上以下三行（密碼請換一組全新的）：
```
SUPABASE_URL = "https://tnjmtcldhwzwheylyzwi.supabase.co"
SUPABASE_ANON_KEY = "你的 Supabase anon key"
DAD_PASSWORD = "換一組新的爸爸密碼"
```
3. 沒設定 `DAD_PASSWORD` 之前，爸爸管理區會顯示設定提醒、無法登入，這是故意的。
4. 建議也檢查 Supabase 的 Row Level Security，確保只有 anon key 能讀寫 `transactions`。

## 如何部署
把 `main.py` 蓋掉舊檔，commit 並 push 到 GitHub，Streamlit Cloud 會自動重新部署。
本機測試：`pip install -r requirements.txt`，再 `streamlit run main.py`。
