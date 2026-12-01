///|
/// 必ず急所に当たる技（Gen 9 / Champions）。
///
/// CLI の `--critical` を付けなくても急所として計算する。防御側が
/// シェルアーマー / カブトアーマー の場合は急所にならない。
pub fn is_always_crit_move(name : String) -> Bool {
  match name {
    "トリックフラワー"
    | "あんこくきょうだ"
    | "すいりゅうれんだ"
    | "こおりのいぶき"
    | "やまあらし" => true
    _ => false
  }
}

///|
/// 急所を無効化する防御側特性。
pub fn blocks_critical(def_ability : String) -> Bool {
  def_ability == "シェルアーマー" || def_ability == "カブトアーマー"
}

///|
/// 攻撃側の技を「にほんばれ状態として使う」特性。
///
/// メガソーラー（メガメガニウム）: 「天気が にほんばれ状態でなくても
/// にほんばれ状態として技を使うことができる」（champout tokuseiinfo_syn 315）。
/// 攻撃側の技（ウェザーボール・ほのお/みず補正等）を晴れ扱いにする。
pub fn atk_ability_forces_sun(atk_ability : String) -> Bool {
  atk_ability == "メガソーラー"
}

///|
/// 入力の正規化（確定急所技・メガソーラー）。
///
/// - 確定急所技は `critical=true` に揃える（防御側が急所無効特性なら変更しない）。
/// - 攻撃側がメガソーラーなら天候を はれ として計算する。防御側の天候補正
///   （すなあらしの いわ 特防 1.5 倍など）も はれ 扱いになる点は既知の簡略化。
pub fn normalize_special_rules(
  input : @model.DamageCalcInput,
) -> @model.DamageCalcInput {
  let mut out = input
  if !out.critical &&
    is_always_crit_move(out.move_.name) &&
    !blocks_critical(out.def_ability) {
    out = { ..out, critical: true }
  }
  if atk_ability_forces_sun(out.atk_ability) &&
    out.weather != @model.Weather::Sun {
    out = { ..out, weather: @model.Weather::Sun }
  }
  out
}

///|
/// ふうせん: 持っている間（割れるまで）は じめん 技が当たらない。
/// エンジンは状態を持たないため、`--def-item ふうせん` は「割れていない」扱い。
pub fn item_grants_ground_immunity(def_item : String, move_type : String) -> Bool {
  def_item == "ふうせん" && move_type == "じめん"
}

///|
/// フェアリーオーラ: 場の全員の フェアリー 技の威力が 1.33 倍（5448/4096）。
/// 攻撃側・防御側のどちらが持っていても 1 回だけ掛かる。
pub fn fairy_aura_power(
  atk_ability : String,
  def_ability : String,
  move_type : String,
  power : Int,
) -> Int {
  if move_type == "フェアリー" &&
    (atk_ability == "フェアリーオーラ" || def_ability == "フェアリーオーラ") {
    power * 5448 / 4096
  } else {
    power
  }
}
