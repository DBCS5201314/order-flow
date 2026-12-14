import time


class SessionClock:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.last = clock()
        self.fraction = 0.0
        self.running = False

    def tick(self, active):
        current = self.clock()
        elapsed = max(0, current - self.last) if self.running else 0
        self.last, self.running = current, active
        self.fraction += elapsed
        seconds = int(self.fraction)
        self.fraction -= seconds
        return seconds

    def reset(self):
        self.last, self.fraction, self.running = self.clock(), 0, False


def duration(seconds):
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    return f'{days}d {hours}h {minutes}m {secs}s'
