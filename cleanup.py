"""Delete videos/covers of reels posted more than 30 days ago (keeps Pages small)."""
import json
import os
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
posted = json.load(open(os.path.join(HERE, 'posted.json'))) if os.path.exists(os.path.join(HERE, 'posted.json')) else {}
cutoff = date.today() - timedelta(days=30)
for day, info in posted.items():
    if date.fromisoformat(day) < cutoff:
        stamp, num = info['video'].split('_')[:2]
        for sub, name in (('videos', info['video']), ('covers', f'{stamp}_{num}_cover.jpg')):
            p = os.path.join(HERE, sub, name)
            if os.path.exists(p):
                os.remove(p)
                print('removed', p)
