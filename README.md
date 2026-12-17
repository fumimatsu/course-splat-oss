# Course Splat

**[English](README.en.md)** · [ダウンロード](https://github.com/fumimatsu/course-splat-oss/releases/latest) · [比較デモを保存](https://github.com/fumimatsu/course-splat-oss/releases/download/v0.1.0/Course-Splat-Demo.html) · [変更履歴](CHANGELOG.md) · [開発への参加](CONTRIBUTING.md) · [脆弱性の報告](SECURITY.md)

3D Gaussian Splatting の会場モデルを、リプレイで使う視点と目標点数に合わせて軽くするツールです。カメラが決まっている場合は、遮蔽を含めて画面にどれだけ寄与したかで残す点を選びます。元の PLY と位置推定用の地図は書き換えません。

**Python 3.11+ · NumPy · MIT** · [カメラ形式と処理の詳細](docs/format.md) · [ライセンスとリリース手順](THIRD_PARTY.md)

## Studio で試す

Studio と比較デモは日本語と英語に対応しています。ブラウザーの言語に合わせて開き、上部の「English」「日本語」で切り替えられます。

ブラウザーで PLY を開き、点数を変えながら元画像と軽量版を比較できます。処理は同じ PC で行います。読み込んだモデルの SH 次数を保ち、新しい PLY を書き出します。

[ソース ZIP](https://github.com/fumimatsu/course-splat-oss/releases/download/v0.1.0/course-splat-0.1.0-source.zip) を展開し、`pyproject.toml` のあるフォルダーで実行します。

~~~sh
python -m pip install .
course-splat gui
~~~

CPU では面積による選別と書き出しができます。視点別の選別、画像比較、推奨点数には CUDA が必要です。[GPU 版の準備](#カメラを指定して点を選ぶ) が済んだら `course-splat gui --demo` で合成コースを試してください。

![Course Splat Studio でゲートと路面を見比べ、残す点数を調整する画面](docs/studio.webp)

[Studio の使い方](docs/studio.md) · [インストールせずに静止画を見比べる](#before--after) · [CLI で試す](#最初の-1-分)

## どんなときに使うか

会場を 3DGS 化した後、リプレイを Unity や Web で再生する前に使います。元のモデルを残し、配信用や再生用の PLY を別に作ります。たとえば同じ会場でも、俯瞰の固定カメラと、ゲートに接近する追走カメラでは、残したい点が変わります。

1. **使う視点を決める。** 決まった経路なら `path` でカメラの CSV を変換します。自由視点なら `orbit` の周回に、低空や近接など実際に見る角度を加えます。
2. **候補を作る。** 一度だけ試すなら `reduce`、複数の点数を比べるなら `rank` で優先順位を保存し、`export --count` で点数を変えて書き出します。カメラを変えたら順位を計算し直します。
3. **画質と重さを確かめる。** `compare` で画質が最も落ちた視点を特定し、手元のビューアーで路面やゲートが欠けていないか確認します。必要なら点数や視点を追加します。最後に対象の端末で容量と再生速度を確認します。

視点に基づく選別と画質評価には CUDA が必要です。CPU で試す場合は [最初の 1 分](#最初の-1-分)、GPU があれば [合成コースで点数を変える例](#合成コースで削減量を試す) へ進んでください。

## Before / After

**[比較デモ](docs/demo/index.html)** を試すには、ソース ZIP を展開し、`docs/demo/index.html` をブラウザーで開きます。画像の境界をドラッグして、気になる部分を **3 倍** に拡大できます。単体版 `Course-Splat-Demo.html` は 1 ファイルで動きます。どちらもオフラインで動き、事前に描画した静止画を比べられます。手持ちの PLY は Studio または CLI で加工できます。

| シーン | 点数 | PLY 容量 | 削減率（容量） | GPU 描画時間の中央値 |
|---|---:|---:|---:|---:|
| 阿蘇 | 24,104,415 → 12,000,000 | 2.507 GB → 1.248 GB | **50.2%** | 42.34 → 29.48 ms |
| トンネル東京 | 1,319,695 → 275,000 | 327.3 MB → 28.6 MB | **91.3%** | 6.14 → 2.24 ms |
| 合成コース（標準例） | 558,412 → 200,000 | 31.27 MB → 11.20 MB | **64.2%** | 2.26 → 1.93 ms |
| 合成コース（路面に欠け） | 558,412 → 120,000 | 31.27 MB → 6.72 MB | **78.5%** | 2.26 → 1.83 ms |

左が元の PLY、右が軽量版です。同じカメラと解像度で描画し、同じ範囲を切り出しました。下段は細部を 3 倍に拡大しています。時間は RTX 5070 での GPU 処理のみで、読み込みやリプレイ全体の速度は別途計測が必要です。

### 阿蘇で点数を半分にすると、草の葉はどう見えるか

835 視点からの見え方を基に、Course Splat で点を選びました。色の表現は元と同じ SH1 です。検証した 30 視点のうち最も差が大きい場面を掲載しました。道の輪郭は残りますが、手前の細い草の葉が重なってぼやけます。

![阿蘇の同一視点の比較。右の軽量版では手前の草の細かな輪郭が減っている。](docs/demo/aso.webp)

### トンネル東京で点を統合し、画質を調整する

[SplatTransform](https://github.com/playcanvas/splat-transform) で点を統合し、色の表現を SH3 から SH1 に変えた段階で 28.6 MB になりました。Course Splat の `refine` はその点数と容量を保ち、検証 20 視点の平均 PSNR を **31.14 → 37.04 dB** に改善しました。赤い椅子の脚や机の縁に少しぼけが残ります。

Studio で元の SH3 を保って選別した場合、1,000 視点で選別し、別の 20 視点のうち 12 視点で 11 候補を比較すると、推奨は **80 万点**（推定 198.40 MB、最低 PSNR 41.58 dB、欠け 0 画素）でした。下の画像は外部ツールを併用した 27.5 万点版です。

![トンネル東京の座席と床。軽量版でも床の境界が残り、拡大すると椅子のフレームに差が出る。](docs/demo/tokyo.webp)

Web 向けに軽量版をさらに SOG に変換すると **4.65 MB** になりました。上の画像と時間は変換前の PLY で比較しています。[実行例](#web-向けの画質調整)

<details>
<summary>測定条件と画質の読み方</summary>

PSNR は元の描画に対する画素の一致度です。値が高いほど差が小さくなります。画像中の数値は掲載視点の画面全体で計算し、平均は点の選択や調整に使わなかった視点で求めました。

| シーン | 検証画像 | 平均 PSNR | 最低 PSNR |
|---|---|---:|---:|
| 阿蘇 | 1,600 × 900 を 30 視点 | 49.47 dB | 32.20 dB |
| トンネル東京 | 768 × 512、800 × 600、880 × 528、960 × 640 を各 5 視点 | 37.04 dB | 31.32 dB |
| 合成コース（20 万点） | 864 × 576 を 8 視点 | 54.40 dB | 51.80 dB |
| 合成コース（12 万点） | 864 × 576 を 8 視点 | 29.87 dB | 26.81 dB |

- Windows、RTX 5070、PyTorch 2.8.0+cu128、gsplat 1.5.3。CUDA イベントで測り、各視点の中央値を取った後に全視点の中央値を求めました。MB、GB は十進表記です。
- 阿蘇は描画処理を 1 回予熱してから 3 回計測し、8 ビット RGB で PSNR を求めました。従来の計測で使った 1,200 万点と今回の選択結果の一致を確認しました。容量は SH1 の PLY で、Unity 用の SH3 ゼロ補完は行っていません。
- 東京と合成コースは背景合成などを含む描画を 2 回予熱し、モデルの描画順を交互に反転して 10 回計測しました。PSNR は浮動小数点の RGB から計算しました。東京の調整には 1,000 視点、1,000 ステップを使いました。計測範囲やシーンの条件が異なるため、時間と画質は各行の中で比較してください。

</details>

掲載する会場データは比較用の静止画に限ります。実会場の 3D モデル、撮影映像、カメラ経路は同梱していません。[画像の取り扱い](THIRD_PARTY.md#比較画像)

## 最初の 1 分

標準版で必要なのは NumPy だけです。以下の例は PowerShell で、既に有効にした仮想環境を使います。インストールを省いて NumPy 導入済みの Python で使う場合は、リポジトリ直下で `course-splat` を `python -m course_splat` に置き換えてください。合成サンプルの生成はインストール後に実行します。

~~~powershell
python -m pip install .
python examples/demo.py out/demo.ply
course-splat inspect out/demo.ply
course-splat reduce out/demo.ply out/small.ply --area --count 1200
course-splat inspect out/small.ply
~~~

実データでは `inspect` で点数、SH 次数、座標の範囲を確認します。CPU の `--area` は面積と不透明度だけを見る簡易版です。カメラの背後や隠れた点の優先度が高くなったり、小さな点が集まる部分に穴が開いたりすることがあります。視点別の画質を重視する場合は次の GPU 版を使ってください。

## カメラを指定して点を選ぶ

GPU 版は CUDA 対応の PyTorch と gsplat が必要です。[PyTorch](https://pytorch.org/get-started/locally/) を実行環境に合わせて用意し、`python -m pip install ".[gpu]"` を実行します。gsplat の初回実行で CUDA 拡張をビルドする構成では CUDA Toolkit、C++ コンパイラも必要です。CUDA が使えないときはエラーになります。

1. コースの座標系に合わせて視点を用意します。次の例は合成サンプル用です。実際のカメラ経路は [CSV の例](examples/path.csv) の 9 列を置き換えます。中心と周回半径を指定した Z 上向きの俯瞰も生成できます。
2. `rank` で全視点から点の優先度を 1 回計算します。`export` なら目標点数を変えて使い回せます。
3. 選別に使わなかった別視点から `compare` で見比べます。平均だけでなく最も差が大きい視点も返します。

~~~powershell
course-splat path examples/path.csv out/replay.json --hz 5
course-splat orbit out/check.json --center 0 0 0 --radius 7 --frames 32 --elevation 35
course-splat rank out/demo.ply out/rank.npz --views out/replay.json
course-splat export out/demo.ply out/mid.ply --scores out/rank.npz --count 2000
course-splat export out/demo.ply out/unity.ply --scores out/rank.npz --count 1200 --unity
course-splat compare out/demo.ply out/unity.ply --views out/check.json
~~~

点数を 1 通りだけ試すときは `reduce input.ply output.ply --views replay.json --count 12000000 --unity` を使います。入力の点数以下を指定してください。Unity 用は SH3 に揃えるので、点数を減らしてもファイルが大きくなることがあります。再生速度は対象の環境で確認してください。

## 合成コースで削減量を試す

このコースでは **20 万点** を標準例にしました。元の約 56 万点からファイル容量を 64.2% 減らしても、右奥のゲート「03」の下に白い破線が残ります。

![合成コースの標準例。20万点でもゲート03の下の路面と白い破線が見える。](docs/demo/circuit.webp)

[サンプル生成スクリプト](examples/circuit.py) でモデルとカメラを作ります。GPU 版を導入したら、新しい出力先で実行してください。点の優先順位は 72 視点から 1 回計算します。その後、同じ順位を使って 2 つの PLY を作り、別の 8 視点で比較します。

~~~sh
python examples/circuit.py out/circuit
course-splat rank out/circuit/source.ply out/circuit/rank.npz --views out/circuit/train.json
course-splat export out/circuit/source.ply out/circuit/200k.ply --scores out/circuit/rank.npz --count 200000
course-splat export out/circuit/source.ply out/circuit/120k.ply --scores out/circuit/rank.npz --count 120000
course-splat compare out/circuit/source.ply out/circuit/200k.ply --views out/circuit/test.json
course-splat compare out/circuit/source.ply out/circuit/120k.ply --views out/circuit/test.json
~~~

別の点数を試すには `export` の出力名と `--count` を変更し、新しいファイルに対して `compare` を実行します。`worst_frame` は検証用カメラのうち最も差が大きいフレームの番号です（先頭が 0）。この例では 20 万点で 7 番、12 万点で 1 番です。

<details>
<summary>さらに 4.48 MB 減らすとどうなるか（12 万点の例）</summary>

![12万点で右奥のゲート下の路面が黒く抜けた例。](docs/demo/circuit-120k.webp)

手前のゲートは残りますが、右奥では路面が抜けて背景が透けます。デモの「合成コース」で 3 倍に拡大し、20 万点と 12 万点を同じ位置で切り替えて確認できます。

</details>

**点数を決めた根拠**　この例では 12 万〜22 万点の 9 設定を試しました。上記 8 視点に、選別したカメラ位置の中間に置いた 72 視点を加え、元の不透明度が 95% を超え、軽量版で 50% 未満になった画素を別途数えました。画面内にこうした画素があったのは 12 万点で 80/80 視点、19 万点で 31/80 視点、20 万点で 0/80 視点でした。これは合成コースの検証値です。CLI の `compare` は PSNR を返します。Studio の「候補を比較」では最大 12 視点で欠けと PSNR を調べ、条件を満たす点数を提案します。別の会場では実際の経路で確かめてください。

## Web 向けの画質調整

少ない点数で原版の描画に近づける場合は、減らした PLY を初期値にして `refine` を実行します。元の写真や FPV 動画は使いません。調整範囲は位置が各軸最大 2.4 cm なので、メートル換算を必ず確認してください。

~~~powershell
course-splat refine out/demo.ply out/mid.ply out/fit.ply --views out/replay.json --validation out/check.json --steps 60
course-splat compare out/demo.ply out/fit.ply --views out/check.json
~~~

特に大幅に減らすときは、外部の [SplatTransform](https://github.com/playcanvas/splat-transform) で近い点を統合して初期 PLY を作る方法もあります。以下は別途導入した CLI 3.10.1 の例です。入力モデルに合わせてカメラと点数を決めてください。

~~~powershell
splat-transform venue.ply -H 1 --decimate-adaptive 275000 initial.ply
course-splat refine venue.ply initial.ply fitted.ply --views train.json --validation check.json --steps 1000
splat-transform fitted.ply fitted.sog
~~~

SOG 変換後の見た目は実際のブラウザーでも確認します。目標点数からファイル容量や描画速度は保証できません。

## 開発

~~~powershell
python -m unittest discover -s tests -v
python -m pip install "setuptools>=77" packaging
python tools/prepare_release.py dist
~~~

GPU の結合テストは `COURSE_SPLAT_TEST_GPU=1` を設定して同じテストを実行します。テスト用データはすべて合成です。公開前に [配布範囲](THIRD_PARTY.md) と [配布候補の作成手順](docs/releasing.md) を確認してください。
