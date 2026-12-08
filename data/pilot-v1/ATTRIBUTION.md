# HotpotQA-derived pilot data

Source: https://huggingface.co/datasets/hotpotqa/hotpot_qa at revision 1908d6afbbead072334abe2965f91bd2709910ab, distractor validation.

Dataset: Zhilin Yang, Peng Qi, Saizheng Zhang, Yoshua Bengio, William W. Cohen, Ruslan Salakhutdinov, Christopher D. Manning. *HotpotQA: A Dataset for Diverse, Explainable Multi-hop Question Answering*. EMNLP 2018. https://hotpotqa.github.io/

License: Creative Commons Attribution-ShareAlike 4.0, https://creativecommons.org/licenses/by-sa/4.0/. The selected questions, original paragraph sentences, and derived corpus/index retain CC-BY-SA-4.0. Attribute HotpotQA authors and Wikipedia contributors. Document titles and sentence arrays are preserved in questions.json/corpus.json; the source file hash and exact IDs are in manifest.json. Wikipedia text source history is not bundled; consult the named articles and upstream dataset.

Changes: select 50 questions using a seeded SHA256 rule; deduplicate/merge their 500 context paragraphs; derive deterministic BM25 postings. No answers have been changed or generated. Corpus includes supporting paragraphs as unlabelled candidates. Gold is reserved for scoring.
