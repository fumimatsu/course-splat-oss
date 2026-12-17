# Contributing

Please start with a small, reproducible case. A report should include the command, expected and actual results, Python and NumPy versions, OS, and the SH degree and point count from `course-splat inspect`. For GPU issues, include the GPU and the torch, CUDA and gsplat versions.

- Reproduce with `python examples/demo.py out/demo.ply` or generate a minimal synthetic fixture. Use relative paths. Do not attach real venues, race recordings, flight paths, credentials, or proprietary extensions.
- Keep CPU commands usable without installing the GPU stack. Explain any new dependency and its distribution license in the same change.
- Preserve field semantics and prevent overwriting inputs. Include regression tests. If changing ranking or refinement, compare on separate camera poses and include a worst-view result.
- Include only material you have permission to contribute under the project's MIT license.

Run from a virtual environment at the repository root.

~~~sh
python -m pip install .
python -m unittest discover -s tests -v
~~~

For CUDA changes, also run with `COURSE_SPLAT_TEST_GPU=1` in a configured environment. See [release checks](docs/releasing.md) when adding files to the source distribution. See [security reporting](SECURITY.md) for suspected vulnerabilities.
