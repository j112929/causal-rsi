# Confirmation v2 data attribution

HotpotQA, Yang et al. (EMNLP2018), https://hotpotqa.github.io/ ; Wikipedia contributors. Dataset license CC-BY-SA-4.0, https://creativecommons.org/licenses/by-sa/4.0/ . Source HF revision1908d6afbbead072334abe2965f91bd2709910ab, distractor validation. Source SHA256, IDs, exclusions and hashes are in manifest.json.

Changes: exclude the old50 pilot IDs; select642 by a fixed seeded hash; split into disjoint2/40/600 cohorts. Independently merge/deduplicate ALL validation contexts into66635 paragraphs and derive a deterministic BM25 index. Preserve original titles/sentence text and all selected public gold answers unchanged. Do not expose gold/supporting-fact labels to the agent. Derived question/corpus/index files retain CC-BY-SA-4.0. No claim these public questions were unseen in model training.
