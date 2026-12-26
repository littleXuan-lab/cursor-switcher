"""Local, per-character progression. Wall time lets a shift finish while DeskVibe is closed."""

import json
import os
import sqlite3
import time
from contextlib import closing
from dataclasses import asdict, dataclass, field
from pathlib import Path

NAMES = {"qingxue": "顾晴雪", "qianxiao": "千筱"}
SAVE = Path(os.getenv("LOCALAPPDATA", Path.home())) / "DeskVibe" / "life.sqlite3"
BONDS = ((0, "初识"), (20, "熟悉"), (50, "好友"), (80, "知己"), (100, "挚友"))
TOUCH_INTERVAL = 300


@dataclass(frozen=True)
class Job:
    name: str
    seconds: int
    cost: int
    coins: int


@dataclass(frozen=True)
class Item:
    name: str
    price: int
    energy: int
    love: int
    favorite: str = ""

    def affection(self, pet):
        return self.love + (3 if self.favorite == pet else 0)


JOBS = {
    "bakery": Job("面包店帮忙", 30, 8, 15),
    "art": Job("插画约稿", 300, 18, 50),
    "radio": Job("星夜电台", 1200, 32, 120),
}
SHOP = {
    "bun": Item("猫咪面包", 10, 20, 1),
    "coffee": Item("冰美式", 18, 25, 2, "qingxue"),
    "milk": Item("草莓牛奶", 18, 25, 2, "qianxiao"),
    "flowers": Item("向日葵花束", 25, 0, 6),
    "pendant": Item("雪晶吊坠", 50, 0, 11, "qingxue"),
    "bow": Item("樱花发带", 50, 0, 11, "qianxiao"),
}


class Unavailable(ValueError):
    """The requested action is no longer available."""


@dataclass
class Profile:
    updated: int
    coins: int = 60
    energy: int = 100
    love: int = 0
    inventory: dict = field(default_factory=dict)
    job: str = ""
    due: int = 0
    wages: int = 0
    touch_at: int = 0

    @property
    def rank(self):
        return sum(self.love >= threshold for threshold, _ in BONDS) - 1

    def wage(self, job):
        return (job.coins * (100 + self.rank * 5) + 50) // 100

    def recover(self, now):
        # No recovery during work. Preserve partial minutes even across saves.
        minutes = max(0, now - self.updated) // 60
        self.energy = min(100, self.energy + minutes)
        self.updated += minutes * 60

    def can_use(self, item):
        return self.love < 100 or (item.energy and self.energy < 100)

    def act(self, pet, action, key, now):
        if action == "start":
            if self.job:
                raise Unavailable("已有工作，结束并领薪后再接单吧。")
            job = JOBS[key]
            if self.energy < job.cost:
                raise Unavailable("体力不足，吃点东西或休息一会儿吧。")
            self.energy -= job.cost
            self.job = key
            self.updated = self.due = now + job.seconds
            self.wages = self.wage(job)
            return f"接下了「{job.name}」，完成后可领 {self.wages} 金币。"
        if action == "claim":
            if not self.job or key != self.job or now < self.due:
                raise Unavailable("这份工作暂无可领取的薪酬。")
            reward = self.wages
            self.coins += reward
            self.wages = self.due = 0
            self.job = ""
            return f"工作完成！已收到 {reward} 金币。"
        if action == "touch":
            if now < self.touch_at or self.love >= 100:
                raise Unavailable("稍后再来摸摸头吧。")
            self.touch_at = now + TOUCH_INTERVAL
            before = self.love
            self.love = min(100, before + 2)
            return f"摸摸头，好感度 +{self.love - before}。"
        item = SHOP[key]
        qty = self.inventory.get(key, 0)
        if action == "buy":
            if self.coins < item.price:
                raise Unavailable("金币不足，可以先去打工。")
            self.coins -= item.price
            self.inventory[key] = qty + 1
            return f"{item.name} × 1 已放入背包，花费 {item.price} 金币。"
        if action != "use" or not qty or not self.can_use(item):
            raise Unavailable("背包里没有这件物品，或属性已经满了。")
        self.inventory[key] -= 1
        health = min(100 - self.energy, item.energy)
        love = min(100 - self.love, item.affection(pet))
        self.energy += health
        self.love += love
        effects = "，".join(f"{name} +{n}" for name, n in (("体力", health), ("好感度", love)) if n)
        return f"收到{item.name}，{effects}！"


class LifeStore:
    def __init__(self, path=SAVE, clock=time.time):
        self.path = Path(path)
        self.clock = clock
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db:
            db.execute("CREATE TABLE IF NOT EXISTS profiles (pet TEXT PRIMARY KEY, data TEXT NOT NULL)")

    def _connect(self):
        return sqlite3.connect(self.path, timeout=0.15)

    @staticmethod
    def _load(db, pet, now):
        row = db.execute("SELECT data FROM profiles WHERE pet=?", (pet,)).fetchone()
        p = Profile(**json.loads(row[0])) if row else Profile(updated=now)
        p.recover(now)
        return p

    def read(self):
        now = int(self.clock())
        with closing(self._connect()) as db:
            return {pet: self._load(db, pet, now) for pet in NAMES}

    def perform(self, pet, action, key=""):
        # Read and mutate under the same lock, including across multiple app windows.
        if pet not in NAMES:
            raise ValueError(pet)
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            now = int(self.clock())
            profile = self._load(db, pet, now)
            old_rank = profile.rank
            result = profile.act(pet, action, key, now)
            db.execute("INSERT OR REPLACE INTO profiles VALUES (?,?)", (pet, json.dumps(asdict(profile))))
            if old_rank < profile.rank:
                result += f" 达到「{BONDS[profile.rank][1]}」，新工作薪酬 +{profile.rank * 5}%。"
            return result
