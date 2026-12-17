# Course Splat

[日本語](README.md) · [Download v0.1.0](https://github.com/fumimatsu/course-splat-oss/releases/tag/v0.1.0) · [Offline comparison demo](https://github.com/fumimatsu/course-splat-oss/releases/download/v0.1.0/Course-Splat-Demo.html) · [Studio guide](docs/studio.en.md)

Prepare a lighter 3D Gaussian splat model for replay cameras. Choose an output point count, keep the original coordinate frame, and compare the result to the original rendering. The CPU path needs Python 3.11 or later and NumPy. Camera scoring, fitting and image comparison use an optional CUDA stack.

Use Studio or the CLI after building the 3DGS model and before importing a copy into a viewer. Supply the intended camera path, score the splats once, export several point counts and check separate views. Include close passes if the viewer can approach a gate. Recompute scores when cameras change. Check playback on the target device.

## Local Studio

From the folder containing `pyproject.toml` in the extracted [source ZIP](https://github.com/fumimatsu/course-splat-oss/releases/download/v0.1.0/course-splat-0.1.0-source.zip), run `python -m pip install .` and `course-splat gui`. The wheel also includes the local browser interface. Open a 3DGS PLY or drag it onto the page. Studio and the offline demo open in Japanese for Japanese browsers and English otherwise. Switch with **English** or **日本語** in the header. The CPU option selects by area and exports a PLY. Install the optional GPU stack below for comparisons, then run `course-splat gui --demo` to generate a circuit locally.

- Choose an orbit, overhead view or camera file. Click **Score splats** to score the model. Change the retained count with the slider. Use **Show gaps** to highlight opacity loss in pink.
- **Compare counts** evaluates candidate budgets over up to 12 sampled views. It suggests the smallest tested budget with no detected gaps and minimum PSNR of at least 35 dB. Check other views separately. **Export PLY** downloads a copy at the original SH degree.
- For large models, use `course-splat gui --source venue.ply --views train.json --validation test.json` to skip copying the input PLY. Files dropped into the page use local temporary storage. Keep the private loopback URL to yourself. Stop the server with **Quit** or Ctrl+C. See `docs/studio.en.md` for details.

## Before and after

Open `docs/demo/index.html` in a local checkout or an extracted project ZIP. Drag the divider, use the arrow keys or zoom in 3×. The standalone `Course-Splat-Demo.html` also works offline. The demo compares pre-rendered stills. Select the circuit to switch between two point counts at the same zoom. Process your own PLY with Studio or the CLI. The Python packages omit the gallery.

| Scene | Splats | PLY size | Smaller by | Median GPU time |
|---|---:|---:|---:|---:|
| Aso | 24,104,415 → 12,000,000 | 2.507 GB → 1.248 GB | 50.2% | 42.34 → 29.48 ms |
| Tunnel Tokyo | 1,319,695 → 275,000 | 327.3 MB → 28.6 MB | 91.3% | 6.14 → 2.24 ms |
| Circuit (example) | 558,412 → 200,000 | 31.27 MB → 11.20 MB | 64.2% | 2.26 → 1.93 ms |
| Circuit (missing pavement) | 558,412 → 120,000 | 31.27 MB → 6.72 MB | 78.5% | 2.26 → 1.83 ms |

Aso uses visibility selection with SH1 throughout. The image shows the largest difference among 30 held-out views. Fine grass blades blend together. For Tokyo, SplatTransform merged points and converted SH3 to SH1. Course Splat then improved mean PSNR across 20 held-out views from 31.14 to 37.04 dB at the same size. Chair frames still soften. The separate SOG conversion produced a 4.65 MB file.

Studio also scored the original Tokyo SH3 model from 1,000 views. It compared 11 counts on 12 of 20 separate validation views and recommended **800,000 splats** (estimated 198.40 MB, minimum PSNR 41.58 dB, zero detected gap pixels). The Tokyo image below shows the separate 275,000-splat experiment with merging and SH conversion.

![Tokyo chair frames and table edges before and after reduction](docs/demo/tokyo.webp)

[See the Aso grass detail](docs/demo/aso.webp) · [Circuit at 200k](docs/demo/circuit.webp) · [Missing pavement at 120k](docs/demo/circuit-120k.webp)

The stills compare matched PLY renders. Times are medians of per-view medians on an RTX 5070 with gsplat 1.5.3, excluding file loading and playback. Aso measures rasterization alone. The other scenes also include background compositing. Compare within each row. Venue stills are for comparison only and are excluded from the MIT license. No venue models, camera paths or footage are included.

## Input and output

Use a binary little-endian PLY 1.0 with one vertex element, float32 fields, XYZ, DC color, channel-major SH coefficients (degree 0–3), opacity logits, log scales and wxyz rotations. Normals are optional. Meshes, plain RGB point clouds and compressed PLY need conversion first. Comments are dropped. Keep the original file, rights notices and coordinate metadata separately.

## Try it locally

In a fresh virtual environment, run these commands from the source directory. The wheel contains the CLI. The synthetic example and camera CSV are part of the source distribution.

~~~sh
python -m pip install .
python examples/demo.py out/demo.ply
course-splat inspect out/demo.ply
course-splat reduce out/demo.ply out/small.ply --area --count 1200
course-splat inspect out/small.ply
~~~

The example creates a ring of 4,096 splats and keeps 1,200. CPU selection ranks opacity times a size proxy. It can leave gaps and retain points behind walls. Outputs must have new names. Use a trusted local file and keep inputs unchanged while a command runs.

## Score from replay cameras

Install a compatible CUDA build of PyTorch and run `python -m pip install ".[gpu]"`. gsplat may also require a CUDA toolkit and C++ compiler for its extension. The project ships no native binaries.

~~~sh
course-splat path examples/path.csv out/views.json --hz 5
course-splat orbit out/check.json --center 0 0 0 --radius 7 --frames 32 --elevation 35
course-splat rank out/demo.ply out/rank.npz --views out/views.json
course-splat export out/demo.ply out/mid.ply --scores out/rank.npz --count 2000
course-splat export out/demo.ply out/unity.ply --scores out/rank.npz --count 1200 --unity
course-splat compare out/demo.ply out/unity.ply --views out/check.json
~~~

Use the **rendering camera** for each row of `x,y,z,tx,ty,tz,ux,uy,uz`. The triples are eye position, target and world-space up direction. Set `--hz` to the sample rate of those rows after subsampling. Set `--meters-per-unit` to the real length of one model unit. FOV is vertical in degrees. Orbit assumes Z up. For variable lenses use the JSON format in `docs/format.md`.

The ranking combines peak screen contribution, accumulated visibility and a small size term. Recompute it when the cameras change. Export checks the source PLY hash. `--unity` produces 62 float fields per vertex by padding SH channels to degree 3 and adding missing normals. This can increase byte size despite having fewer points.

## Reproduce the synthetic circuit

With the GPU stack installed, run the following from the source directory. The generator creates an original scene, 72 scoring views and 8 held-out views. Use a new output directory.

~~~sh
python examples/circuit.py out/circuit
course-splat rank out/circuit/source.ply out/circuit/rank.npz --views out/circuit/train.json
course-splat export out/circuit/source.ply out/circuit/200k.ply --scores out/circuit/rank.npz --count 200000
course-splat export out/circuit/source.ply out/circuit/120k.ply --scores out/circuit/rank.npz --count 120000
course-splat compare out/circuit/source.ply out/circuit/200k.ply --views out/circuit/test.json
course-splat compare out/circuit/source.ply out/circuit/120k.ply --views out/circuit/test.json
~~~

Change the export filename and `--count` to try another budget on the same ranking. At 200,000 splats, the lane markings below gate 03 remain visible. At 120,000, missing pavement exposes the background. Mean PSNR fell from 54.40 to 29.87 dB.

In a separate check, we counted pixels where opacity dropped from above 95% to below 50%. We checked the eight held-out views and 72 additional views halfway between scoring cameras. At 120,000 splats, all 80 views had at least one such pixel. At 190,000 the count was 31 of 80. At 200,000 it was zero. This was the smallest of nine tested budgets that passed this check on this particular path. The CLI reports PSNR. Choose a budget by inspecting your own views.

## Optional refinement

~~~sh
course-splat refine out/demo.ply out/mid.ply out/fit.ply --views out/views.json --validation out/check.json --steps 60
course-splat compare out/demo.ply out/fit.ply --views out/check.json
~~~

The original model provides target images. Use separate validation poses. Compare reports mean and lowest PSNR in dB and the zero-based index of the worst view. Measure replay speed and the final encoded model in the target viewer separately. GPU memory use depends on both clouds, the optimizer and image size.

## License

MIT for the project code and synthetic examples. See `LICENSE` and `THIRD_PARTY.md` in the distribution. Check the terms of each input before redistributing a reduced model. Course Splat is an independent project.
