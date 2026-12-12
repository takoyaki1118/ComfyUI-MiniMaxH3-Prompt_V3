# シンプル1ショット用ノードセット（カテゴリ MiniMaxH3/simple）

    Simple Character Ref（女性キャラ1枚）─┐
    Simple Frame Ref（任意）──────────────┤
    Simple Audio Ref（任意）──────────────┤
                                          ↓
    Simple Bundle ── bundle ──→ Simple One-Shot Prompt → prompt / status
        └ character_image → frame_image（この順で H3 本体の ref_images へ接続。
          OFF のピンは None なので飛ばす） / audio → H3 本体の音声参照へ

- キャラクター参照は**女性用1枚のみ**です（プリセット選択可、画像を繋いだ場合は
  そちら優先。複数枚の場合は先頭の1枚）。女性は常に `<Subject 1>` です。
- フレーム参照が ON（`fully_preserved` / `partially_preserved` = 先頭/末尾フレーム）
  の場合、フレーム内の女性はキャラ参照の女性で置き換えます（顔・髪型・髪色・
  肌の色・体型はキャラ参照側。服装は `include_clothing` ON でキャラ参照の服装、
  OFF でフレーム側の服装）。**男性はフレーム側の見た目・女性との位置関係・動作を
  残し、男性のリファレンスは使いません。** セリフは女性のみです。
- フレーム参照が OFF / 未接続の場合、男性・フレームの記述はプロンプトに入りません。
- 音声参照（Simple Audio Ref）は任意です。接続して `enable` が ON の場合だけ
  音声参照あり用のプロンプト（`<Audio 1>` の定義・retention・summary のタスク種別）に
  なり、未接続 / OFF の場合は音声なしのプロンプトのままです。
  `audio_role` は reference（声質の参照）/ fully_copy（そのまま再利用）/
  partially_copy（部分再利用）/ weak_reference（緩い参照）から選びます。

## retention

| 値 | Frame | Character |
|---|---|---|
| fully_preserved | 先頭/末尾フレーム（完全一致を指示） | 外見を固定 |
| partially_preserved | 先頭/末尾フレーム（細部の変化を許可） | 顔・髪・体型は維持、服装などは変化可 |
| attribute_transfer | ポーズ・構図を人物へ移す（Character 必須。フレーム内の人物の同一性は残さない） | 顔・髪を frame の人物へ移す（Frame が partially_preserved のみ） |
| weak_reference | 画風・構図・雰囲気の緩い参照 | 人物の系統・画風の緩い参照 |

- Character が無い場合、Frame の女性・男性の外見は retention に関係なく維持します。
- Frame の attribute_transfer / weak_reference では frame_type を無視し、男性の定義も入れません。
- Character の auto は ref.json の retention、無ければ fully_preserved です。
- Bundle の出力は `character_image` / `frame_image` / `audio` です
  （旧 `character_1` / `character_2` ピンは廃止）。One-Shot Prompt の
  `subject_type` も廃止し、女性固定になりました。既存ワークフローは
  ピンの繋ぎ直しとウィジェット値の確認が必要です。

## キーフレーム型（女性キャラ1枚 + キーフレーム4枚 + 音声参照・任意）

画面と動作のキーフレームを先に渡し、ショット本文は補助程度で済ませるための専用セットです。

    Simple Keyframe Character Ref（女性キャラ1枚）─┐
    Simple Keyframe Ref ×4（スロット1〜4）────────┤
    Simple Keyframe Audio Ref（任意）─────────────┤
                                                  ↓
    Simple Keyframe Bundle ── bundle ──→ Simple Keyframe Prompt → prompt / status
        └ character_image → keyframe_1_image → keyframe_2_image
          → keyframe_3_image → keyframe_4_image（この順で ref_images へ。None は飛ばす）
          audio → H3 本体の音声参照へ（音声参照を使う場合のみ）

- キャラ参照は1枚だけ使います（プリセット選択可、画像を繋いだ場合はそちら優先）。
  キーフレーム画像に映った女性の被写体を、キャラ参照の女性で置き換えます
  （顔・髪型・髪色・肌の色・体型はキャラ参照側）。服装もキャラ参照の服装を着せます。
  `include_clothing` を OFF にすると服装だけキーフレーム側の女性の服装に従います。
- 各キーフレームは、動画における**女性と男性の位置関係と動作のガイド**として扱います。
  男性（`<Subject 2>`）の見た目・女性との位置関係・動作はキーフレーム側を残し、
  女性の同一性（と服装）だけがキャラ参照へ置き換わります。セリフは女性のみです。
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
- セリフは女性キャラ（`<Subject 1> (S1)`）のものとして入り、男性は喋らない文面になります。
- 音声参照（Simple Keyframe Audio Ref）は任意です。接続して `enable` が ON の場合だけ
  音声参照あり用のプロンプト（`<Audio 1>` の定義・retention・summary のタスク種別）に
  なり、未接続 / OFF の場合は音声なしの現行プロンプトのままです。
  `audio_role` は reference（声質の参照）/ fully_copy（そのまま再利用）/
  partially_copy（部分再利用）/ weak_reference（緩い参照）から選びます。
