# Preparing a release

The commands below only create local artifacts. Publication, repository visibility changes and registry uploads are separate decisions.

## Build from the intended source

Start with a clean checkout of the revision under review and a fresh virtual environment with Python 3.11+ and pip. Use an empty destination. The build step runs local Python build hooks, so use a trusted checkout.

~~~sh
python -m pip install "setuptools>=77" packaging
python tools/prepare_release.py dist
~~~

The tool starts from an explicit source list. It checks text for common email, token, private-key and workstation-path patterns, builds the source distribution in a temporary directory, checks its members, builds the wheel from that archive and checks its modules, license files and declared dependencies. It produces a history-free source ZIP, a Python source tarball, a wheel, an offline comparison demo and SHA256SUMS.txt. The ZIP uses a fixed timestamp and has no Git metadata. The other artifacts can vary by build time and toolchain.

Keep the source list in `tools/prepare_release.py` and the Python source archive manifest in sync. Review the difference between `git ls-files` and the ZIP, including hidden files. Scan results cannot establish provenance, secret absence or a right to publish. Inspect the actual files and confirm the copyright holder, input rights, license notices and the project name for intended markets.

## Check the demo

The source ZIP and standalone HTML share the four reviewed WebP plates in `docs/demo/`. Building them requires the full checkout. The ZIP also carries a reviewed synthetic Studio screenshot. Keep the screenshots and offline gallery out of Python packages. Verify all three Studio assets against the source in the wheel. The HTML reads two 768 × 512 crops from each 1600 × 976 plate at (24, 180) and (808, 180). Use lossless compression. Confirm the two crops match the source renders, with identical cameras and crop boundaries. Check the stills at full size for people, signs, identifying details and metadata before updating the allowed SHA-256 values in `PLATES`. Confirm permission for any new images and update the notices and metrics.

Open both the extracted `docs/demo/index.html` and `Course-Splat-Demo.html` offline. Check all scenes, the slider, keyboard and touch input, 3× detail and both single-image views. On the circuit, switch between 200,000 and 120,000 splats. Check that the divider and zoom stay put and that the road under gate 03 disappears in the smaller example. The approved venue stills are separate from the MIT-licensed code and synthetic example.

## Verify the actual wheel

Install the exact local wheel in a fresh environment, replacing the filename if the version changes. Run from the repository root. Isolated mode helps keep the checkout off the Python import path.

~~~sh
python -m pip install dist/course_splat-0.1.0-py3-none-any.whl packaging
python -I tools/dependencies.py
python -I -m unittest discover -s tests -v
python -I examples/demo.py out/demo.ply
course-splat reduce out/demo.ply out/result.ply --area --count 1200
course-splat inspect out/result.ply
~~~

Expect 1,200 SH1 splats. Launch `course-splat gui` from outside the checkout. Test the CPU area workflow with the generated PLY. In a CUDA environment open `course-splat gui --demo`, highlight the gap under gate 03 at 120,000 splats and compare candidates. Check the exported 200,000-splat PLY against CLI output for the same ranking. Stop the server when done.

In a separate CUDA environment install the GPU dependencies, set `COURSE_SPLAT_TEST_GPU=1`, run the same tests and inventory with `python -I tools/dependencies.py --gpu`. Record versions and any limitations. CI covers CPU only. Review [third-party notices](../THIRD_PARTY.md), including any redistribution of binaries, and update the changelog when cutting a release.

## Before changing visibility

- Review reachable Git history, author and committer emails, tags, discussions, PRs and automation logs. The archive checks cover file contents only. See [GitHub visibility changes](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/managing-repository-settings/setting-repository-visibility) and [commit email addresses](https://docs.github.com/en/account-and-profile/concepts/email-addresses).
- If history is private, keep that repository private. A reviewed source ZIP can seed a new repository with fresh commits and approved attribution. Verify the intended public commit identity before committing.
- Confirm the support and security reporting routes. Review dependency and package name availability again, including [PyPI naming rules](https://docs.pypi.org/project-management/choosing-a-name/). No test here reserves a package name.
- Keep this project separate from third-party runtimes and the data used to evaluate it. Do not publish local launchers, reference models, camera paths or race footage.
