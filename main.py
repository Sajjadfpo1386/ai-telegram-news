import os
import requests

TOKEN = os.environ["BOT_TOKEN"]
CHANNEL = "-1006039065807"

url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"

response = requests.post(url, data={
    "chat_id": CHANNEL,
    "text": "🚀 تست اتصال ربات اخبار جنوب با موفقیت انجام شد!"
})

print(response.json())
