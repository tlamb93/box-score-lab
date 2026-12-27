"""Playoff races: how much each game moves its two teams' playoff chances.

The rest of the regular season is played out many times from any point, with
win chances from the score model (pipeline/predict.py) as it stood then. A
team's rating is also shaken a little in every run, more so early on, because
the model isn't sure of it yet.

To see what one game is worth, its result is flipped in every run while all
the other results stay the same, and the standings are worked out again. The
gap between a team's chances with a win and with a loss is what is at stake.

Each sport has its own rules (`outcomes`): who gets in, and the next prizes
(a division title, a bye, avoiding the play-in).
"""
import copy
import math

import numpy as np

from common import NBA_CONF, NHL_DIVS

NFL_DIVS = {
    "AFC East": ["BUF", "MIA", "NE", "NYJ"], "AFC North": ["BAL", "CIN", "CLE", "PIT"],
    "AFC South": ["HOU", "IND", "JAX", "TEN"], "AFC West": ["DEN", "KC", "LAC", "LV"],
    "NFC East": ["DAL", "NYG", "PHI", "WAS"], "NFC North": ["CHI", "DET", "GB", "MIN"],
    "NFC South": ["ATL", "CAR", "NO", "TB"], "NFC West": ["ARI", "LA", "SEA", "SF"],
}


def _phi(x):
    x = np.asarray(x, dtype=float)
    # Abramowitz & Stegun 7.1.26: vectorised, good to 1e-7
    z = np.abs(x) / math.sqrt(2)
    t = 1 / (1 + 0.3275911 * z)
    p = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * np.exp(-z * z)
    return np.where(x >= 0, (1 + p) / 2, (1 - p) / 2)


class Race:
    """One regular season. games: dicts with id, period, home, away, neutral,
    and hs / as_ / ot once final."""
    SIMS = 1500
    GUIDE_SIMS = None  # runs for the cheering guide (pipeline/rooting.py); None for a sport without one
    SHAKE, SETTLE = 4.0, 10  # rating doubt in points of margin before any game, and the games that halve its variance
    PRIZES = {}  # outcome -> how much it counts next to making the playoffs

    def __init__(self, games, teams, sd, seed=7):
        self.teams = list(teams)
        self.ix = {t: i for i, t in enumerate(self.teams)}
        self.G = [g for g in games if g["home"] in self.ix and g["away"] in self.ix]
        self.col = {g["id"]: k for k, g in enumerate(self.G)}
        self.h = np.array([self.ix[g["home"]] for g in self.G])
        self.a = np.array([self.ix[g["away"]] for g in self.G])
        self.period = np.array([g["period"] for g in self.G])
        self.final = np.array([g.get("hs") is not None for g in self.G])
        self.margin = np.array([g["hs"] - g["as_"] if g.get("hs") is not None else 0.0 for g in self.G], dtype=float)
        self.ot = np.array([bool(g.get("ot")) for g in self.G])
        self.neutral = np.array([bool(g.get("neutral")) for g in self.G])
        self.sd = sd
        rng = np.random.default_rng(seed)
        n = len(self.teams)
        self.u = rng.random((self.SIMS, len(self.G)))          # each game's luck, the same from every starting point
        self.z = rng.standard_normal((self.SIMS, n))           # each team's rating doubt
        self.tie = rng.random((self.SIMS, n)) * 1e-3           # last-resort tiebreaks
        self.extra = rng.random((self.SIMS, 64))               # luck for what follows the schedule (play-in, title games)
        self.at_home, self.on_road = (np.eye(n, dtype=np.float32)[x] for x in (self.h, self.a))  # games x teams
        self.setup()

    def setup(self):
        pass

    def start(self, model, period):
        """Results before `period` are known; the rest are played out."""
        self.known = self.final & (self.period < period)
        self.now = period
        off, dfn = (np.array([model.rate(t)[i] for t in self.teams]) for i in (0, 1))
        self.net = off - dfn
        self.home_edge = model.home
        gp = np.bincount(self.h[self.known], minlength=len(self.teams)) + np.bincount(self.a[self.known], minlength=len(self.teams))
        self.rating = self.net + self.z * (self.SHAKE * np.sqrt(1 / (1 + gp / self.SETTLE)))
        H = np.empty(self.u.shape, np.float32)
        H[:, self.known] = 0.5 + 0.5 * np.sign(self.margin[self.known])
        ahead = np.flatnonzero(~self.known)
        exp = self.rating[:, self.h[ahead]] - self.rating[:, self.a[ahead]] + np.where(self.neutral[ahead], 0, model.home)
        H[:, ahead] = self.u[:, ahead] < _phi(exp / self.sd)
        self.H = H
        self.base = self.outcomes(H)
        return self

    def odds(self):
        """{outcome: chance per team} from here."""
        return {k: v.mean(0) for k, v in self.base.items()}

    def swing(self, gid):
        """{outcome: (chance per team now, if the home team wins, if the road team wins)}
        for one game: every team's chances, not just the two playing."""
        c = self.col[gid]
        H = self.H.copy()
        H[:, c] = 1 - H[:, c]
        flip = self.outcomes(H)
        won = (self.H[:, c] > 0.5)[:, None]
        return {k: (b.mean(0), np.where(won, b, flip[k]).mean(0), np.where(won, flip[k], b).mean(0)) for k, b in self.base.items()}

    def game(self, gid, swing=None):
        """{outcome: {team: (chance now, with a win, with a loss)}} for one game."""
        g = self.G[self.col[gid]]
        h, a = self.ix[g["home"]], self.ix[g["away"]]
        return {k: {g["home"]: (float(now[h]), float(home[h]), float(road[h])), g["away"]: (float(now[a]), float(road[a]), float(home[a]))}
                for k, (now, home, road) in (swing or self.swing(gid)).items()}

    def given(self, results, team, outcome):
        """A team's chance of an outcome if these games ({id: home team wins}) go this way."""
        H = self.H.copy()
        for gid, home in results.items():
            H[:, self.col[gid]] = float(home)
        return float(self.outcomes(H)[outcome][:, self.ix[team]].mean())

    def finer(self):
        """The same season with enough runs to see games that barely matter to a team."""
        r = copy.copy(self)
        r.SIMS = self.GUIDE_SIMS
        Race.__init__(r, self.G, self.teams, self.sd)
        return r

    def wins(self, H):
        """Wins per run and team (ties count half)."""
        return self.tally(H, 1 - H)

    def tally(self, home, away):
        """Sums per run and team of a number for each game's home and away side."""
        return home.astype(np.float32) @ self.at_home + away.astype(np.float32) @ self.on_road


class NBARace(Race):
    GUIDE_SIMS = 8000
    SHAKE, SETTLE = 4.0, 20
    PRIZES = {"top6": 0.4, "seed1": 0.25}

    def setup(self):
        self.confs = [np.array([self.ix[t] for t in ts]) for ts in NBA_CONF.values()]

    def outcomes(self, H):
        W = self.wins(H)
        diff = np.bincount(self.h[self.known], self.margin[self.known], len(self.teams)) - np.bincount(self.a[self.known], self.margin[self.known], len(self.teams))
        key = W + diff * 1e-5 + self.tie * 1e-2
        S, n = W.shape
        out = {k: np.zeros((S, n), bool) for k in ("in", "top6", "seed1")}
        r = np.arange(S)
        for c, conf in enumerate(self.confs):
            order = conf[np.argsort(-key[:, conf], axis=1)]
            out["seed1"][r, order[:, 0]] = True
            for j in range(6):
                out["top6"][r, order[:, j]] = True
                out["in"][r, order[:, j]] = True

            def win(x, y, slot):  # x at home
                p = _phi((self.rating[r, x] - self.rating[r, y] + self.home_edge) / self.sd)
                return np.where(self.extra[:, 3 * c + slot] < p, x, y)
            s7 = win(order[:, 6], order[:, 7], 0)
            loser = np.where(s7 == order[:, 6], order[:, 7], order[:, 6])
            s8 = win(loser, win(order[:, 8], order[:, 9], 1), 2)
            out["in"][r, s7] = True
            out["in"][r, s8] = True
        return out


class NHLRace(Race):
    GUIDE_SIMS = 6000
    SHAKE, SETTLE = 0.45, 20
    PRIZES = {"div": 0.3}
    OT = 0.23  # share of games that go past regulation

    def setup(self):
        self.divs = {d: (c, np.array([self.ix[t] for t in ts])) for d, (c, ts) in NHL_DIVS.items()}
        self.late = np.random.default_rng(11).random(self.u.shape) < self.OT

    def outcomes(self, H):
        late = np.where(self.known, self.ot, self.late).astype(np.float32)
        W = self.wins(H)
        n = len(self.teams)
        otl = self.tally(late * (1 - H), late * H)
        rw = self.tally((1 - late) * H, (1 - late) * (1 - H))
        key = 2 * W + otl + rw * 1e-3 + W * 1e-5 + self.tie * 1e-4
        S = len(H)
        r = np.arange(S)
        out = {"in": np.zeros((S, n), bool), "div": np.zeros((S, n), bool)}
        rest = {"East": [], "West": []}
        for conf, ts in self.divs.values():
            order = ts[np.argsort(-key[:, ts], axis=1)]
            out["div"][r, order[:, 0]] = True
            for j in range(3):
                out["in"][r, order[:, j]] = True
            rest[conf].append(order[:, 3:])
        for conf, parts in rest.items():
            c = np.concatenate(parts, axis=1)
            o = np.argsort(-np.take_along_axis(key, c, 1), axis=1)[:, :2]
            for j in range(2):
                out["in"][r, c[r, o[:, j]]] = True
        return out


class NFLRace(Race):
    """Seven per conference, by the league's tiebreakers: head-to-head, division,
    common games, conference, strength of victory, strength of schedule. (The
    points-based ones after those are left to chance.)"""
    GUIDE_SIMS = 4000
    SHAKE, SETTLE = 5.0, 6
    PRIZES = {"div": 0.4, "bye": 0.4}

    def setup(self):
        n = len(self.teams)
        self.divs = np.array([[self.ix[t] for t in ts] for ts in NFL_DIVS.values()])
        div = np.empty(n, int)
        for d, ts in enumerate(self.divs):
            div[ts] = d
        self.same_div = div[:, None] == div[None]
        self.same_conf = (div[:, None] // 4) == (div[None] // 4)
        self.P = np.zeros((n, n), np.float32)
        np.add.at(self.P, (self.h, self.a), 1)
        np.add.at(self.P, (self.a, self.h), 1)

    def outcomes(self, H):
        S, n = len(H), len(self.teams)
        W = np.zeros((S, n, n), np.float32)
        for g in range(len(self.G)):
            W[:, self.h[g], self.a[g]] += H[:, g]
            W[:, self.a[g], self.h[g]] += 1 - H[:, g]
        P = self.P
        gp = np.maximum(P.sum(1), 1)
        wins = W.sum(2)
        self.W, self.pct = W, wins / gp
        self.div_pct = (W * self.same_div).sum(2) / np.maximum((P * self.same_div).sum(1), 1)
        self.conf_pct = (W * self.same_conf).sum(2) / np.maximum((P * self.same_conf).sum(1), 1)
        self.sov = np.einsum("sij,sj->si", W, self.pct) / np.maximum(wins, 0.5)
        self.sos = self.pct @ P.T / gp
        r = np.arange(S)
        order = np.empty((S, 8, 4), int)
        for d, ts in enumerate(self.divs):
            c = np.broadcast_to(ts, (S, 4))
            alive = np.ones((S, 4), bool)
            for j in range(4):
                p = self._pick(c, alive, True)
                order[:, d, j] = c[r, p]
                alive[r, p] = False
        out = {k: np.zeros((S, n), bool) for k in ("in", "div", "bye")}
        for d in range(8):
            out["div"][r, order[:, d, 0]] = True
            out["in"][r, order[:, d, 0]] = True
        for conf in (0, 4):
            top = order[:, conf:conf + 4, 0]
            out["bye"][r, top[r, self._pick(top, np.ones((S, 4), bool), False)]] = True
            nxt = np.ones((S, 4), int)  # each division's best team still waiting
            for _slot in range(3):
                c = np.stack([order[r, conf + d, np.minimum(nxt[:, d], 3)] for d in range(4)], axis=1)
                p = self._pick(c, nxt < 4, False)
                out["in"][r, c[r, p]] = True
                nxt[r, p] += 1
        return out

    def _pick(self, c, alive, division):
        """The column of the best team among each run's candidates c (runs x k)."""
        pct = np.where(alive, np.take_along_axis(self.pct, c, 1), -1)
        mask = pct >= pct.max(1, keepdims=True) - 1e-6
        for _ in range(c.shape[1] - 1):  # after a tie shrinks, the steps start over
            rows = np.flatnonzero(mask.sum(1) > 1)
            if not len(rows):
                break
            open_ = np.ones(len(rows), bool)
            for step in (("h2h", "div", "common", "conf", "sov", "sos", "luck") if division else ("sweep", "conf", "common4", "sov", "sos", "luck")):
                q = rows[open_]
                if not len(q):
                    break
                m = mask[q]
                v = np.where(m, self._step(step, q, c[q], m), -9)
                new = v >= v.max(1, keepdims=True) - 1e-6
                changed = new.sum(1) < m.sum(1)
                mask[q] = new
                open_[np.flatnonzero(open_)[changed]] = False
        return mask.argmax(1)

    def _step(self, step, q, c, m):
        flat = {"div": self.div_pct, "conf": self.conf_pct, "sov": self.sov, "sos": self.sos, "luck": self.tie * 1e3}
        if step in flat:
            return np.take_along_axis(flat[step][q], c, 1)
        if step in ("h2h", "sweep"):
            w = self.W[q[:, None, None], c[:, :, None], c[:, None, :]] * m[:, None, :]
            p = self.P[c[:, :, None], c[:, None, :]] * m[:, None, :]
            v = np.where(p.sum(2) > 0, w.sum(2) / np.maximum(p.sum(2), 1), 0.5)
            if step == "h2h":
                return v
            others = m.sum(1)[:, None] - 1
            met = (p > 0).sum(2) == others  # a sweep needs a game against every other tied team
            return np.where((others == 1) & met, v, np.where(met & (v >= 1), 1.0, np.where(met & (v <= 0), 0.0, 0.5)))
        # record against opponents every tied team has played
        opp = self.P[c] > 0
        common = np.where(m[:, :, None], opp, True).all(1)
        p = (self.P[c] * common[:, None, :]).sum(2)
        w = (self.W[q[:, None], c] * common[:, None, :]).sum(2)
        v = w / np.maximum(p, 1)
        if step == "common4":
            v = np.where(np.where(m, p, 99).min(1, keepdims=True) >= 4, v, 0.5)
        return v


class CFBRace(Race):
    """The 12-team playoff. The committee is modelled as strength of record:
    each win or loss against what a typical top-12 team would do in that game,
    plus a little for how good the team looks. Title games not yet set are
    played by the conference's top two."""
    SHAKE, SETTLE = 7.0, 5
    PRIZES = {"bye": 0.4}
    POWER = ("SEC", "Big Ten", "Big 12", "ACC")
    LOOKS = 0.07  # wins of credit per point of rating

    def __init__(self, games, teams, sd, conf, season, title_period):
        self.conf, self.season, self.title_period = conf, season, title_period
        super().__init__(games, teams, sd)

    def setup(self):
        c = np.array([self.conf.get(t) or "" for t in self.teams])
        self.conf_ix = {k: np.flatnonzero(c == k) for k in sorted(set(c)) if k and "Independent" not in k and (c == k).sum() >= 6}
        in_conf = np.array([c[h] == c[a] and c[h] in self.conf_ix for h, a in zip(self.h, self.a)], bool)
        # the conference title games: league games in the last weekend of the season
        self.title = in_conf & (self.period == self.title_period)
        self.league = in_conf & ~self.title

    def outcomes(self, H):
        S, n = len(H), len(self.teams)
        r = np.arange(S)
        # how a team worth a spot in the field would do against each schedule
        real = self.net.copy()
        bar = np.sort(real)[::-1][7:16].mean()
        edge = np.where(self.neutral, 0, self.home_edge)
        qh = _phi((bar - real[self.a] + edge) / self.sd)
        qa = _phi((bar - real[self.h] - edge) / self.sd)
        reg = ~self.title
        # a title game that isn't set yet is made up below; one that is set counts as played
        live = self.title & (self.now >= self.title_period)
        use = (reg | live).astype(np.float32)
        lose_cost = np.where(self.title, 0.35, 1.0)  # the committee is easy on a title game loss
        res = self.tally((H - qh) * np.where(H < 0.5, lose_cost, 1) * use, (1 - H - qa) * np.where(H > 0.5, lose_cost, 1) * use)
        score = res + self.LOOKS * (0.5 * self.net + 0.5 * self.rating) + self.tie
        lw = self.tally(H * self.league, (1 - H) * self.league)
        lg = np.maximum(self.tally(self.league, self.league), 1)
        champs = {}
        for j, (name, ts) in enumerate(self.conf_ix.items()):
            t = np.flatnonzero(live & np.isin(self.h, ts))
            if len(t):
                champs[name] = np.where(H[:, t[0]] > 0.5, self.h[t[0]], self.a[t[0]])
                continue
            key = (lw / lg)[:, ts] + score[:, ts] * 1e-3
            top = ts[np.argsort(-key, axis=1)[:, :2]]
            x, y = top[:, 0], top[:, 1]
            p = _phi((self.rating[r, x] - self.rating[r, y]) / self.sd)
            won = self.extra[:, j] < p
            w, l = np.where(won, x, y), np.where(won, y, x)
            score[r, w] += 0.5
            score[r, l] -= 0.15
            champs[name] = w
        out = {"in": np.zeros((S, n), bool), "bye": np.zeros((S, n), bool)}
        names = list(champs)
        C = np.stack([champs[k] for k in names], axis=1)
        cs = np.take_along_axis(score, C, 1)
        if self.season >= 2026:  # four power champions are in, plus the best of the rest
            cs = cs + np.array([100.0 if k in self.POWER else 0.0 for k in names])
        auto = np.take_along_axis(C, np.argsort(-cs, axis=1)[:, :5], 1)
        for j in range(auto.shape[1]):
            out["in"][r, auto[:, j]] = True
        order = np.argsort(-score, axis=1)
        for j in range(4):
            out["bye"][r, order[:, j]] = True
        spots = 12 - out["in"].sum(1)
        for j in range(20):
            t = order[:, j]
            add = (spots > 0) & ~out["in"][r, t]
            out["in"][r[add], t[add]] = True
            spots -= add
        out["bye"] &= out["in"]
        self.score = score
        return out
