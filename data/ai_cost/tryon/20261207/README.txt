===== 着せる試し（2026-12-07 11:43・安い型 gemini-3.1-flash-lite-image→落ちたら上の型 gemini-3-pro-image・検品 v5） =====
（確認用ブランチ feat/tryon-k11265-k11309 で動かした回。ワークフローの最後の push が main とのずれで弾かれたので、ログに出た画像と結果をここに写した）
K11265_M06_cheap.jpg：5.22円・検品 判定不能（0.72円）　袖の長さが測れない（元：mid・着用：left_cuff が見えない）
K11265_M06_pro.jpg：21.01円・検品 不一致（0.68円）　ポケットの数が違う（元=2・着用=3）・袖の長さが測れない（元：short・着用：left_cuff が見えない）
K11265_M06.jpg：作らず（安い型も上の型も合格せず：cheap 判定不能→pro 不一致）
K11309_M05_cheap.jpg：5.21円・検品 合格（0.85円）
K11309_M05.jpg：合格（gemini-3.1-flash-lite-image で作った・cheap 合格）
K11309_M05_back.jpg：21.17円・検品 判定不能（0.70円）　前の留め方が分からない（元=hidden・着用=hidden）・ポケットが数えられない（元=hidden・着用=hidden）
目の点検（Claude）：K11309_M05.jpg＝色（タン×黒っぽい衿）・衿・前のボタン・腰の切り替え・左のフタ付きポケット・丈が実物の写真どおり → 載せる。
　K11265_M06_pro.jpg＝ファスナーのポケットとペンキ汚れのあるポケットは実物どおりに見えるが、検品が「不一致」なので載せない。K11265_M06_cheap.jpg＝右のポケットがファスナー型に変わっていて実物と違う → 載せない。

===== 着せる試し（2026-12-07 13:15・安い型 gemini-3.1-flash-lite-image→落ちたら上の型 gemini-3-pro-image・検品 v5） =====
（確認用ブランチ feat/tryon-k11450 で動かした回。ワークフローの最後の push が main とのずれで弾かれたので、ログに出た画像と結果をここに写した）
K11450_F06_cheap.jpg：5.22円・検品 不一致（0.69円）　袖の長さが違う（元=short 0.5・着用=mid 0.57）
K11450_F06_pro.jpg：21.20円・検品 不一致（0.70円）　袖の長さが違う（元=short 0.46・着用=mid 0.55）
K11450_F06.jpg：作らず（安い型も上の型も合格せず：cheap 不一致→pro 不一致）
目の点検（Claude）：元の写真（v2_front）は袖が畳まれて縮んで写っていて、検品が元を「半袖寄り」と読んだのが不一致の原因に見える（実物は長袖のロングコート）。
　K11450_F06_pro.jpg＝ライトグレーの無地・ネイビーのフード裏・フードのひも・斜めのポケット・前のボタン・丈は実物どおりに見える。K11450_F06_cheap.jpg＝袖口にタブが足されている（実物の写真に無い）。
　どちらも検品が「不一致」なので決まりどおり載せない。

===== 着せる試し（2026-12-07 13:55・安い型 gemini-3.1-flash-lite-image→落ちたら上の型 gemini-3-pro-image・行の後ろの pro／cheap で変える・検品 v5・正面は袖を広げた写真・細部の写真も参照（noref で外す）・この回の上限 80円） =====
（確認用ブランチ feat/tryon-multi-ref で動かした1回目。参照つきの新しいやり方。ワークフローの最後の push が main とのずれで弾かれたので、ログに出た画像と結果をここに写した。前の回の絵を上書きしないよう、ファイル名に _ref1 を付けた）
K11450 写真の仕分け：01.jpg=front_full・02.jpg=back_full・03.jpg=front_full・04.jpg=detail/collar・05.jpg=detail/collar・06.jpg=detail/tag・07.jpg=detail/tag・08.jpg=detail/fabric・09.jpg=front_full・10.jpg=detail/tag・11.jpg=detail/tag・12.jpg=detail/tag
K11450 参照：collar:04.jpg・collar:05.jpg
K11450_F06_cheap_ref1.jpg：5.32円・検品 不一致（0.70円）　袖の長さが違う（元=short 0.46・着用=mid 0.53）
K11450_F06_pro_ref1.jpg：21.48円・検品 不一致（0.70円）　袖の長さが違う（元=short 0.45・着用=mid 0.54）
K11450_F06.jpg：作らず（安い型も上の型も合格せず：cheap 不一致→pro 不一致）
K11265 写真の仕分け：01.jpg=front_full・02.jpg=detail/buttons・03.jpg=detail/damage・04.jpg=detail/damage・05.jpg=front_full・06.jpg=back_full・07.jpg=detail/collar・08.jpg=detail/fabric・09.jpg=detail/collar・10.jpg=detail/fabric・11.jpg=detail/damage・12.jpg=detail/damage
K11265 参照：buttons:02.jpg・collar:07.jpg・collar:09.jpg
K11265_M06_cheap_ref1.jpg：5.34円・検品 不一致（0.72円）　ポケットの数が違う（元=3・着用=4）
K11265_M06_pro_ref1.jpg：21.73円・検品 不一致（0.71円）　襟の形が違う（元=v_neck・着用=not_applicable）・ポケットの数が違う（元=4・着用=3）
K11265_M06.jpg：作らず（安い型も上の型も合格せず：cheap 不一致→pro 不一致）

===== 着せる試し（2026-12-07 14:01・安い型 gemini-3.1-flash-lite-image→落ちたら上の型 gemini-3-pro-image・行の後ろの pro／cheap で変える・検品 v5・正面は袖を広げた写真・細部の写真も参照（noref で外す）・この回の上限 21円） =====
（同じブランチの2回目。1回目は写真の仕分けがポケットの写真を damage・平置きの正面を front_full と呼んで袖とポケットの参照が入らなかったので、仕分けに「写っている部品」「袖が全部見えるか」を足して作り直した。不合格の絵は _ref2 を付けて写した）
K11450 写真の仕分け：01.jpg=front_full（袖が全部見える）・02.jpg=back_full（袖が全部見える）・03.jpg=front_full（袖が全部見える）・04.jpg=detail/buttons+collar+fabric・05.jpg=detail/collar+buttons+fabric・06.jpg=detail/buttons+collar+tag+fabric・07.jpg=detail/tag+fabric・08.jpg=detail/buttons+tag+fabric・09.jpg=front_full・10.jpg=detail/tag+fabric・11.jpg=detail/tag+fabric・12.jpg=detail/tag+fabric
K11450 参照：sleeve:01.jpg・buttons:04.jpg・buttons:05.jpg・buttons:06.jpg・front=sleeves_spread
K11450_F06_cheap_ref2.jpg：5.40円・検品 不一致（0.85円）　襟の形が違う（元=shirt_collar・着用=hood）
K11450_F06_pro.jpg：この回の上限 21円を超えそうなので作らず（使った 7.21円＋見込み 25円）
K11450_F06.jpg：作らず（安い型も上の型も合格せず：cheap 不一致→pro この回の上限で作らず）
K11265 写真の仕分け：01.jpg=front_full・02.jpg=front_full・03.jpg=detail/pockets+buttons+fabric+damage・04.jpg=detail/pockets+buttons+fabric+damage・05.jpg=front_full・06.jpg=back_full・07.jpg=back_full・08.jpg=back_full・09.jpg=detail/fabric・10.jpg=other・11.jpg=detail/fabric+damage・12.jpg=detail/damage+fabric
K11265 参照：pockets:03.jpg・pockets:04.jpg
K11265_M06_cheap.jpg：5.31円・検品 合格（1.13円）
K11265_M06.jpg：合格（gemini-3.1-flash-lite-image で作った・cheap 合格）
目の点検（Claude）：K11265_M06.jpg＝左の斜めファスナーのポケット・右のペンキ汚れのあるポケット・前の4つボタン・胸の切り替え・脇のベルト・黒の革が実物の写真（02〜04）どおり → 載せる。
　K11450_F06_cheap_ref2.jpg＝袖は手首まで来ていて実物どおり（検品でも袖の割合 元0.61・着用0.59 で一致）。ネイビーのフード裏が見えるが、検品は元を「シャツの襟」、着用を「フード」と読んで不一致 → 決まりどおり載せない。
　上の型での作り直しは、この試しの上限（80円）を超えるので作らず。
