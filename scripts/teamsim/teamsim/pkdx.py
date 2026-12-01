"""pkdx CLI ラッパー（実数値・技情報・ダメージ計算）。

- すべてのダメージは `pkdx damage --format json` の出力を使う（手計算しない）。
- pkdx 本体が未対応の挙動（旧バイナリ）は、エンジンの対応状況を自動判定してから
  スクリプト側で補正する（二重に掛からないようにするため）。
- へんげんじざい／リベロで「防御側のタイプが変わった後」は pkdx 未対応のため、
  変化後タイプと同じ単タイプのポケモンを防御側名に使い、実数値は元のポケモンの値で上書きする。
"""
from __future__ import annotations

import functools
import json
import os
import sqlite3
import subprocess

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
PKDX = os.environ.get('PKDX_BIN', os.path.join(REPO_ROOT, 'bin', 'pkdx'))
CHAMPIONS_DB = os.environ.get('CHAMPIONS_DB', os.path.join(REPO_ROOT, 'pokedex', 'champions.db'))

ALWAYS_CRIT = {'トリックフラワー', 'あんこくきょうだ', 'すいりゅうれんだ', 'こおりのいぶき', 'やまあらし'}
# 変化後タイプ → 同タイプ単タイプの代理ポケモン（M-C の champions.db に存在するもの）
TYPE_PROXY = {
    'いわ': 'キョジオーン', 'かくとう': 'カイリキー', 'あく': 'ブラッキー', 'くさ': 'リーフィア',
    'こおり': 'グレイシア', 'むし': 'カイロス', 'でんき': 'サンダース', 'ほのお': 'ブースター',
    'みず': 'シャワーズ', 'フェアリー': 'ニンフィア', 'ドラゴン': 'ヌメルゴン', 'ゴースト': 'ジュペッタ',
    'はがね': 'ミミズズ', 'じめん': 'カバルドン', 'どく': 'アーボック', 'エスパー': 'エーフィ',
    'ノーマル': 'カビゴン',
}
WEATHER_ABILITY = {'ひでり': 'はれ', 'すなおこし': 'すなあらし', 'あめふらし': 'あめ', 'ゆきふらし': 'ゆき'}


def _run(args: list[str]) -> str:
    out = subprocess.run([PKDX, *args], capture_output=True, text=True, cwd=REPO_ROOT)
    return out.stdout


@functools.lru_cache(None)
def stats(name: str, sp: str, nature: str) -> dict:
    return json.loads(_run(['stat-calc', name, '--ev', sp, '--nature', nature,
                            '--version', 'champions', '--format', 'json']))


@functools.lru_cache(None)
def types(name: str) -> tuple[str, ...]:
    j = json.loads(_run(['query', name, '--version', 'champions', '--format', 'json']))
    return tuple(t for t in (j['type1'], j.get('type2')) if t)


@functools.lru_cache(None)
def learnset(name: str) -> frozenset[str]:
    lines = _run(['moves', name, '--version', 'champions']).splitlines()[2:]
    return frozenset(l.split()[0] for l in lines if l.strip())


_DB = None


@functools.lru_cache(None)
def move(name: str) -> dict:
    global _DB
    if _DB is None:
        _DB = sqlite3.connect(CHAMPIONS_DB)
    r = _DB.execute('select m.type,m.category,m.power,m.direct from move m '
                    'join move_name n on n.waza=m.waza where n.name=?', (name,)).fetchone()
    if not r:
        raise KeyError(f'move not found: {name}')
    pw = int(r[2]) if str(r[2]).isdigit() else 0
    return {'type': r[0], 'cat': r[1], 'pow': pw, 'contact': bool(r[3])}


@functools.lru_cache(None)
def engine_features() -> dict:
    """pkdx エンジンが Champions 追加ルール（2026-12）に対応しているかを判定する。"""
    def pct(args):
        out = _run(['damage', *args, '--format', 'json', '--version', 'champions'])
        try:
            return json.loads(out)['percents'][-1]
        except Exception:
            return None
    base = ['マスカーニャ', 'メガスターミー', 'トリックフラワー']
    auto_crit = pct(base) == pct([*base, '--critical'])
    out = _run(['damage', 'ガブリアス', 'サーフゴー', 'じしん', '--def-item', 'ふうせん',
                '--format', 'json', '--version', 'champions'])
    balloon = out.strip().startswith('Immune') or '"is_immune":true' in out.replace(' ', '')
    mane = pct(['メガカエンジシ', 'メガスターミー', 'かえんほうしゃ', '--atk-ability', 'ほのおのたてがみ'])
    mane0 = pct(['メガカエンジシ', 'メガスターミー', 'かえんほうしゃ'])
    return {'auto_crit': auto_crit, 'balloon': balloon,
            'new_abilities': (mane is not None and mane0 is not None and mane > mane0)}


def dmg(att: dict, dfn: dict, mv: str, *, weather: str = '', atk_rank: int = 0, def_rank: int = 0,
        multiscale: bool = True, att_ptype: str = '', def_ptype: str = '', balloon: bool = True) -> tuple[float, float]:
    """(最低%, 最高%) を返す。att/dfn はセット dict（name, sp, nature, ability, item, types）。"""
    mi = move(mv)
    if mi['cat'] == '変化':
        return 0.0, 0.0
    feat = engine_features()
    sa = stats(att['name'], att['sp'], att['nature'])
    sd = stats(dfn['name'], dfn['sp'], dfn['nature'])
    phys = mi['cat'] == '物理'
    atk = sa['atk'] if phys else sa['spa']
    if mv == 'ボディプレス':
        atk = sa['def']
    if mv == 'イカサマ':
        atk = sd['atk']
    dfs = sd['def'] if phys else sd['spd']
    if mv == 'サイコショック':
        dfs = sd['def']
    a_ab = att.get('ability', '')
    d_ab = dfn.get('ability', '')
    d_item = dfn.get('item', '')
    if d_item == 'ふうせん' and not balloon:
        d_item = ''
    if d_item == 'ふうせん' and mi['type'] == 'じめん' and not feat['balloon']:
        return 0.0, 0.0
    if d_ab == 'マルチスケイル' and not multiscale:
        d_ab = ''
    # 旧バイナリ向けの補正（新エンジンでは二重に掛かるので行わない）
    mul = 1.0
    if not feat['new_abilities']:
        if a_ab == 'ほのおのたてがみ' and mi['type'] == 'ほのお':
            mul *= 1.5
        if mi['type'] == 'フェアリー' and 'フェアリーオーラ' in (a_ab, d_ab):
            mul *= 5448 / 4096
        if a_ab == 'メガソーラー':
            weather = 'はれ'
        if mv == 'アクロバット' and not att.get('item'):
            mul *= 2
        if d_ab == 'はどうのぼうご':  # 旧バイナリ: 接触技のみマルチスケイルで代用（常時半減）
            d_ab = 'マルチスケイル' if mi['contact'] else ''
    dname = dfn['name']
    if def_ptype and def_ptype in TYPE_PROXY:
        dname = TYPE_PROXY[def_ptype]
        d_ab = ''
    cmd = ['damage', att['name'], dname, mv, '--format', 'json', '--version', 'champions',
           '--atk-stat', str(int(atk * mul)), '--def-stat', str(dfs), '--def-hp', str(sd['hp']),
           '--atk-nature', att['nature'], '--def-nature', dfn['nature']]
    if a_ab:
        cmd += ['--atk-ability', a_ab]
    if d_ab:
        cmd += ['--def-ability', d_ab]
    if att.get('item'):
        cmd += ['--atk-item', att['item']]
    if d_item:
        cmd += ['--def-item', d_item]
    if weather:
        cmd += ['--weather', weather]
    if atk_rank:
        cmd += [f'--atk-rank={max(-6, min(6, atk_rank))}']
    if def_rank:
        cmd += [f'--def-rank={max(-6, min(6, def_rank))}']
    if mv in ALWAYS_CRIT and not feat['auto_crit'] and d_ab not in ('シェルアーマー', 'カブトアーマー'):
        cmd += ['--critical']
    if att_ptype:
        cmd += ['--protean-consumed']
        if att_ptype not in att.get('types', ()):
            cmd += ['--tera-type', att_ptype]
    return _damage_cached(tuple(cmd))


@functools.lru_cache(None)
def _damage_cached(cmd: tuple[str, ...]) -> tuple[float, float]:
    out = _run(list(cmd))
    if out.strip().startswith('Immune'):
        return 0.0, 0.0
    try:
        j = json.loads(out)
    except json.JSONDecodeError as e:
        raise RuntimeError('pkdx damage failed: ' + ' '.join(cmd) + '\n' + out) from e
    return j['percents'][0], j['percents'][-1]


def speed(s: dict) -> float:
    v = stats(s['name'], s['sp'], s['nature'])['spe']
    if s.get('item') == 'こだわりスカーフ':
        v *= 1.5
    if s.get('unburden'):
        v *= 2
    return v


def prepare(s: dict) -> dict:
    """セット dict を補完・検証する（タイプ、天候、タスキ、ばけのかわ、技の習得可否）。"""
    s = dict(s)
    s.setdefault('ability', '')
    s.setdefault('item', '')
    s['types'] = types(s['name'])
    s.setdefault('weather', WEATHER_ABILITY.get(s['ability'], ''))
    s.setdefault('sash', s['item'] == 'きあいのタスキ')
    s.setdefault('disguise', s['ability'] == 'ばけのかわ')
    for k in ('moves', 'minor', 'setup', 'recover'):
        s.setdefault(k, [])
    learn = learnset(s['name'])
    bad = [m for m in s['moves'] + s['minor'] + s['setup'] + s['recover'] if m not in learn]
    if bad:
        raise ValueError(f"{s['key']} ({s['name']}) は {bad} を覚えません（champions.db）")
    return s
