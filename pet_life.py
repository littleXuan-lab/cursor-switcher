"""Local, per-character progression. Wall time lets a shift finish while DeskVibe is closed."""

import json
import os
import random
import sqlite3
import time
from contextlib import closing
from dataclasses import asdict, dataclass, field
from pathlib import Path

NAMES = {"qingxue": "顾晴雪", "qianxiao": "千筱"}
SAVE = Path(os.getenv("LOCALAPPDATA", Path.home())) / "DeskVibe" / "life.sqlite3"
SKILLS = {"craft": "巧手", "ideas": "灵感", "voice": "表达"}
XP_PER_LEVEL = 3
MAX_LEVEL = 10
DAILY_WINS = 3
MAX_TURNS = 12
DAILIES = {"claim": "领取一次薪酬", "use": "喂食或送礼一次", "win": "赢一次小游戏"}
TOUCH_INTERVAL = 300


@dataclass(frozen=True)
class Bond:
    threshold: int
    name: str
    pay: int
    saving: int = 0
    faster: int = 0
    extra_xp: int = 0


BONDS = (
    Bond(0, "初识", 0),
    Bond(20, "熟悉", 5),
    Bond(50, "好友", 10, saving=10),
    Bond(80, "知己", 15, saving=10, faster=10),
    Bond(100, "挚友", 20, saving=10, faster=10, extra_xp=1),
)


@dataclass(frozen=True)
class Job:
    name: str
    seconds: int
    cost: int
    coins: int
    primary: str
    secondary: str
    xp: int
    level: int = 0


@dataclass(frozen=True)
class Terms:
    seconds: int
    cost: int
    pay: int
    xp: int
    skill_bonus: int
    bond_bonus: int


def percent(value, change):
    return (value * (100 + change) + 50) // 100


def local_day(now):
    return time.strftime("%Y-%m-%d", time.localtime(now))


@dataclass(frozen=True)
class Item:
    name: str
    price: int
    energy: int
    love: int
    favorite: str = ""
    skill: str = ""

    def affection(self, pet):
        return self.love + (3 if self.favorite == pet else 0)


JOBS = {
    "bakery": Job("面包店帮忙", 30, 8, 15, "craft", "voice", 1),
    "art": Job("插画约稿", 300, 18, 50, "ideas", "craft", 2),
    "radio": Job("星夜电台", 1200, 32, 120, "voice", "ideas", 3),
    "cake": Job("庆典蛋糕师", 120, 12, 45, "craft", "ideas", 2, 3),
    "gallery": Job("画展策划", 600, 22, 110, "ideas", "voice", 3, 3),
    "concert": Job("演唱会主唱", 1800, 38, 240, "voice", "craft", 4, 3),
    "florist": Job("花店助理", 90, 10, 25, "craft", "ideas", 1),
    "menu": Job("甜品菜单设计", 180, 14, 36, "ideas", "voice", 2),
    "story": Job("童话朗读", 240, 16, 43, "voice", "craft", 2),
    "leather": Job("皮具设计师", 480, 21, 115, "craft", "voice", 3, 6),
    "stars": Job("天文观测员", 1500, 34, 235, "ideas", "craft", 4, 6),
    "theatre": Job("剧场领演", 2700, 48, 395, "voice", "ideas", 5, 6),
}
JOB_PAGES = {
    "日常": ("bakery", "art", "radio"),
    "街区": ("florist", "menu", "story"),
    "进阶": ("cake", "gallery", "concert"),
    "大师": ("leather", "stars", "theatre"),
}
SHOP = {
    "bun": Item("猫咪面包", 10, 20, 1),
    "coffee": Item("冰美式", 18, 25, 2, "qingxue"),
    "milk": Item("草莓牛奶", 18, 25, 2, "qianxiao"),
    "flowers": Item("向日葵花束", 25, 0, 6),
    "pendant": Item("雪晶吊坠", 50, 0, 11, "qingxue"),
    "bow": Item("樱花发带", 50, 0, 11, "qianxiao"),
    "rice": Item("爱心蛋包饭", 26, 55, 2),
    "soda": Item("海盐汽水", 24, 35, 3, "qingxue"),
    "mousse": Item("莓果慕斯", 30, 30, 5, "qianxiao"),
    "yarn": Item("毛线编织包", 45, 0, 0, skill="craft"),
    "palette": Item("彩虹调色盘", 45, 0, 0, skill="ideas"),
    "songbook": Item("发声练习册", 45, 0, 0, skill="voice"),
}
SHOP_PAGES = {
    "美食补给": ("bun", "coffee", "milk", "rice", "soda", "mousse"),
    "礼物与训练": ("flowers", "pendant", "bow", "yarn", "palette", "songbook"),
}
GAMES = {
    "train": ("记忆翻牌", "cards", "12 回合配齐 6 对图案"),
    "lights": ("点亮星空", "lamp", "12 步点亮全部星星"),
    "math": ("心算小铺", "calculator", "6 道题答对 5 道"),
    "slide": ("拼图工坊", "puzzle", "60 步内拼好角色画像"),
}


def neighbors(index):
    row, col = divmod(index, 3)
    return [i for i in range(9) if abs(i // 3 - row) + abs(i % 3 - col) == 1]


def toggle(board, index):
    for i in (index, *neighbors(index)):
        board[i] = not board[i]


ADJACENT = tuple(neighbors(i) for i in range(9))
BOARD_LIMITS = {"lights": 12, "slide": 60}


def suggest_move(mode, board):
    """Return a cell on a shortest path. Only 3x3 boards are supported."""
    if mode == "lights":
        # Pressing a switch twice cancels it. On this grid every pattern has one solution.
        for mask in range(1, 512):
            trial = board.copy()
            for i in range(9):
                if mask & (1 << i):
                    toggle(trial, i)
            if all(trial):
                return (mask & -mask).bit_length() - 1
    elif mode == "slide":
        # Grow one layer at a time from each end. Carry the first move
        # on the player's side, and the move toward the goal on the other.
        start, goal = tuple(board), tuple(range(9))
        frontiers = [[start], [goal]]
        seen = [{start: None}, {goal: None}]
        side = 0
        while all(frontiers):
            layer = []
            for state in frontiers[side]:
                blank = state.index(8)
                for cell in ADJACENT[blank]:
                    tiles = list(state)
                    tiles[blank], tiles[cell] = tiles[cell], tiles[blank]
                    child = tuple(tiles)
                    if child in seen[side]:
                        continue
                    if side == 0:
                        seen[0][child] = cell if state == start else seen[0][state]
                    else:
                        seen[1][child] = blank
                    if child in seen[1 - side]:
                        return seen[0][child] if child != start else seen[1][child]
                    layer.append(child)
            frontiers[side] = layer
            side = 1 - side
    raise Unavailable("当前棋盘没有可用提示。")


def question():
    a, b = random.randint(4, 30), random.randint(2, 12)
    op = random.choice(("+", "−", "×"))
    if op == "−":
        a, b = max(a, b), min(a, b)
    if op == "×":
        a = random.randint(2, 12)
    answer = {"+": a + b, "−": a - b, "×": a * b}[op]
    pool = [n for n in range(max(0, answer - 8), answer + 9) if n != answer]
    choices = random.sample(pool, 3) + [answer]
    random.shuffle(choices)
    return {"prompt": f"{a} {op} {b}", "choices": choices, "answer": answer}


def new_game(mode, skill):
    game = {"mode": mode, "skill": skill, "result": "", "turns": 0}
    if mode == "train":
        deck = random.sample(list(SHOP), 6) * 2
        random.shuffle(deck)
        game.update(deck=deck, open=[], matched=[])
    elif mode == "lights":
        board = [True] * 9
        for i in random.sample(range(9), random.randint(4, 7)):
            toggle(board, i)
        game["board"] = board
    elif mode == "math":
        game.update(score=0, **question())
    elif mode == "slide":
        # Walk from the solved board so every scramble is solvable.
        board = list(range(9))
        blank, previous = 8, -1
        for _ in range(15):
            index = random.choice([i for i in neighbors(blank) if i != previous])
            board[index], board[blank] = board[blank], board[index]
            previous, blank = blank, index
        game["board"] = board
    return game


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

    # Defaults keep legacy saves and their already agreed wages valid.
    skills: dict = field(default_factory=dict)
    contract: dict = field(default_factory=dict)
    day: str = ""
    tasks: list = field(default_factory=list)
    wins: int = 0
    collected: bool = False
    game: dict = field(default_factory=dict)
    records: dict = field(default_factory=dict)

    @property
    def rank(self):
        return sum(self.love >= b.threshold for b in BONDS) - 1

    @property
    def bond(self):
        return BONDS[self.rank]

    def level(self, skill):
        return self.skills.get(skill, 0) // XP_PER_LEVEL

    def gain(self, skill, xp):
        before = self.skills.get(skill, 0)
        self.skills[skill] = min(XP_PER_LEVEL * MAX_LEVEL, before + xp)
        gained = self.skills[skill] - before
        if not gained:
            return f"{SKILLS[skill]}已满级"
        extra = ""
        if self.level(skill) > before // XP_PER_LEVEL:
            extra = f"，升至 {self.level(skill)} 级"
            for job in JOBS.values():
                if job.primary == skill and before // XP_PER_LEVEL < job.level <= self.level(skill):
                    extra += f"，解锁{job.name}"
        return f"{SKILLS[skill]}经验 +{gained}{extra}"

    def wage(self, job):
        return self.quote(job).pay

    def quote(self, job):
        bonus = 5 * self.level(job.primary) + 2 * self.level(job.secondary)
        bond = self.bond
        return Terms(
            percent(job.seconds, -bond.faster),
            percent(job.cost, -bond.saving),
            percent(job.coins, bonus + bond.pay),
            job.xp + bond.extra_xp,
            bonus,
            bond.pay,
        )

    def agreed(self):
        if self.contract:
            return Terms(**self.contract)
        # Jobs started in the previous version had no duration or energy bonus.
        job = JOBS[self.job]
        return Terms(job.seconds, job.cost, self.wages, job.xp, 0, 0)

    def new_day(self, now):
        today = local_day(now)
        if today > self.day:
            self.day = today
            self.tasks = []
            self.wins = 0
            self.collected = False

    def complete(self, task):
        if task not in self.tasks:
            self.tasks.append(task)

    @property
    def chest_ready(self):
        return not self.collected and all(t in self.tasks for t in DAILIES)

    def _finish(self, won):
        game = self.game
        game["result"] = "win" if won else "loss"
        if not won:
            return "本局未过关，再试一次吧。"
        mode = game.get("mode", "train")
        score = game["score"] if mode == "math" else game["turns"]
        best = self.records.get(mode)
        if not game.get("assisted") and (best is None or (score > best if mode == "math" else score < best)):
            self.records[mode] = score
            game["new_record"] = True
        self.complete("win")
        if self.wins >= DAILY_WINS:
            return "挑战成功！今日奖励已领完。"
        self.wins += 1
        self.coins += 10
        return f"挑战成功！金币 +10，{self.gain(game['skill'], XP_PER_LEVEL)}。"

    def _move(self, index):
        game = self.game
        if not game or game["result"]:
            raise Unavailable("请先开始新一局。")
        mode = game.get("mode", "train")
        if mode == "train":
            return self._flip(index)
        if index not in range(4 if mode == "math" else 9):
            raise Unavailable("请选择有效位置。")
        if mode == "math":
            answer = game["answer"]
            correct = game["choices"][index] == answer
            game["score"] += int(correct)
            game["turns"] += 1
            note = "答对了！" if correct else f"上一题答案是 {answer}。"
            if game["turns"] == 6:
                return note + self._finish(game["score"] >= 5)
            game.update(question())
            return note
        board = game["board"]
        if mode == "slide":
            blank = board.index(8)
            if index not in neighbors(blank):
                raise Unavailable("请选择空格旁边的拼图。")
            board[index], board[blank] = board[blank], board[index]
            game.setdefault("history", []).append(blank)
            won = board == list(range(9))
        else:
            toggle(board, index)
            game.setdefault("history", []).append(index)
            won = all(board)
        game.pop("hint", None)
        game["turns"] += 1
        return self._finish(won) if won or game["turns"] >= BOARD_LIMITS[mode] else ""

    def _assist(self, action):
        game = self.game
        mode = game.get("mode")
        if mode not in BOARD_LIMITS or game["result"]:
            raise Unavailable("需要先开始拼图或点亮星空。")
        board = game["board"]
        if action == "hint":
            game["hint"] = suggest_move(mode, board)
            note = "点击高亮格子即可前进一步。"
        else:
            if not game.get("history"):
                raise Unavailable("暂无可撤销的操作。")
            index = game["history"].pop()
            if mode == "slide":
                blank = board.index(8)
                board[blank], board[index] = board[index], board[blank]
            else:
                toggle(board, index)
            game.pop("hint", None)
            game["turns"] -= 1
            note = "已撤销一步。"
        game["assisted"] = True
        return note + "本局照常发奖，不计最佳成绩。"

    def _flip(self, index):
        game = self.game
        if not game or game["result"] or index not in range(len(game["deck"])) or index in game["matched"]:
            raise Unavailable("这张牌已翻开，换一张试试。")
        cards = game["open"]
        if len(cards) == 2:
            cards.clear()
        if index in cards:
            raise Unavailable("请翻另一张牌。")
        cards.append(index)
        if len(cards) == 1:
            return ""
        game["turns"] += 1
        pair = game["deck"][cards[0]] == game["deck"][cards[1]]
        if pair:
            game["matched"].extend(cards)
            cards.clear()
        if len(game["matched"]) == len(game["deck"]):
            return self._finish(True)
        if game["turns"] == MAX_TURNS:
            return self._finish(False)
        return ""

    def recover(self, now):
        # No recovery during work. Preserve partial minutes even across saves.
        minutes = max(0, now - self.updated) // 60
        self.energy = min(100, self.energy + minutes)
        self.updated += minutes * 60

    def stocked_for_max_level(self, key):
        skill = SHOP[key].skill
        return bool(skill) and self.level(skill) + self.inventory.get(key, 0) >= MAX_LEVEL

    def can_use(self, item):
        if item.skill:
            return self.level(item.skill) < MAX_LEVEL
        return self.love < 100 or (item.energy > 0 and self.energy < 100)

    def act(self, pet, action, key, now):
        self.new_day(now)
        if action in GAMES:
            if key not in SKILLS or (self.game and not self.game["result"]):
                raise Unavailable("请先完成当前挑战。")
            self.game = new_game(action, key)
            if self.wins >= DAILY_WINS:
                return "自由练习开始，今日胜场奖励已领完。"
            return f"{SKILLS[key]}训练 · {GAMES[action][2]}。"
        if action in ("hint", "undo"):
            return self._assist(action)
        if action == "quit":
            self.game = {}
            return "已退出本局，未消耗奖励次数。"
        if action == "flip":
            return self._move(key)
        if action == "chest":
            if not self.chest_ready:
                raise Unavailable("今日宝箱暂不可领。")
            self.collected = True
            self.coins += 35
            love = min(100 - self.love, 3)
            self.love += love
            return f"打开每日宝箱，金币 +35，好感 +{love}。"
        if action == "start":
            if self.job:
                raise Unavailable("已有工作，结束并领薪后再接单吧。")
            job = JOBS[key]
            if self.level(job.primary) < job.level:
                raise Unavailable(f"{SKILLS[job.primary]}达到 {job.level} 级后解锁。")
            terms = self.quote(job)
            if self.energy < terms.cost:
                raise Unavailable("体力不足，吃点东西或休息一会儿吧。")
            self.energy -= terms.cost
            self.contract = asdict(terms)
            self.job = key
            self.updated = self.due = now + terms.seconds
            self.wages = terms.pay
            return f"接下了「{job.name}」，完成后可领 {self.wages} 金币。"
        if action == "claim":
            if not self.job or key != self.job or now < self.due:
                raise Unavailable("这份工作暂无可领取的薪酬。")
            reward = self.wages
            self.coins += reward
            growth = self.gain(JOBS[key].primary, self.agreed().xp)
            self.complete("claim")
            self.contract = {}
            self.wages = self.due = 0
            self.job = ""
            return f"工作完成！金币 +{reward}，{growth}。"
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
            if self.stocked_for_max_level(key):
                raise Unavailable("这项属性已满级，或已有足够的训练道具。")
            if self.coins < item.price:
                raise Unavailable("金币不足，可以先去打工。")
            self.coins -= item.price
            self.inventory[key] = qty + 1
            return f"{item.name} × 1 已放入背包，花费 {item.price} 金币。"
        if action != "use" or not qty or not self.can_use(item):
            raise Unavailable("背包里没有这件物品，或属性已经满了。")
        self.inventory[key] -= 1
        if item.skill:
            return f"使用{item.name}，{self.gain(item.skill, XP_PER_LEVEL)}。"
        self.complete("use")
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
        p.new_day(now)
        p.recover(now)
        return p

    def read(self):
        now = int(self.clock())
        with closing(self._connect()) as db:
            return {pet: self._load(db, pet, now) for pet in NAMES}

    def perform(self, pet, action, key=""):
        return self.perform_with_profile(pet, action, key)[0]

    def perform_with_profile(self, pet, action, key="", expected_game=None):
        # Read and mutate under the same lock, including across multiple app windows.
        if pet not in NAMES:
            raise ValueError(pet)
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            now = int(self.clock())
            profile = self._load(db, pet, now)
            if expected_game is not None and expected_game != profile.game:
                raise Unavailable("游戏进度已在其他窗口更新，请按新画面操作。")
            old_rank = profile.rank
            result = profile.act(pet, action, key, now)
            db.execute("INSERT OR REPLACE INTO profiles VALUES (?,?)", (pet, json.dumps(asdict(profile))))
            if old_rank < profile.rank:
                result += f" 达到「{profile.bond.name}」，新工作薪酬 +{profile.bond.pay}%。"
            return result, profile
