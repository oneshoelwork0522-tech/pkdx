#!/usr/bin/env python3
"""teamsim: 構築（6 体）× 仮想敵の 1 対 1 対面を pkdx damage で一括計算し、
ポケモン単位の役割・選出の穴・同居・シナジー（pokemon-team_build 互換）を出力する。

使い方（リポジトリルートで）:
  python3 scripts/teamsim/run.py \\
    --threats scripts/teamsim/data/mc_threats.json \\
    --team scripts/teamsim/data/example_team_mc_starmie.json \\
    --mates scripts/teamsim/data/mc_mates_m8.json \\
    --out-md box/cache/teamsim_report.md --graph box/cache/teamsim_graph.png

判定基準は .claude/skills/team-builder/references/role_evaluation.md を参照。
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from teamsim import pkdx, roles, sim  # noqa: E402


def load(path: str) -> dict:
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--threats', required=True)
    ap.add_argument('--team', required=True)
    ap.add_argument('--mates', help='同居データ（{"mates": {種: [同居上位...]}}）')
    ap.add_argument('--margin', type=float, default=0.0, help='自分側を (100-margin)%% から始める（ステロ等の削り。既定 0）')
    ap.add_argument('--threshold', type=float, default=0.35, help='シナジーグラフのしきい値（既定 0.35）')
    ap.add_argument('--out-json')
    ap.add_argument('--out-md')
    ap.add_argument('--graph', help='シナジーグラフ PNG の出力先（matplotlib が必要）')
    args = ap.parse_args()

    tdoc = load(args.threats)
    team = load(args.team)
    threats = [pkdx.prepare(t) for t in tdoc['threats']]
    for t in threats:
        t.setdefault('species', t['name'])
    members = [pkdx.prepare({k: v for k, v in m.items() if k not in ('status_moves', 'extra_roles')})
               for m in team['members']]
    names = [m['key'] for m in members]
    sp = roles.species_list(threats)
    w = roles.weights(threats)
    feat = pkdx.engine_features()
    print(f'[teamsim] pkdx: {pkdx.PKDX}  engine features: {feat}', file=sys.stderr)

    results, team_roles = {}, []
    for m, raw in zip(members, team['members']):
        print(f'[teamsim] {m["key"]} ...', file=sys.stderr)
        r = roles.variant_results(m, threats, margin=args.margin)
        results[m['key']] = r
        team_roles.append(roles.roles_of(r, threats, set(raw.get('extra_roles', []))))
    idx = {n: i for i, n in enumerate(names)}
    no_co = {frozenset((idx[a], idx[b])) for a, b in team.get('no_coselect', [])}
    megas = [i for i, m in enumerate(team['members']) if m.get('mega')]
    mates = load(args.mates)['mates'] if args.mates else None
    rep = roles.team_report(names, team_roles, sp, w, megas, no_co, mates, thr=args.threshold)

    out = {'engine_features': feat, 'species': sp,
           'members': {n: {'roles': sorted(team_roles[i], key=lambda s: sp.index(s) if s in sp else 99),
                           'species_verdict': {s: roles.species_role(results[n], threats, s) for s in sp},
                           'variants': results[n]} for i, n in enumerate(names)},
           'team': rep}
    if args.out_json:
        with open(args.out_json, 'w', encoding='utf-8') as f:
            json.dump(out, f, ensure_ascii=False, indent=1)
    lines = ['# teamsim レポート', '',
             f'- pkdx: `{pkdx.PKDX}`（エンジン対応状況: {feat}）',
             '- 判定: ◎=相手有利乱数でも勝ち / △=低採用技でのみ崩れる / ×=それ以外（ポケモン単位）',
             '- 未考慮: 変化技の効果・交代・命中・急所（確定急所技を除く）・怯み・状態異常', '',
             '## メンバーごとの役割（ポケモン単位）', '', '| メンバー | 役割（◎） | △ |', '|---|---|---|']
    for n in names:
        sv = out['members'][n]['species_verdict']
        lines.append(f"| {n} | {'・'.join(out['members'][n]['roles'])} | {'・'.join(s for s in sp if sv[s] == '△')} |")
    lines += ['', '## チーム', '',
              f"- 役割を持てるメンバーがいない: {'・'.join(rep['holes']) or 'なし'}",
              f"- 1 体のみで見ている: {'・'.join(rep['single']) or 'なし'}",
              f"- 冗長度（2 体以上で見ている度合い, 使用率重み）: {rep['redundancy']} / {rep['max_redundancy']}"]
    if 'cooccurrence_single_answer' in rep:
        lines.append(f"- 同居しやすい 2 体を 1 体だけで見ている: {'、'.join(rep['cooccurrence_single_answer']) or 'なし'}")
    lines += ['', '### 選出例（各メガで穴が少ない順）', '']
    for s in rep['selections']:
        lines.append(f"- {' + '.join(s['selection'])}: 穴 {'・'.join(s['holes']) or 'なし'}")
    lines += ['', f"### シナジー（しきい値 {rep['threshold']}、有効選出 {rep['valid_selections']} 通り中 2 エッジ {rep['two_edge_selections']}・3 エッジ {rep['three_edge_selections']}）", '',
              '| | ' + ' | '.join(names) + ' |', '|' + '---|' * (len(names) + 1)]
    for i, n in enumerate(names):
        lines.append(f'| {n} | ' + ' | '.join(f'{x:.2f}' for x in rep['synergy'][i]) + ' |')
    lines += ['', '## 型ごとの判定（対面/受け出し）', '', '| 仮想敵 | ' + ' | '.join(names) + ' |', '|' + '---|' * (len(names) + 1)]
    for t in threats:
        lines.append(f"| {t['key']} | " + ' | '.join(results[n][t['key']]['face'] + results[n][t['key']]['switch'] for n in names) + ' |')
    md = '\n'.join(lines) + '\n'
    if args.out_md:
        with open(args.out_md, 'w', encoding='utf-8') as f:
            f.write(md)
    else:
        print(md)
    if args.graph:
        roles.draw_graph(names, rep['synergy'], args.graph, thr=args.threshold, title='teamsim シナジーグラフ')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
