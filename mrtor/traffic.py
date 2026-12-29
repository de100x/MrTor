from datetime import date, timedelta
import json
from time import monotonic

import libtorrent as lt


class Traffic:
    def __init__(self, store, records):
        self.store = store
        saved = store.get("traffic_baseline")
        if saved is None:
            down, up = 0, 0
            for record in records:
                if record.resume:
                    try:
                        params = lt.read_resume_data(record.resume)
                        down += max(0, params.total_downloaded)
                        up += max(0, params.total_uploaded)
                    except (RuntimeError, TypeError, ValueError):
                        pass
            saved = json.dumps([down, up])
            store.set("traffic_baseline", saved)
        self.baseline = json.loads(saved)
        self.session = (0, 0)
        self.external_bytes = 0
        self.last_sample = monotonic()
        self.next_poll = self.last_sample

    def poll(self, session):
        now = monotonic()
        if now >= self.next_poll:
            session.post_session_stats()
            self.next_poll = now + 5

    def sample(self, values):
        now = monotonic()
        latest = (values["net.recv_payload_bytes"], values["net.sent_payload_bytes"])
        delta = tuple(max(0, current - old) for current, old in zip(latest, self.session))
        self.store.record_traffic(date.today().isoformat(), *delta, now - self.last_sample)
        self.session, self.last_sample = latest, now

    @staticmethod
    def totals(down, up):
        return {"downloadedBytes": down, "uploadedBytes": up, "ratio": up / down if down else None}

    def summary(self):
        start = date.today() - timedelta(days=29)
        totals, days = self.store.traffic(start.isoformat())
        return {"current-stats": self.totals(self.session[0] + self.external_bytes, self.session[1]),
                "cumulative-stats": self.totals(*(a + b for a, b in zip(totals, self.baseline))),
                "days": [{"date": day, "downloadedBytes": down, "uploadedBytes": up,
                          "downloadRate": round(down / seconds) if seconds > 0 else 0,
                          "uploadRate": round(up / seconds) if seconds > 0 else 0}
                         for day, down, up, seconds in days]}
