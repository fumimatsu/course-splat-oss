# Third-party software and provenance

Course Splat のソースと自作の合成サンプルには [MIT](LICENSE) を採用しています。配布物はこのプロジェクトのソースまたは pure Python wheel です。依存ソフトのコード、インストーラー、モデル、ネイティブライブラリは含めません。MIT の表示はそれらには及びません。

## 実行時の依存関係

| 用途 | 確認した版 | 上流の表示と取り扱い |
|---|---|---|
| 標準の配列演算とメモリマップ | NumPy 2.4.6 | [BSD-3-Clause ほか](https://numpy.org/doc/stable/license.html)。利用者の Python 環境に別途導入します。 |
| 任意のGPU描画 | gsplat 1.5.3 | [Apache-2.0](https://github.com/nerfstudio-project/gsplat/blob/v1.5.3/LICENSE)。rasterization API を利用します。 |
| 任意のGPU計算と最適化 | PyTorch 2.8.0+cu128 | [BSD-3-Clause ほか](https://github.com/pytorch/pytorch/blob/v2.8.0/LICENSE)。CUDA 対応版は実行環境に合わせて選びます。 |
| GPU の実行・ビルド環境 | NVIDIA CUDA | [NVIDIA の利用条件](https://docs.nvidia.com/cuda/eula/index.html) が別途あります。ドライバー、ランタイム、コンパイル済み拡張は配布しません。 |
| 任意の点統合と SOG 変換 | @playcanvas/splat-transform 3.10.1 | [MIT](https://github.com/playcanvas/splat-transform/blob/main/LICENSE)。別途導入した CLI を利用者が実行します。Python パッケージの依存には含めません。 |

Windows で確認した NumPy wheel の LICENSE.txt には OpenBLAS、LAPACK、GCC runtime library の記載もあります。GCC runtime は GPL-3.0-or-later WITH [GCC-exception-3.1](https://spdx.org/licenses/GCC-exception-3.1.html) です。Python パッケージの先頭にあるライセンス名だけでは同梱バイナリを判断できません。依存を固めた exe、コンテナ、オフライン配布キットを作る場合は、各配布物の通知、ソース提供条件、再配布許諾をその構成で改めて確認してください。

## 実装の出所

- [Xentim の公開事例](https://xentim.com/en/blog/gaussian-splat-compression/) は軽量化と画質比較の参考にしました。XSPL のコード、ファイル形式、モデル、SDK は使用していません。
- 表示への寄与の計算、点数に合わせた選択、SH の並べ替え、元の描画への再調整、入出力は本プロジェクトで実装しています。上流のライブラリは公開 API 経由で使います。既設のローカル拡張を指定する場合のみ gsplat 1.5.3 固有の読み込み処理を使います。
- 以前の実験用 [plyfile 1.1.5 (GPLv3+)](https://pypi.org/project/plyfile/1.1.5/) は使用しません。PLY ヘッダーを自前で解釈し、構造化配列として読み書きします。ライブラリのソースを移植していません。
- Unity プロジェクト、学習ツール、会場データ、カメラ経路、レース映像は独立した権利の対象です。出力された軽量データにも元データの使用条件を確認してください。ヘッダーのコメントは保持しないため、必要な帰属と利用条件は別紙などで維持してください。

## 比較画像

阿蘇とトンネル東京は、人物や看板が写らない比較用の静止画を掲載しています。ソース ZIP とオフラインデモに使う会場画像も同じ 2 枚です。会場画像はコードの MIT ライセンスの対象外です。会場のモデル、経路、映像は含めていません。合成コースのスクリプトとその比較画像には MIT が適用されます。

The Aso and Tunnel Tokyo stills are included for visual comparison. The MIT license for the code and synthetic examples does not cover those two venue images.

## リリース前の確認

1. 自作部分の権利者、著作権表示、[MIT 本文](https://opensource.org/license/mit) と配布範囲を確認します。ソフトウェアライセンスの整理は特許調査や撮影素材の公開許諾を兼ねません。
2. 配布対象の Python 環境ごとに wheel をインストールし、別途 packaging を入れた状態で `python tools/dependencies.py` を実行します。GPU 環境では `--gpu` を追加します。環境ごとの有効な依存と版をたどり、plyfile が紛れた場合は失敗します。License が CHECK や省略表示の行は実ファイルを確認します。これはメタデータの一覧で、同梱物すべての監査にはなりません。
3. `python tools/check_release.py dist/対象.whl` で収録ファイルと依存宣言を検査します。ソースを公開する際は Git の履歴、実データ、個人情報、社内パス、鍵、同梱ライセンスも確認します。実行例に使うモデルは合成データから生成します。

## 検証環境での補足

Windows、Python 3.12.10 で依存関係をたどりました。標準の実行時依存は NumPy のみです。GPU 構成でライセンス欄が空だった gsplat は上記の Apache-2.0、Jinja2 3.1.6 は BSD-3-Clause、markdown-it-py 4.2.0 と mdurl 0.1.2 は MIT であることをインストール済みのライセンス本文で確認しました。

ビルドには [setuptools](https://github.com/pypa/setuptools/blob/main/LICENSE) を使い、棚卸し用のスクリプトだけが [packaging](https://github.com/pypa/packaging/blob/main/LICENSE) を直接使います。確認環境では GPU 用の torch も setuptools を要求しました。setuptools 78.1.0 本体のライセンスは MIT、同梱の autocommand 2.2.2 には LGPLv3 の表示があります。こうしたライブラリを含む環境全体を本プロジェクトの配布物に含めない設計です。
