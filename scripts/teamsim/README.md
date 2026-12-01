# teamsim — 構築 × 仮想敵の 1 対 1 対面シミュレーター

`pkdx damage` を呼び出して、6 体の構築と仮想敵の各型との 1 対 1 を一括判定し、
**ポケモン単位（見せ合いベース）の役割**・選出ごとの穴・同居・シナジーグラフを出力する。
判定基準と、ユーザーとの検証で決まった考え方は
[`.claude/skills/team-builder/references/role_evaluation.md`](../../.claude/skills/team-builder/references/role_evaluation.md) を参照。

## 使い方

```bash
# リポジトリルートで（./setup.sh 済みであること）
python3 scripts/teamsim/run.py \
  --threats scripts/teamsim/data/mc_threats.json \
  --team    scripts/teamsim/data/example_team_mc_starmie.json \
  --mates   scripts/teamsim/data/mc_mates_m8.json \
  --out-md  box/cache/teamsim_report.md \
  --out-json box/cache/teamsim_report.json \
  --graph   box/cache/teamsim_graph.png      # matplotlib が必要（pip install matplotlib）
```

- `--margin 12.5` を付けると、自分側を「ステロ 1 回分削れた状態」から始める（既定は 0）
- `--threshold` はシナジーグラフのしきい値（既定 0.35。ポケモン単位判定では値が低く出るため）
- 使う pkdx は `bin/pkdx`（ローカルビルド優先）。`PKDX_BIN` で差し替え可能

## 入力ファイル

### 仮想敵（`--threats`）

```json
{"threats": [
  {"key": "ガブ_準速スカーフ", "species": "ガブリアス", "rank": 1,
   "name": "ガブリアス", "sp": "2,32,0,0,0,32", "nature": "いじっぱり",
   "ability": "さめはだ", "item": "こだわりスカーフ",
   "moves": ["じしん", "げきりん", "がんせきふうじ", "スケイルショット"],
   "minor": ["どくづき"], "setup": [], "recover": []}
]}
```

- `species` が同じ型は「同じポケモンの別の型」として、ポケモン単位の判定でまとめられる
- `moves` = 主流技、`minor` = 採用率が低い・指摘された技（これでのみ崩れる場合は △）
- `rank` = 使用率順位（重み付けに使う）
- 任意フラグ: `intimidate`（メガ前のいかく）、`unburden`（かるわざ発動済み）、`weather`（天候を明示）
- 天候は特性（ひでり・すなおこし等）から自動設定。タスキ・ばけのかわも持ち物・特性から自動判定
- 技が覚えられない場合は champions.db の習得技リストで検証してエラーにする

### 構築（`--team`）

- `members[]`: 仮想敵と同じ形式（`key` は表示名）。`mega: true` でメガ枠
- `status_moves`: 計算対象外の変化技（記録用）
- `extra_roles`: 撃破以外の役割（例: 型判別＋後攻とんぼがえり）を手動で付与
- `no_coselect`: 同時に選出しない組み合わせ（メガ同士、役割と弱点が重なる組み合わせ）

### 同居データ（`--mates`）

champs.pokedb.tokyo の「同じチーム」上位 10。同居しやすい 2 体を 1 体だけで見ている状態を警告する。

## pkdx のエンジン対応状況の自動判定

起動時に `pkdx damage` を試行して、次の挙動にエンジンが対応しているかを判定する（`engine features`）。

| 機能 | 対応済みエンジン | 旧エンジン（スクリプト側で補正） |
|---|---|---|
| 確定急所技（トリックフラワー等） | 自動で急所 | `--critical` を付与 |
| ふうせんの じめん 無効 | `--def-item ふうせん` で無効 | 0 ダメージとして扱う |
| はどうのぼうご / ほのおのたてがみ / フェアリーオーラ / メガソーラー / アクロバット | ネイティブ | 実数値上書き・マルチスケイル代用で近似 |

両方の経路で同じ構築を計算し、型ごとの判定が一致することを確認済み（2026-12、156 件）。

## シミュレーターが扱う要素・扱わない要素

- **扱う**: 先制技の優先度（しんそく +2 等）、反動、吸収、いのちのたま、ゴツゴツメット、さめはだ、オボン、たべのこし、すなあらし、きあいのタスキ、ばけのかわ（初撃無効＋1/8）、マルチスケイル、じきゅうりょく、いかく、積み技、回復技、こだわりロック、ふうせん（割れるまで）、へんげんじざい／リベロの攻撃後タイプ変化（代理ポケモンで被ダメージを計算）、ふいうちの失敗、強制交代技による長期戦の無効化
- **扱わない**: 変化技の効果（あくび・ステロ・アンコール・きりばらい等）、交代、命中、急所（確定急所技を除く）、怯み、状態異常付与
- 行動選択は「確 1 を取れる先制技 > 確 1 技 > 積み > 回復 > 最大打点」の単純な AI。結果は「相手に有利な乱数でも勝てるか（◎）」「こちらに有利な乱数でも負けるか（×）」の 2 回のシミュレーションで判定する

## pokemon-team_build との関係

シナジー行列とグラフは [pyran19/pokemon-team_build](https://github.com/pyran19/pokemon-team_build) の
`count2edge`（3 体選出の中にエッジが 2 本ある選出数）を、**メガ同士など同時に選出しない組み合わせを除いた有効選出**で数え直したもの。
