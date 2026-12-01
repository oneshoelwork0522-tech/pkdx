///|
/// Champions 構築検証で見つかった未対応挙動の回帰テスト。
/// いずれも「同条件の基準ケースとの比較（等値・倍率）」で固定する。

///|
fn rules_atk() -> @model.Pokemon {
  mk_pokemon_typed("atk", "ノーマル", "", 100, 100, 100, 100, 100, 100)
}

///|
fn rules_dfn() -> @model.Pokemon {
  mk_pokemon_typed("dfn", "ノーマル", "", 100, 100, 100, 100, 100, 100)
}

///|
test "確定急所技: トリックフラワーは --critical なしでも急所と同値" {
  let mv = mk_move("トリックフラワー", "くさ", @model.Physical, 70)
  let auto = @damage.calc_damage(
    mk_damage_input(rules_atk(), rules_dfn(), mv),
  )
  let crit = @damage.calc_damage(
    mk_damage_input(rules_atk(), rules_dfn(), mv, critical=true),
  )
  assert_eq(auto.max_damage, crit.max_damage)
  assert_eq(auto.min_damage, crit.min_damage)
}

///|
test "確定急所技: シェルアーマーには急所にならない" {
  let mv = mk_move("トリックフラワー", "くさ", @model.Physical, 70)
  let shell = @damage.calc_damage(
    mk_damage_input(rules_atk(), rules_dfn(), mv, def_ability="シェルアーマー"),
  )
  // 非確定急所の同威力技（同タイプ・同分類）と一致する
  let plain = mk_move("くさ技", "くさ", @model.Physical, 70)
  let base = @damage.calc_damage(
    mk_damage_input(rules_atk(), rules_dfn(), plain, def_ability="シェルアーマー"),
  )
  assert_eq(shell.max_damage, base.max_damage)
}

///|
test "確定急所技でない技は従来どおり非急所" {
  let mv = mk_move("くさ技", "くさ", @model.Physical, 70)
  let a = @damage.calc_damage(mk_damage_input(rules_atk(), rules_dfn(), mv))
  let c = @damage.calc_damage(
    mk_damage_input(rules_atk(), rules_dfn(), mv, critical=true),
  )
  assert_true(c.max_damage > a.max_damage)
}

///|
test "ふうせん: じめん技は無効、他タイプは通常" {
  let eq = mk_move("じしん", "じめん", @model.Physical, 100)
  let r = @damage.calc_damage(
    mk_damage_input(rules_atk(), rules_dfn(), eq, def_item="ふうせん"),
  )
  assert_true(r.is_immune)
  assert_eq(r.max_damage, 0)
  let other = mk_move("いわ技", "いわ", @model.Physical, 100)
  let r2 = @damage.calc_damage(
    mk_damage_input(rules_atk(), rules_dfn(), other, def_item="ふうせん"),
  )
  assert_false(r2.is_immune)
  assert_true(r2.max_damage > 0)
}

///|
test "アクロバット: 持ち物なしは威力 2 倍（110 相当）" {
  let acro = mk_move("アクロバット", "ひこう", @model.Physical, 55)
  let no_item = @damage.calc_damage(
    mk_damage_input(rules_atk(), rules_dfn(), acro),
  )
  let with_item = @damage.calc_damage(
    mk_damage_input(rules_atk(), rules_dfn(), acro, atk_item="ゴツゴツメット"),
  )
  let p110 = mk_move("ひこう技", "ひこう", @model.Physical, 110)
  let ref110 = @damage.calc_damage(
    mk_damage_input(rules_atk(), rules_dfn(), p110),
  )
  assert_eq(no_item.max_damage, ref110.max_damage)
  assert_true(with_item.max_damage < no_item.max_damage)
}

///|
test "はどうのぼうご: 接触技のみ半減、非接触は等倍" {
  let contact = mk_move("インファイト", "かくとう", @model.Physical, 120)
  let base_c = @damage.calc_damage(
    mk_damage_input(rules_atk(), rules_dfn(), contact),
  )
  let guard_c = @damage.calc_damage(
    mk_damage_input(rules_atk(), rules_dfn(), contact, def_ability="はどうのぼうご"),
  )
  assert_true(guard_c.max_damage * 10 >= base_c.max_damage * 4)
  assert_true(guard_c.max_damage * 10 <= base_c.max_damage * 6)
  let ranged = mk_move("はどうだん", "かくとう", @model.Special, 80)
  let base_r = @damage.calc_damage(
    mk_damage_input(rules_atk(), rules_dfn(), ranged),
  )
  let guard_r = @damage.calc_damage(
    mk_damage_input(rules_atk(), rules_dfn(), ranged, def_ability="はどうのぼうご"),
  )
  assert_eq(guard_r.max_damage, base_r.max_damage)
}

///|
test "ほのおのたてがみ: ほのお技の威力 1.5 倍、他タイプは等倍" {
  let fire = mk_move("ほのお技", "ほのお", @model.Special, 90)
  let base = @damage.calc_damage(mk_damage_input(rules_atk(), rules_dfn(), fire))
  let mane = @damage.calc_damage(
    mk_damage_input(rules_atk(), rules_dfn(), fire, atk_ability="ほのおのたてがみ"),
  )
  let fire135 = mk_move("ほのお技135", "ほのお", @model.Special, 135)
  let ref135 = @damage.calc_damage(
    mk_damage_input(rules_atk(), rules_dfn(), fire135),
  )
  assert_eq(mane.max_damage, ref135.max_damage)
  assert_true(mane.max_damage > base.max_damage)
  let water = mk_move("みず技", "みず", @model.Special, 90)
  let w0 = @damage.calc_damage(mk_damage_input(rules_atk(), rules_dfn(), water))
  let w1 = @damage.calc_damage(
    mk_damage_input(rules_atk(), rules_dfn(), water, atk_ability="ほのおのたてがみ"),
  )
  assert_eq(w0.max_damage, w1.max_damage)
}

///|
test "フェアリーオーラ: 攻撃側・防御側どちらの所持でも 1 回だけ 1.33 倍" {
  let fairy = mk_move("フェアリー技", "フェアリー", @model.Special, 90)
  let base = @damage.calc_damage(
    mk_damage_input(rules_atk(), rules_dfn(), fairy),
  )
  let atk_aura = @damage.calc_damage(
    mk_damage_input(rules_atk(), rules_dfn(), fairy, atk_ability="フェアリーオーラ"),
  )
  let def_aura = @damage.calc_damage(
    mk_damage_input(rules_atk(), rules_dfn(), fairy, def_ability="フェアリーオーラ"),
  )
  let both = @damage.calc_damage(
    mk_damage_input(
      rules_atk(),
      rules_dfn(),
      fairy,
      atk_ability="フェアリーオーラ",
      def_ability="フェアリーオーラ",
    ),
  )
  assert_eq(atk_aura.max_damage, def_aura.max_damage)
  assert_eq(atk_aura.max_damage, both.max_damage)
  assert_true(atk_aura.max_damage * 100 >= base.max_damage * 128)
  assert_true(atk_aura.max_damage * 100 <= base.max_damage * 138)
}

///|
test "メガソーラー: 天候なしでも攻撃側の技は晴れ扱い（ほのお 1.5 倍・ウェザーボール）" {
  let fire = mk_move("ほのお技", "ほのお", @model.Special, 90)
  let sol = @damage.calc_damage(
    mk_damage_input(rules_atk(), rules_dfn(), fire, atk_ability="メガソーラー"),
  )
  let sun = @damage.calc_damage(
    mk_damage_input(rules_atk(), rules_dfn(), fire, weather=@model.Weather::Sun),
  )
  assert_eq(sol.max_damage, sun.max_damage)
  let wb = mk_move("ウェザーボール", "ノーマル", @model.Special, 50)
  let wb_sol = @damage.calc_damage(
    mk_damage_input(rules_atk(), rules_dfn(), wb, atk_ability="メガソーラー"),
  )
  let wb_sun = @damage.calc_damage(
    mk_damage_input(rules_atk(), rules_dfn(), wb, weather=@model.Weather::Sun),
  )
  assert_eq(wb_sol.max_damage, wb_sun.max_damage)
}
