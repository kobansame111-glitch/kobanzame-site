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

===== 着せる試し（2026-12-07 14:21・安い型 gemini-3.1-flash-lite-image→落ちたら上の型 gemini-3-pro-image・行の後ろの pro／cheap で変える・検品 v5・正面は袖を広げた写真・細部の写真も参照（noref で外す）・この回の上限 90円） =====
K11528 写真の仕分け：01.jpg=back_full（袖が全部見える）・02.jpg=back_full（袖が全部見える）・03.jpg=detail/tag+fabric・04.jpg=detail/fabric+pockets・05.jpg=detail/buttons+fabric・06.jpg=detail/collar+fabric・07.jpg=sleeves_spread（袖が全部見える）・08.jpg=front_full・09.jpg=detail/tag+fabric・10.jpg=detail/tag+fabric・11.jpg=detail/tag+fabric・12.jpg=detail/tag+fabric・13.jpg=front_full（袖が全部見える）・14.jpg=detail/collar+buttons+fabric・15.jpg=detail/buttons+collar+fabric+tag・16.jpg=other・17.jpg=detail/buttons+collar+pockets+fabric・18.jpg=detail/buttons+pockets+cuff+fabric・19.jpg=front_full（袖が全部見える）・20.jpg=detail/buttons+collar+tag+fabric
K11528 参照（コートの表）：collar:20.jpg・sleeve:07.jpg・buttons:05.jpg・pockets:18.jpg・back:01.jpg・front=sleeves_spread・写真なし:hem・写真なし:cuff
K11528 正面：v2_front が無いので仕分けの全体の正面 13.jpg を使う（今までの選び方なら 01.jpg）
K11528_M06_cheap.jpg：5.45円・検品 不一致（0.92円）　主な色が違う（元=brown・着用=beige_tan）・袖の長さが違う（元=0.95・着用=0.64・許す差 0.12）・ポケットの数が違う（元=3・着用=2）
K11528_M06_pro.jpg：21.70円・検品 不一致（0.95円）　袖の長さが違う（元=0.71・着用=0.84・許す差 0.12）・ポケットが数えられない（元=exact・着用=hidden）
K11528_M06.jpg：作らず（安い型も上の型も合格せず：cheap 不一致→pro 不一致）
K11527 写真の仕分け：01.jpg=front_full・02.jpg=front_full（袖が全部見える）・03.jpg=back_full・04.jpg=back_full・05.jpg=back_full（袖が全部見える）・06.jpg=detail/pockets+fabric・07.jpg=detail/buttons+fabric・08.jpg=detail/tag+collar+fabric・09.jpg=detail/tag・10.jpg=detail/tag+fabric・11.jpg=detail/tag+fabric・12.jpg=front_full（袖が全部見える）・13.jpg=detail/collar+buttons+tag+fabric・14.jpg=detail/buttons+collar+tag+fabric・15.jpg=other・16.jpg=detail/collar+buttons+tag+fabric・17.jpg=front_full・18.jpg=detail/buttons+fabric+damage・19.jpg=sleeves_spread（袖が全部見える）・20.jpg=front_full（袖が全部見える）
K11527 参照（アウター・ジャケットの表）：collar:16.jpg・sleeve:19.jpg・buttons:07.jpg・pockets:06.jpg・back:05.jpg・front=sleeves_spread・写真なし:cuff・写真なし:hem
K11527 正面：v2_front が無いので仕分けの全体の正面 02.jpg を使う（今までの選び方なら 01.jpg）
K11527_M06_cheap.jpg：5.47円・検品 不一致（1.46円）　sleeve_length=different・silhouette_width=different・length=different AI画像ではジャケットの丈が長く、身幅も広く描かれており、実際の寸法やシルエットと異なります。
K11527_M06_pro.jpg：21.53円・検品 合格（1.43円）
K11527_M06.jpg：合格（gemini-3-pro-image で作った・cheap 不一致→pro 合格）
K11450 写真の仕分け：01.jpg=front_full（袖が全部見える）・02.jpg=back_full・03.jpg=front_full（袖が全部見える）・04.jpg=detail/buttons+collar+hood+fabric・05.jpg=detail/collar+buttons+fabric・06.jpg=detail/collar+buttons+tag+fabric・07.jpg=detail/tag+fabric・08.jpg=detail/fabric+tag・09.jpg=front_full・10.jpg=detail/tag+fabric・11.jpg=detail/tag+fabric・12.jpg=detail/tag+fabric
K11450 参照（コートの表）：collar:04.jpg・sleeve:01.jpg・buttons:05.jpg・back:02.jpg・front=sleeves_spread・写真なし:pockets・写真なし:hem・写真なし:cuff
K11450_F06_cheap.jpg：5.40円・検品 不一致（0.83円）　襟の形が違う（元=shirt_collar・着用=hood）
K11450_F06.jpg：作らず（安い型だけの指定なので作り直さない：cheap 不一致）
（写し：この回の K11450_F06_cheap.jpg は、前の回の絵を上書きしないよう K11450_F06_cheap_ref3.jpg として置いた）
