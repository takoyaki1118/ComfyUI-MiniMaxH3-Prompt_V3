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
