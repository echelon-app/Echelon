# Reference data

## onet_software_skills.txt

Distinct software and technology names used by `app/services/profile_normalizer.py` to standardize
the spelling and capitalization of student skills (for example "pytorch" → "PyTorch").

This file is built with O\*NET data: the O\*NET 31.0 Database by the U.S. Department of Labor,
Employment and Training Administration (USDOL/ETA), used under the
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) license. It was modified: only the distinct
"Workplace Example" names from the Software Skills file are kept, sorted. USDOL/ETA has not
approved, endorsed, or tested these modifications. O\*NET® is a trademark of USDOL/ETA.

Regenerate with `uv run python scripts/build_skill_vocab.py` (from `backend/`).

## vt_majors.txt, vt_minors.txt

Official Virginia Tech undergraduate major and minor names, read from
https://www.vt.edu/academics/majors.html and https://www.vt.edu/academics/minors.html. Used to suggest majors
and minors during onboarding. Regenerate with `uv run python scripts/build_vt_programs.py`.
