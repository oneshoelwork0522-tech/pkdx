"""1 対 1 の対面シミュレーター。

ダメージは全て pkdx damage（teamsim.pkdx.dmg）。扱う要素:
先制技の優先度 / 反動 / 吸収 / いのちのたま / ゴツゴツメット / さめはだ / オボン / たべのこし /
すなあらし / きあいのタスキ / ばけのかわ（初撃無効＋1/8）/ マルチスケイル / じきゅうりょく /
いかく / 積み技 / 回復技 / こだわりロック / ふうせん（割れるまで地面無効）/
へんげんじざい・リベロ（攻撃後のタイプ変化）/ ふいうちの失敗。

扱わないもの: 変化技の効果（あくび・ステロ・アンコール等）、交代、命中、急所、怯み、状態異常付与。

行動選択（AI）: 確 1 を取れる先制技 > 確 1 技 > 積み（条件付き）> 回復（条件付き）> 最大打点。
ばけのかわが残っている相手には反動・能力低下のない技（先制技優先）で剥がす。
"""
from __future__ import annotations

from . import pkdx

PRIO = {'アクアジェット': 1, 'かげうち': 1, 'ふいうち': 1, 'しんくうは': 1, 'こおりのつぶて': 1,
        'バレットパンチ': 1, 'マッハパンチ': 1, 'でんこうせっか': 1, 'グラススライダー': 1,
        'しんそく': 2, 'であいがしら': 2}
RECOIL = {'フレアドライブ': 1 / 3, 'ウェーブタックル': 1 / 3, 'すてみタックル': 1 / 3, 'ブレイブバード': 1 / 3,
          'ウッドハンマー': 1 / 3, 'ボルテッカー': 1 / 3, 'はめつのひかり': 1 / 2, 'もろはのずつき': 1 / 2}
HALFHP_RECOIL = {'てっていこうせん'}
DRAIN = {'きゅうけつ': 0.5, 'ギガドレイン': 0.5, 'ドレインパンチ': 0.5, 'ドレインキッス': 0.75}
SELFDROP = {'りゅうせいぐん': ('spa', -2), 'リーフストーム': ('spa', -2), 'オーバーヒート': ('spa', -2),
            'インファイト': ('def', -1), 'ばかぢから': ('atk', -1)}
HEAL = {'はねやすめ': 50, 'なまける': 50, 'じこさいせい': 50}
SETUP = {'つるぎのまい': {'atk': 2}, 'りゅうのまい': {'atk': 1, 'spe': 1}, 'わるだくみ': {'spa': 2},
         'めいそう': {'spa': 1, 'spd': 1}, 'てっぺき': {'def': 2}, 'ビルドアップ': {'atk': 1, 'def': 1},
         'こうそくいどう': {'spe': 2}}
PHAZE = {'ドラゴンテール', 'ふきとばし', 'ほえる', 'ともえなげ'}
PROTEAN = ('へんげんじざい', 'リベロ')
CHOICE = ('こだわりスカーフ', 'こだわりハチマキ', 'こだわりメガネ')


def _rk(x: int) -> int:
    return max(-6, min(6, x))


def _weather(a: dict, b: dict) -> str:
    return a.get('weather') or b.get('weather') or ''


class Side:
    def __init__(self, s: dict, hp: float, chip: bool = False):
        self.s = s
        self.hp = hp
        self.disg = bool(s.get('disguise')) and (hp >= 100 or chip)
        self.sash = bool(s.get('sash')) and hp >= 100
        self.sitrus = s.get('item') == 'オボンのみ'
        self.balloon = s.get('item') == 'ふうせん'
        self.ms = s.get('ability') == 'マルチスケイル' and hp >= 100
        self.r = {'atk': 0, 'spa': 0, 'def': 0, 'spd': 0, 'spe': 0}
        self.setups = 0
        self.lock = None
        self.ptype = ''

    def spe(self) -> float:
        r = self.r['spe']
        return pkdx.speed(self.s) * ((2 + r) / 2 if r >= 0 else 2 / (2 - r))


def _options(a: Side, d: Side, t: int, moves: list[str], roll: str):
    out = []
    for mv in ([a.lock] if a.lock else moves):
        if mv == 'であいがしら' and t > 1:
            continue
        mi = pkdx.move(mv)
        if mi['cat'] == '変化':
            continue
        if mi['cat'] == '物理':
            ar = a.r['def'] if mv == 'ボディプレス' else a.r['atk']
            dr = d.r['def']
        else:
            ar, dr = a.r['spa'], d.r['spd']
        lo, hi = pkdx.dmg(a.s, d.s, mv, weather=_weather(a.s, d.s), atk_rank=ar, def_rank=dr,
                          multiscale=d.ms, att_ptype=a.ptype, def_ptype=d.ptype, balloon=d.balloon)
        out.append((mv, lo if roll == 'min' else hi, PRIO.get(mv, 0)))
    return out


def _kills(dmg: float, d: Side) -> bool:
    if d.disg or (d.sash and d.hp >= 100):
        return False
    return dmg >= d.hp


def _choose(a: Side, d: Side, t: int, moves, roll, oroll, omoves, faster: bool):
    opts = _options(a, d, t, moves, roll)
    if not opts:
        return ('none', 0, 0)
    if d.disg:
        safe = [o for o in opts if o[0] not in RECOIL and o[0] not in HALFHP_RECOIL
                and o[0] not in SELFDROP and o[0] != 'であいがしら']
        if safe:
            pr = [o for o in safe if o[2] > 0]
            return max(pr or safe, key=lambda o: (o[2], -o[1]))
    pk = [o for o in opts if o[2] > 0 and _kills(o[1], d)]
    if pk:
        return max(pk, key=lambda o: (o[2], o[1]))
    k = [o for o in opts if _kills(o[1], d)]
    if k:
        return max(k, key=lambda o: (o[2], o[1]))
    oo = _options(d, a, t, omoves, oroll)
    ob = max([o[1] for o in oo] or [0])
    for sm in a.s.get('setup', []):
        eff = SETUP[sm]
        if a.setups >= 2 or all(a.r[k2] >= 4 for k2 in eff):
            continue
        if sm == 'てっぺき':
            best = max(oo, key=lambda o: o[1]) if oo else None
            if not best or pkdx.move(best[0])['cat'] != '物理':
                continue
        need = ob * (1 if faster else 2)
        if (a.disg and a.hp - ob > 0) or a.hp - need > 0 or (a.disg and not faster):
            return ('SETUP:' + sm, 0, 0)
    for hm in a.s.get('recover', []):
        if a.hp <= 55 and ob < HEAL[hm]:
            return ('HEAL:' + hm, 0, 0)
    pool = [o for o in opts if not (o[0] in HALFHP_RECOIL and a.hp - 50 - ob <= 0)] or opts
    return max(pool, key=lambda o: (o[1], o[2]))


def battle(X: dict, Y: dict, roll_x: str, roll_y: str, xhp: float = 100.0, yhp: float = 100.0,
           turns: int = 10, use_minor: bool = True, trace: bool = False, chip: bool = False):
    """勝者 'X' / 'Y' / 'draw' / 'tie'（同速）と決着ターンを返す。"""
    st = {'X': Side(X, xhp, chip), 'Y': Side(Y, yhp)}
    mvs = {k: s['moves'] + (s.get('minor', []) if use_minor else []) for k, s in (('X', X), ('Y', Y))}
    roll = {'X': roll_x, 'Y': roll_y}
    for a, b in (('X', 'Y'), ('Y', 'X')):
        if st[a].s.get('intimidate'):
            st[b].r['atk'] -= 1
    log = []
    for t in range(1, turns + 1):
        sx, sy = st['X'].spe(), st['Y'].spe()
        acts = {'X': _choose(st['X'], st['Y'], t, mvs['X'], roll['X'], roll['Y'], mvs['Y'], sx > sy),
                'Y': _choose(st['Y'], st['X'], t, mvs['Y'], roll['Y'], roll['X'], mvs['X'], sy > sx)}
        px, py = acts['X'][2], acts['Y'][2]
        if px != py:
            order = ['X', 'Y'] if px > py else ['Y', 'X']
        elif sx != sy:
            order = ['X', 'Y'] if sx > sy else ['Y', 'X']
        else:
            return 'tie', t
        for a in order:
            b = 'Y' if a == 'X' else 'X'
            A, D = st[a], st[b]
            if A.hp <= 0 or D.hp <= 0:
                continue
            mv = acts[a][0]
            if mv.startswith('SETUP:'):
                for k2, v in SETUP[mv[6:]].items():
                    A.r[k2] = _rk(A.r[k2] + v)
                A.setups += 1
                log.append(f'T{t} {A.s["key"]} {mv[6:]}')
                continue
            if mv.startswith('HEAL:'):
                A.hp = min(100, A.hp + HEAL[mv[5:]])
                log.append(f'T{t} {A.s["key"]} {mv[5:]}')
                continue
            if mv == 'none':
                continue
            if mv == 'ふいうち' and acts[b][0].startswith(('SETUP', 'HEAL')):
                log.append(f'T{t} {A.s["key"]} ふいうち失敗')
                continue
            if A.s.get('item') in CHOICE and not A.lock:
                A.lock = mv
            new_ptype = pkdx.move(mv)['type'] if (A.s.get('ability') in PROTEAN and not A.ptype) else ''
            d = _options(A, D, t, [mv], roll[a])[0][1]
            if D.disg:
                D.disg = False
                D.hp -= 12.5
                dealt = 0.0
            else:
                dealt = min(d, D.hp)
                if D.sash and D.hp >= 100 and d >= 100:
                    dealt = D.hp - 0.5
                D.hp -= dealt
            D.sash = False
            D.ms = False
            if d > 0:
                D.balloon = False
            if dealt > 0 and D.s.get('ability') == 'じきゅうりょく' and pkdx.move(mv)['cat'] == '物理':
                D.r['def'] = _rk(D.r['def'] + 1)
            hp_a = pkdx.stats(A.s['name'], A.s['sp'], A.s['nature'])['hp']
            hp_d = pkdx.stats(D.s['name'], D.s['sp'], D.s['nature'])['hp']
            real = dealt * hp_d / hp_a
            if mv in RECOIL:
                A.hp -= real * RECOIL[mv]
            if mv in HALFHP_RECOIL:
                A.hp -= 50
            if mv in DRAIN:
                A.hp = min(100, A.hp + real * DRAIN[mv])
            if A.s.get('item') == 'いのちのたま' and dealt > 0:
                A.hp -= 10
            if pkdx.move(mv)['contact']:
                if D.s.get('item') == 'ゴツゴツメット':
                    A.hp -= 100 / 6
                if D.s.get('ability') == 'さめはだ':
                    A.hp -= 12.5
            if mv in SELFDROP:
                k2, v = SELFDROP[mv]
                A.r[k2] = _rk(A.r[k2] + v)
                if mv == 'インファイト':
                    A.r['spd'] = _rk(A.r['spd'] - 1)
            if new_ptype:
                A.ptype = new_ptype
            log.append(f'T{t} {A.s["key"]} {mv} {d:.1f}% -> {D.s["key"]} {D.hp:.1f}')
        w = _weather(X, Y)
        for k2 in ('X', 'Y'):
            s = st[k2]
            if s.hp <= 0:
                continue
            if w == 'すなあらし' and not set(s.s.get('types', ())) & {'いわ', 'じめん', 'はがね'}:
                s.hp -= 6.25
            if s.hp <= 0:
                continue
            if s.sitrus and s.hp <= 50:
                s.hp += 25
                s.sitrus = False
            if s.s.get('item') == 'たべのこし':
                s.hp = min(100, s.hp + 6.25)
        if trace:
            print('\n'.join(log))
            log = []
        dx, dy = st['X'].hp <= 0, st['Y'].hp <= 0
        if dx and dy:
            return 'draw', t
        if dy:
            return 'X', t
        if dx:
            return 'Y', t
    return 'draw', turns


def verdict(X: dict, Y: dict, xhp: float = 100, use_minor: bool = True, margin: float = 0.0) -> str:
    """◎=相手有利乱数でも勝ち / ×=自分有利乱数でも負け / △=乱数・択 / 同=同速。

    margin>0 なら自分側を (100-margin)% から始める（ステロ等の削り。既定は使わない）。
    決着に 3 ターン以上かかる勝ちは、相手が強制交代技（ドラゴンテール等）を持つなら ×
    （低採用技として持つ場合は △）。
    """
    start = min(xhp, 100 - margin) if margin else xhp
    good, turns = battle(X, Y, 'min', 'max', start, use_minor=use_minor, chip=(xhp >= 100))
    if good == 'X':
        if turns >= 3 and any(m in PHAZE for m in Y['moves']):
            return '×'
        if turns >= 3 and use_minor and any(m in PHAZE for m in Y.get('minor', [])):
            return '△'
        return '◎'
    bad, _ = battle(X, Y, 'max', 'min', xhp, use_minor=use_minor)
    if bad == 'Y':
        return '×'
    if 'tie' in (good, bad):
        return '同'
    return '△'


def switch_in(X: dict, Y: dict) -> tuple[str, float]:
    """受け出し判定: Y の最大打点（低採用技込み・最高乱数）を 1 回受けてから対面。"""
    hit = 0.0
    for m in Y['moves'] + Y.get('minor', []):
        if X.get('item') == 'ふうせん' and pkdx.move(m)['type'] == 'じめん':
            continue
        hit = max(hit, pkdx.dmg(Y, X, m, weather=_weather(X, Y), multiscale=True)[1])
    if hit >= 100:
        return '×', hit
    return verdict(X, Y, xhp=100 - hit), hit
