# Course Splat Studio

[日本語](studio.md) · [Installation and CLI](../README.en.md)

Studio runs on your computer. Open a trusted binary 3DGS PLY, select the views your replay will use, and compare smaller versions before exporting a copy. The header switches between English and Japanese without changing the model, camera or scores.

## Start

In a Python 3.11+ virtual environment, run the following from the extracted project directory.

~~~sh
python -m pip install .
course-splat gui
~~~

CPU users can choose **CPU · area and opacity**, click **Score splats**, set a count and export. For rendering, install a compatible CUDA build of PyTorch and run `python -m pip install ".[gpu]"`. The gsplat extension may require a CUDA toolkit and a C++ compiler.

Try `course-splat gui --demo` with CUDA. The synthetic circuit has 72 scoring views and eight validation views. Switch from 200k to 120k and enable **Show gaps** to see the missing road below gate 03.

## Choose a camera

Drop a PLY to copy it to local temporary storage. To skip that copy, pass the source path when launching. Camera files are optional.

~~~sh
course-splat gui --source venue.ply --views train.json --validation test.json
~~~

- **Orbit** assumes Z up. Check the estimated target and distance. Studio scores 12 angles and validates 12 positions offset by 15°. Move the camera after scoring to inspect other angles.
- **Overhead** uses a single near-vertical view for both scoring and validation.
- **Camera path** uses the rendering camera, including the target and up vector. Use separate validation views if possible. With no validation file, Studio reuses scoring views. JSON supplies its own settings. For CSV, set the sample rate, vertical field of view and meters per unit before opening the file. CSV uses 864 × 576. The camera file limit is 32 MiB and the pixel budget per view is 4,096 × 2,160. See [camera formats](format.md).

## Choose a count

1. Click **Score splats** once. Changing the count reuses the ranking. Score again if you change camera settings.
2. Set a count or move the slider. Drag the image divider to compare the same view. Use **Zoom in** and click a detail to center it.
3. **Show gaps** highlights pixels where opacity drops from above 95% to below 50%. Check thin lines and color changes visually as well.
4. **Compare counts** tests rounded candidates based on 10–95% of the original plus your current count. It excludes duplicates and counts at or above the original. Studio samples up to 12 views along the evaluation path. The smallest tested count with zero gap pixels and at least 35 dB PSNR in every sampled view is recommended.
5. Click **Use** to inspect the recommended count at its lowest PSNR. For candidates with gaps, **View** opens the view with the most missing pixels. Manually adjusted orbit views do not affect the recommendation. To check PSNR over every view use the CLI `compare` command.
6. **Export PLY** keeps the original SH degree. Use a new filename and test the result in your viewer. Keep the original and any required attribution. Unity layout conversion and refinement are available through the CLI.

## Local files and shutdown

Keep the temporary loopback URL private. It contains a session key. Leave enough disk space for temporary files and downloads. Keep the source unchanged during processing. Download the result before quitting. **Quit** or Ctrl+C stops the server. Closing a tab alone leaves it running.
