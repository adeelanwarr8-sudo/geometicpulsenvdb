# GitHub development baseline

Reconstructed from the user-supplied Hugging Face backup plus the four archived V3.3 refinement files (`app.py`, `gp_case.py`, `gp_i18n.py`, `gp_report.py`). This is a baseline for V3.4 development, not a V3.4 functional release. The deployed Hugging Face Space was not modified.

Upload the extracted files directly into the root of the private GitHub repository, including the two dotfiles. Do not upload the ZIP itself. The small GeoPackages are committed directly without Git LFS.

Streamlit Community Cloud: select the new repository, branch `main`, entry point `app.py`, and Python 3.13 (the version specified by the original Dockerfile), if offered. Retain the original pinned requirements. Dockerfile is retained for future Hugging Face deployment; Community Cloud uses requirements.txt rather than Dockerfile. Verify the Cloud build logs before changing dependencies.

The original README is retained and contains Hugging Face-specific metadata (including `license: mit`) and older descriptions. Confirm licensing and update documentation separately before a public or commercial release. No new license is granted by this packaging step.

The archive includes the original test_pipeline.py. Live Streamlit verification and exact equivalence with the protected Hugging Face deployment remain outstanding.
