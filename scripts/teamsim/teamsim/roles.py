"""ポケモン単位（見せ合いベース）の役割判定と、チーム評価・シナジー計算。

判定ルール（.claude/skills/team-builder/references/role_evaluation.md）:
- ◎: 想定する全型に、相手有利乱数でも勝てる（対面 or 受け出し）
- △: 主流技だけなら全型に勝てるが、低採用技で崩れる
- ×: それ以外
"""
from __future__ import annotations

import itertools

from . import sim


def variant_results(member: dict, threats: list[dict], margin: float = 0.0) -> dict:
    out = {}
    for t in threats:
        v_all = sim.verdict(member, t, use_minor=True, margin=margin)
        v_main = v_all if v_all == '◎' else sim.verdict(member, t, use_minor=False, margin=margin)
        u, hit = sim.switch_in(member, t)
        out[t['key']] = {'face': v_all, 'face_main': v_main, 'switch': u, 'max_hit': round(hit, 1)}
    return out


def species_role(results: dict, threats: list[dict], species: str) -> str:
    keys = [t['key'] for t in threats if t['species'] == species]
    rs = [results[k] for k in keys]
    if all(r['face'] == '◎' for r in rs) or all(r['switch'] == '◎' for r in rs):
        return '◎'
    if all(r['face_main'] == '◎' for r in rs):
        return '△'
    return '×'


def species_list(threats: list[dict]) -> list[str]:
    seen = []
    for t in threats:
        if t['species'] not in seen:
            seen.append(t['species'])
    return seen


def weights(threats: list[dict]) -> dict:
    """species ごとの使用率順位 rank（threats の各型に記載）から重みを作る。"""
    w = {}
    for t in threats:
        r = t.get('rank', 30)
        w[t['species']] = max(0.05, (31 - r) / 30)
    return w


def roles_of(results: dict, threats: list[dict], extra: set | None = None) -> set:
    rs = {s for s in species_list(threats) if species_role(results, threats, s) == '◎'}
    return rs | (extra or set())


def cover(hi: set, hj: set, sp: list[str], w: dict) -> float:
    holes = [s for s in sp if s not in hi]
    if not holes:
        return 1.0
    return sum(w[s] for s in holes if s in hj) / sum(w[s] for s in holes)


def synergy_matrix(team_roles: list[set], sp: list[str], w: dict, no_coselect: set[frozenset]) -> list[list[float]]:
    n = len(team_roles)
    m = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(n):
            if i != j and frozenset((i, j)) not in no_coselect:
                m[i][j] = (cover(team_roles[i], team_roles[j], sp, w) + cover(team_roles[j], team_roles[i], sp, w)) / 2
    return m


def valid_selections(n: int, no_coselect: set[frozenset]) -> list[tuple]:
    return [s for s in itertools.combinations(range(n), 3)
            if not any(frozenset(p) in no_coselect for p in itertools.combinations(s, 2))]


def count_edges(sel: tuple, syn: list[list[float]], thr: float) -> int:
    return sum(1 for a, b in itertools.combinations(sel, 2) if syn[a][b] >= thr)


def team_report(names: list[str], team_roles: list[set], sp: list[str], w: dict,
                megas: list[int], no_coselect: set[frozenset], mates: dict | None = None,
                thr: float = 0.35) -> dict:
    cnt = {s: sum(s in r for r in team_roles) for s in sp}
    rep = {'holes': [s for s, c in cnt.items() if c == 0],
           'single': [s for s, c in cnt.items() if c == 1],
           'redundancy': round(sum(w[s] * min(c, 2) / 2 for s, c in cnt.items()), 2),
           'max_redundancy': round(sum(w.values()), 2)}
    sels = valid_selections(len(names), no_coselect)
    best = []
    for mg in megas:
        cand = [s for s in sels if mg in s and not any(o in s for o in megas if o != mg)]
        cand.sort(key=lambda s: -sum(w[x] for x in set().union(*[team_roles[i] for i in s])))
        for s in cand[:3]:
            cov = set().union(*[team_roles[i] for i in s])
            best.append({'selection': [names[i] for i in s], 'holes': [x for x in sp if x not in cov]})
    rep['selections'] = best
    if mates:
        pen = []
        for i, r in enumerate(team_roles):
            sole = [s for s in sp if cnt[s] == 1 and s in r]
            for a, b in itertools.combinations(sole, 2):
                if b in mates.get(a, []) or a in mates.get(b, []):
                    pen.append(f'{names[i]}: {a}+{b}')
        rep['cooccurrence_single_answer'] = pen
    syn = synergy_matrix(team_roles, sp, w, no_coselect)
    rep['synergy'] = [[round(x, 2) for x in row] for row in syn]
    rep['two_edge_selections'] = sum(1 for s in sels if count_edges(s, syn, thr) == 2)
    rep['three_edge_selections'] = sum(1 for s in sels if count_edges(s, syn, thr) == 3)
    rep['valid_selections'] = len(sels)
    rep['threshold'] = thr
    return rep



def _jp_font():
    """日本語を表示できるフォントを探す（見つからなければ None）。"""
    from matplotlib import font_manager
    keys = ('ipag', 'ipaexg', 'notosanscjk', 'notosansjp', 'hiragino', 'yugoth', 'meiryo', 'msgothic', 'takao', 'japanese')
    for f in font_manager.findSystemFonts():
        low = f.lower().replace(' ', '').replace('-', '').replace('_', '')
        if any(k in low for k in keys):
            return font_manager.FontProperties(fname=f)
    return None

def draw_graph(names: list[str], syn: list[list[float]], path: str, thr: float = 0.35, title: str = '') -> None:
    """pokemon-team_build/mkgraph2.py と同じ六角形配置で PNG を出力（matplotlib が必要）。"""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    font = _jp_font()
    pos = [(400, 40), (525, 257), (400, 473), (150, 473), (25, 257), (150, 40)]
    fig, ax = plt.subplots(figsize=(7, 6), dpi=150)
    for i in range(len(names)):
        for j in range(i):
            if syn[i][j] >= thr:
                (x1, y1), (x2, y2) = pos[i], pos[j]
                ax.plot([x1, x2], [-y1, -y2], color='#333', lw=1.5 + 4 * (syn[i][j] - thr))
    for k, (x, y) in enumerate(pos[:len(names)]):
        ax.scatter([x], [-y], s=900, color='#e05050', zorder=3)
        ax.text(x, -y - 48, names[k], ha='center', va='top', fontproperties=font, fontsize=11)
        ax.text(x, -y, str(k), ha='center', va='center', color='white', fontsize=10, zorder=4)
    ax.set_title(title, fontproperties=font)
    ax.axis('off')
    ax.set_xlim(-60, 610)
    ax.set_ylim(-560, 40)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
