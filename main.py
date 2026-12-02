import os
import requests

TOKEN = os.environ["BOT_TOKEN"]
CHANNEL = "@jonobnewschannel"

url = f"https://api.telegram.org/bot{TOKEN}/getChat"

response = requests.get(
    url,
    params={"chat_id": CHANNEL}
)

print(response.json())
