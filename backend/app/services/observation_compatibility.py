"""Exact code transition for retaining the existing observation hash chain."""

LEDGER_ROUNDOFF_TRANSITION = {
    "prior_definition": "11a6ac1a1b5d56882f272ad3adf74d083181fcf725e73a89db3c800390c7ea5c",
    "updated_files": {
        "account_observation.py": "a026a5e1f787aefcd7041177e3e215f94a9b4f0e5461b05d86d5c53ca6ff661f",
        "shadow_account.py": "8ed218a97b83e7d95c92db9e538b65ab35b7aba9ebaf7d8695acb4dfb022ea40",
        # 2026-12-27: preserve previously published TQQQ/UPRO price units on
        # the Dec 23 distribution revision. No change to legacy trades/rules.
        "execution_data_refresh.py": "778f21183f5f0d8f134e9540a4a0c481851f3e8fe163cd9a421af24cfe27a021",
        "execution_research.py": "7af323a7a7a0bd2611146ed40fc18771198c2036650838b4f48a3574c312b3e3",
    },
}
