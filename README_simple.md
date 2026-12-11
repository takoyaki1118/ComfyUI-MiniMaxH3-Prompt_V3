# シンプル1ショット用ノードセット（カテゴリ MiniMaxH3/simple）

    Simple Character Ref ─┐
    Simple Frame Ref ─────┼→ Simple Bundle → Simple One-Shot Prompt → prompt / status
    Simple Audio Ref ─────┘        └→ character_1 / character_2 / frame_image / audio（Ref2V へ）

画像は character_1 → character_2 → frame_image の順に ref_images へ接続（<Picture N> の順）。

## retention

| 値 | Frame | Character |
|---|---|---|
| fully_preserved | 先頭/末尾フレーム（完全一致を指示） | 外見を固定 |
| partially_preserved | 先頭/末尾フレーム（細部の変化を許可） | 顔・髪・体型は維持、服装などは変化可 |
| attribute_transfer | ポーズ・構図を人物へ移す（Character 必須） | 顔・髪を frame の人物へ移す（Frame が partially_preserved のみ） |
| weak_reference | 画風・構図・雰囲気の緩い参照 | 人物の系統・画風の緩い参照 |

- Character が無い場合、Frame の人物の外見は retention に関係なく維持します。
- Frame の attribute_transfer / weak_reference では frame_type を無視します。
- Character の auto は ref.json の retention、無ければ fully_preserved です。

## キーフレーム型（女性キャラ1枚 + キーフレーム4枚）

画面と動作のキーフレームを先に渡し、ショット本文は補助程度で済ませるための専用セットです。

    Simple Keyframe Character Ref（女性キャラ1枚）─┐
    Simple Keyframe Ref ×4（スロット1〜4）────────┤
                                                  ↓
    Simple Keyframe Bundle ── bundle ──→ Simple Keyframe Prompt → prompt / status
        └ character_image → keyframe_1_image → keyframe_2_image
          → keyframe_3_image → keyframe_4_image（この順で ref_images へ。None は飛ばす）

- キャラ参照は1枚だけ使います（プリセット選択可、画像を繋いだ場合はそちら優先）。
  顔・髪・体型の同一性はこの1枚で固定され、キーフレーム側の人物の同一性は引き継ぎません。
  `include_clothing` を OFF にすると服装だけキーフレームと本文に従います。
- キーフレームは Bundle のどのスロットに繋ぐかで位置が決まります。
  `keyframe_1`=冒頭、`keyframe_2`=約1/3、`keyframe_3`=約2/3、`keyframe_4`=終端。
  時刻は Prompt ノードの `duration`（既定15秒、0で時刻なし）から自動で入ります。
- 各参照は `enable` の ON/OFF だけで切り替えられます。ピンの付け替えは不要で、
  OFF のスロットがあっても残りのキーフレームの位置（時刻）は動きません。
  `<Picture N>` の採番は有効な参照だけで詰め直され、Bundle の `status` に対応が出ます。
- キーフレームの `retention` は既定が `partially_preserved`（構図・ポーズ・動作段階のガイド）。
  その瞬間を正確に再現したい場合は `fully_preserved`、緩いガイドでよい場合は
  `weak_reference` を選びます。キーフレームごとに選べます。
- Prompt ノードの `shot_text` は補助説明です。空でも、キーフレーム列を連続した動きとして
  たどる本文が自動生成されます（カットや静止画の羅列にしない指示込み）。
  `style_text` は自由文のまま `detailed_description` の冒頭に入ります。
- セリフは女性キャラ（`<Subject 1> (S1)`）のものとして入ります。
